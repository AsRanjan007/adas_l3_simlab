"""Headless scenario runner that produces compact frames for 3D replay.

The Streamlit 3D dashboard uses a *precompute-and-replay* model: Python runs the
whole scenario deterministically (with a user-defined timeline of events/faults
that can overlap), collects one compact frame per tick, and hands the entire
frame list to the browser, which plays it back smoothly in 3D.

Each timeline event carries a **fault code** and an optional **duration**: when a
duration is set, a matching *recovery* action is scheduled automatically at
``time + duration`` (e.g. rain clears, a blocked sensor recovers, the driver
becomes attentive again). Event/recovery **markers** are returned so the UI can
show on-screen toasts and play audio cues, and a **fault log** records each
injected fault with its code, times and details (issue #8).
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
    duration: float = 0.0  # 0 = one-shot; >0 schedules an auto-recovery


# action -> (fault_code, category, recovery_action or None, recovery_params_fn)
# category drives toast colour + audio cue on the client.
def _event_meta(action: str, params: dict) -> tuple[str, str, str | None, dict]:
    weather = params.get("weather", "")
    sensor = params.get("sensor", "")
    table = {
        "cut_in": ("EVT-CUTIN", "hazard", None, {}),
        "pedestrian_cross": ("VRU-PED", "vru", None, {}),
        "emergency_vehicle": ("EVT-EMV", "hazard", None, {}),
        "set_weather": (
            "ENV-RAIN" if "rain" in weather else ("ENV-FOG" if weather == "fog" else "ENV-WX"),
            "weather", "clear_weather", {},
        ),
        "lose_lane_markings": ("LANE-LOSS", "lane", "restore_lane_markings", {}),
        "odd_exit": ("ODD-EXIT", "odd", "restore_odd", {}),
        "driver_ignore": ("DMS-UNAVAIL", "driver", "driver_attentive", {}),
        "driver_distracted": ("DMS-DISTRACT", "driver", "driver_attentive", {}),
        "inject_fault": (
            {"camera": "FLT-CAM", "radar": "FLT-RAD", "lidar": "FLT-LID",
             "gnss": "FLT-GNSS", "ultrasonic": "FLT-USS"}.get(sensor, "FLT-SEN"),
            "sensor", "clear_fault", {"sensor": sensor},
        ),
        "localization_failure": ("FLT-LOC", "sensor", "clear_fault", {"sensor": "gnss"}),
        "request_lane_change": ("EVT-LC", "manoeuvre", None, {}),
    }
    return table.get(action, ("EVT", "event", None, {}))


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
        "brake": min(1.0, _round(state.control.brake, 2)),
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
    markers: list[dict]      # {t, label, code, cat} — for on-screen toasts + audio
    fault_log: list[dict]    # {code, event, t, recovered_t, details}


def run_replay(
    scenario: Scenario,
    timeline: list[TimelineEvent] | None = None,
    automation: str | None = None,
    target_speed_kmh: float | None = None,
    time_gap: float | None = None,
    decimate: int = 1,
) -> ReplayResult:
    """Run ``scenario`` to completion, firing ``timeline`` events, return frames.

    ``timeline`` events fire in addition to the scenario's own triggers, so
    several user events scheduled at the same time all take effect together.
    Events with a ``duration`` schedule an automatic recovery action.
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

    # Expand the user timeline into a firing schedule (events + auto-recoveries),
    # and build the marker + fault-log lists.
    schedule: list[tuple[float, str, dict, str, str]] = []  # (time, action, params, label, code)
    markers: list[dict] = []
    fault_log: list[dict] = []
    for ev in timeline or []:
        code, cat, rec_action, rec_params = _event_meta(ev.action, ev.params)
        schedule.append((ev.time, ev.action, ev.params, ev.label, code))
        markers.append({"t": _round(ev.time, 1), "label": ev.label or ev.action,
                        "code": code, "cat": cat})
        entry = {"code": code, "event": ev.label or ev.action, "t": _round(ev.time, 1),
                 "recovered_t": None, "details": _details(ev)}
        if ev.duration and ev.duration > 0 and rec_action:
            rec_t = ev.time + ev.duration
            schedule.append((rec_t, rec_action, rec_params, f"{ev.label} recovered", code + "-REC"))
            markers.append({"t": _round(rec_t, 1), "label": f"{ev.label} cleared",
                            "code": code + "-REC", "cat": "recovery"})
            entry["recovered_t"] = _round(rec_t, 1)
        fault_log.append(entry)

    schedule.sort(key=lambda s: s[0])
    fired = [False] * len(schedule)

    frames: list[dict] = []
    events_log: list[dict] = []
    steps = int(scenario.max_duration_s / cfg.sim.dt) + 5
    idx = 0
    for _ in range(steps):
        for i, (t_fire, action, params, _label, _code) in enumerate(schedule):
            if not fired[i] and eng.sim_time >= t_fire:
                fired[i] = True
                eng.trigger_event(action, params)
        state = eng.step()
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
        events=events_log[-160:],
        markers=sorted(markers, key=lambda m: m["t"]),
        fault_log=fault_log,
    )


def _details(ev: TimelineEvent) -> str:
    bits = []
    if ev.params:
        bits.append(", ".join(f"{k}={v}" for k, v in ev.params.items()))
    if ev.duration and ev.duration > 0:
        bits.append(f"duration={ev.duration:.1f}s")
    return "; ".join(bits)
