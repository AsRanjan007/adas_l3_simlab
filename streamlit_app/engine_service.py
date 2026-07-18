"""Bridges the Streamlit UI to the in-process simulation engine.

Streamlit reruns the whole script on every interaction, so the engine, scenario
catalogue and event history are kept in ``st.session_state`` and only created
once. This module exposes a small service object with all the actions the UI
needs — mirroring the FastAPI routes but driving the same
:class:`SimulationEngine` directly (no server required).
"""

from __future__ import annotations

import os
import sys

# Make the backend package importable (repo_root/backend on sys.path).
_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO_ROOT = os.path.normpath(os.path.join(_HERE, ".."))
_BACKEND = os.path.join(_REPO_ROOT, "backend")
if _BACKEND not in sys.path:
    sys.path.insert(0, _BACKEND)

import streamlit as st  # noqa: E402

from app.core.config import load_config  # noqa: E402
from app.core.enums import AutomationLevel, SimStatus, Weather  # noqa: E402
from app.logging.event_log import EventLogger  # noqa: E402
from app.scenarios.loader import ScenarioCatalogue  # noqa: E402
from app.simulation.engine import SimulationEngine  # noqa: E402

SCENARIO_DIR = os.environ.get(
    "ADAS_SCENARIO_DIR", os.path.join(_REPO_ROOT, "scenarios")
)


class EngineService:
    """Thin, session-scoped wrapper around :class:`SimulationEngine`."""

    def __init__(self) -> None:
        self.config = load_config()
        self.logger = EventLogger()
        self.catalogue = ScenarioCatalogue(SCENARIO_DIR)
        self.catalogue.load_all()
        self.engine = SimulationEngine(self.config, self.logger)
        self.events: list[dict] = []  # rolling event feed for the UI
        first = next(iter(self.catalogue.scenarios.values()), None)
        if first is not None:
            self.engine.load_scenario(first)
        self.last_state = self.engine.snapshot()

    # --------------------------------------------------------- scenarios
    def scenario_list(self):
        return self.catalogue.list()

    def load_scenario(self, scenario_id: str) -> None:
        scenario = self.catalogue.get(scenario_id)
        if scenario is not None:
            self.engine.load_scenario(scenario)
            self.events = []
            self.last_state = self.engine.snapshot()

    # ------------------------------------------------------------ control
    def start(self) -> None:
        self.engine.start()

    def pause(self) -> None:
        self.engine.pause()

    def resume(self) -> None:
        self.engine.resume()

    def reset(self) -> None:
        self.engine.reset()
        self.events = []
        self.last_state = self.engine.snapshot()

    def stop(self) -> None:
        self.engine.stop()

    def step(self, frames: int = 1):
        """Advance the engine ``frames`` steps, capturing new events."""

        was = self.engine.status
        if was in (SimStatus.PAUSED, SimStatus.IDLE):
            self.engine.status = SimStatus.RUNNING
        state = self.last_state
        for _ in range(max(1, frames)):
            if self.engine.status != SimStatus.RUNNING:
                break
            state = self.engine.step()
            self._absorb(state)
        if was in (SimStatus.PAUSED, SimStatus.IDLE) and self.engine.status == SimStatus.RUNNING:
            self.engine.status = SimStatus.PAUSED
        self.last_state = state
        return state

    def _absorb(self, state) -> None:
        for m in state.messages:
            self.events.append({"t": state.sim_time, "msg": m, "level": "info"})
        for a in state.alerts:
            self.events.append({"t": state.sim_time, "msg": a.message, "level": a.level.value})
        self.events = self.events[-80:]

    @property
    def running(self) -> bool:
        return self.engine.status == SimStatus.RUNNING

    @property
    def status(self) -> str:
        return self.engine.status.value

    # --------------------------------------------------------- automation
    def set_automation(self, level: str) -> None:
        self.engine.set_automation(AutomationLevel(level))

    def lane_change(self, direction: str) -> None:
        self.engine.request_lane_change(direction)

    def acknowledge(self) -> None:
        self.engine.acknowledge_takeover()

    def set_target_speed(self, ms: float) -> None:
        self.engine.target_speed = ms

    def set_time_gap(self, s: float) -> None:
        self.engine.time_gap = s

    # -------------------------------------------------------- faults/events
    def inject_fault(self, sensor: str, mode: str = "blocked") -> None:
        self.engine.inject_fault(sensor, mode)

    def clear_faults(self) -> None:
        self.engine.sensors.clear_failures()

    def event(self, action: str, params: dict | None = None) -> None:
        self.engine.trigger_event(action, params or {})

    def set_weather(self, weather: str) -> None:
        self.engine.set_weather(Weather(weather))


def get_service() -> EngineService:
    """Return the singleton engine service stored in the Streamlit session."""

    if "svc" not in st.session_state:
        st.session_state.svc = EngineService()
    return st.session_state.svc
