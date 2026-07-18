"""Headless scenario runner that produces compact frames for 3D replay.

The Streamlit 3D dashboard uses a *precompute-and-replay* model: Python runs the
whole scenario deterministically (optionally with a user-defined timeline of
events/faults that can overlap), collects one compact frame per tick, and hands
the entire frame list to the browser, which plays it back smoothly in 3D. This
avoids Streamlit's per-frame rerun stutter and lets many events be simulated
"together" simply by scheduling them at the same (or overlapping) times.
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field

_HERE = os.path.dirname(os.path.abspath(__file__))
_BACKEND = os.path.normpath(os.path.join(_HERE, "..", "backend"))
if _BACKEND not in sys.path:
    sys.path.insert(0, _BACKEND)

from app.core.config import load_config  # noqa: E402
from app.core.enums import AutomationLevel, SimStatus  # noqa: E402
from app.logging.event_log import EventLogger  # noqa: E402
from app.scenarios.schema import Scenario  # noqa: E402
from app.simulation.engine import SimulationEngine  # noqa: E402


@dataclass
class TimelineEvent:
    """A user-scheduled action to fire during the run."""

    time: float
    action: str
    params: dict = field(default_factory=dict)
    label: str = ""


def _round(x: float, n: int = 2) -> float:
    return round(float(x), n)


def _frame(state) -> dict:
    """Serialise a SimulationState into a compact dict for the browser."""

    return {
        "t": _round(state.sim_time, 2),
        "ego": {
            "x": _round(state.ego.x), "y": _round(state.ego.y),
            "h": _round(state.ego.heading, 3), "v": _round(state.ego.velocity),
            "st": _round(state.ego.steering_angle, 3),
            "a": _round(state.ego.acceleration), "lane": state.ego.lane,
            "L": _round(state.ego.length), "W": _round(state.ego.width),
        },
        "npcs": [
            {"x": _round(n.x), "y": _round(n.y), "h": _round(n.heading, 3),
             "v": _round(n.velocity), "t": n.type.value,
             "L": _round(n.length), "W": _round(n.width)}
            for n in state.npcs
        ],
        "objs": [
            {"x": _round(o.x), "y": _round(o.y), "L": _round(o.length),
             "W": _round(o.width), "ttc": (None if o.ttc is None else _round(o.ttc, 1)),
             "risk": _round(o.collision_risk, 2)}
            for o in state.objects
        ],
        "mode": state.driving_mode.value,
        "auto": state.automation_level.value,
        "odd": {"s": state.odd.state.value,
                "r": (state.odd.reasons[0] if state.odd.reasons else ""),
                "loc": _round(state.odd.localization_confidence, 2),
                "lmq": _round(state.odd.lane_marking_quality, 2),
                "wx": state.odd.weather.value, "lt": state.odd.lighting.value,
                "road": state.odd.road_type.value},
        "drv": {"s": state.driver.state.value,
                "av": _round(state.driver.availability, 2)},
        "tk": {"on": state.takeover.active, "rem": _round(state.takeover.remaining_s, 1),
               "tot": _round(state.takeover.total_s, 1),
               "reason": state.takeover.reason or "",
               "sev": state.takeover.severity.value,
               "act": state.takeover.suggested_action or ""},
        "mrm": {"on": state.mrm.active, "strat": state.mrm.strategy or "",
                "done": state.mrm.completed},
        "brake": _round(state.control.brake, 2),
        "eb": state.control.emergency_brake,
        "beh": state.planner.behaviour.value,
        "tgt": _round(state.planner.target_speed),
        "gap": (None if state.planner.lead_distance is None else _round(state.planner.lead_distance)),
        "sensors": [{"t": s.sensor_type.value, "h": s.health.value} for s in state.sensors],
        "m": {"col": state.metrics.collisions, "nm": state.metrics.near_misses,
              "mttc": (None if state.metrics.min_ttc is None else _round(state.metrics.min_ttc, 2))},
    }


@dataclass
class ReplayResult:
    frames: list[dict]
    road: dict
    scenario_id: str
    scenario_name: str
    result: str
    metrics: dict
    events: list[dict]


def run_replay(
    scenario: Scenario,
    timeline: list[TimelineEvent] | None = None,
    automation: str | None = None,
    target_speed_kmh: float | None = None,
    time_gap: float | None = None,
    decimate: int = 1,
) -> ReplayResult:
    """Run ``scenario`` to completion, firing ``timeline`` events, return frames.

    ``timeline`` events are applied in addition to the scenario's own triggers,
    so several user events scheduled at the same time all take effect together.
    """

    cfg = load_config()
    logger = EventLogger()
    eng = SimulationEngine(cfg, logger)
    eng.load_scenario(scenario)

    if automation:
        eng.set_automation(AutomationLevel(automation))
    if target_speed_kmh is not None:
        eng.target_speed = target_speed_kmh / 3.6
    if time_gap is not None:
        eng.time_gap = time_gap

    eng.start()

    pending = sorted(timeline or [], key=lambda e: e.time)
    fired = [False] * len(pending)

    frames: list[dict] = []
    events_log: list[dict] = []
    steps = int(scenario.max_duration_s / cfg.sim.dt) + 5
    idx = 0
    for _ in range(steps):
        # Fire any user timeline events whose time has arrived.
        for i, ev in enumerate(pending):
            if not fired[i] and eng.sim_time >= ev.time:
                fired[i] = True
                eng.trigger_event(ev.action, ev.params)
        state = eng.step()
        # Collect events emitted this tick (behaviour, takeover, faults, …).
        for m in state.messages:
            events_log.append({"t": _round(state.sim_time, 1), "msg": m, "lvl": "info"})
        for a in state.alerts:
            events_log.append({"t": _round(state.sim_time, 1), "msg": a.message, "lvl": a.level.value})
        if idx % max(1, decimate) == 0:
            frames.append(_frame(state))
        idx += 1
        if state.status in (SimStatus.FINISHED, SimStatus.STOPPED):
            frames.append(_frame(state))
            break

    road = {
        "lanes": eng.road.num_lanes,
        "lane_w": eng.road.lane_width,
        "speed_limit_kmh": round(eng.road.speed_limit * 3.6),
        "type": eng.road.road_type.value,
        "length": eng.road.length,
    }
    final = frames[-1] if frames else _frame(eng.snapshot())
    return ReplayResult(
        frames=frames,
        road=road,
        scenario_id=scenario.id,
        scenario_name=scenario.name,
        result=eng.scenario_result.value,
        metrics=final["m"],
        events=events_log[-120:],
    )
