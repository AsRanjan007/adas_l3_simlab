"""Simulation session manager.

Owns the single :class:`SimulationEngine` instance, the async stepping loop and
the set of connected WebSocket clients. The loop advances the engine at the
configured real-time factor and broadcasts each :class:`SimulationState` as
JSON. REST handlers mutate the session (load scenario, start/pause/…, inject
faults) and the loop reflects the changes on the next tick.
"""

from __future__ import annotations

import asyncio
import json
from typing import Optional

from fastapi import WebSocket

from ..core.config import AppConfig
from ..core.enums import AutomationLevel, SimStatus
from ..logging.event_log import EventLogger, RunRecord
from ..scenarios.loader import ScenarioCatalogue
from ..simulation.engine import SimulationEngine


class SimulationSession:
    """Coordinates the engine, the async loop and WebSocket broadcasting."""

    def __init__(self, config: AppConfig, catalogue: ScenarioCatalogue) -> None:
        self.cfg = config
        self.catalogue = catalogue
        self.logger = EventLogger()
        self.engine = SimulationEngine(config, self.logger)
        self.clients: set[WebSocket] = set()
        self.speed_factor = config.sim.real_time_factor
        self._task: Optional[asyncio.Task] = None
        self._lock = asyncio.Lock()
        self.runs: dict[str, RunRecord] = {}

        # Load a default scenario if available so the UI has something to show.
        default = next(iter(self.catalogue.scenarios.values()), None)
        if default is not None:
            self.engine.load_scenario(default)

    # --------------------------------------------------------- lifecycle
    async def start_loop(self) -> None:
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self._run_loop())

    async def stop_loop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    async def _run_loop(self) -> None:
        """Advance the engine and broadcast at the target real-time rate."""

        while True:
            dt = self.cfg.sim.dt
            if self.engine.status == SimStatus.RUNNING:
                async with self._lock:
                    state = self.engine.step()
                    if self.engine.status == SimStatus.FINISHED and self.engine.run_id:
                        self._archive_run()
                await self.broadcast(state)
            # Sleep scaled by the speed factor (>1 = faster than real time).
            await asyncio.sleep(dt / max(0.1, self.speed_factor))

    def _archive_run(self) -> None:
        if self.logger.run is not None:
            self.runs[self.logger.run.run_id] = self.logger.run

    # --------------------------------------------------------- commands
    async def load_scenario(self, scenario_id: str) -> bool:
        scenario = self.catalogue.get(scenario_id)
        if scenario is None:
            return False
        async with self._lock:
            self.engine.load_scenario(scenario)
        await self.broadcast(self.engine.snapshot())
        return True

    async def command(self, action: str, **kwargs) -> None:
        async with self._lock:
            engine = self.engine
            if action == "start":
                engine.start()
            elif action == "pause":
                engine.pause()
            elif action == "resume":
                engine.resume()
            elif action == "stop":
                engine.stop()
                self._archive_run()
            elif action == "reset":
                engine.reset()
            elif action == "step":
                if engine.status in (SimStatus.PAUSED, SimStatus.IDLE):
                    engine.status = SimStatus.RUNNING
                    engine.step()
                    engine.status = SimStatus.PAUSED
            elif action == "speed":
                self.speed_factor = float(kwargs.get("value", 1.0))
            elif action == "automation":
                engine.set_automation(AutomationLevel(kwargs["level"]))
            elif action == "lane_change":
                engine.request_lane_change(kwargs.get("direction", "left"))
            elif action == "acknowledge":
                engine.acknowledge_takeover()
            elif action == "fault":
                engine.inject_fault(kwargs["sensor"], kwargs.get("mode", "blocked"))
            elif action == "clear_faults":
                engine.sensors.clear_failures()
            elif action == "event":
                engine.trigger_event(kwargs["event"], kwargs.get("params", {}))
            elif action == "target_speed":
                engine.target_speed = float(kwargs["value"])
            elif action == "time_gap":
                engine.time_gap = float(kwargs["value"])
        # Push an immediate snapshot so the UI feels responsive.
        if action not in ("start", "resume"):
            await self.broadcast(self.engine.snapshot() if self.engine.status
                                 != SimStatus.RUNNING else self.engine.step())

    # --------------------------------------------------------- websocket
    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        self.clients.add(ws)
        # Send the current snapshot immediately on connect.
        await self._send(ws, self.engine.snapshot())

    def disconnect(self, ws: WebSocket) -> None:
        self.clients.discard(ws)

    async def broadcast(self, state) -> None:
        if not self.clients:
            return
        payload = state.model_dump_json()
        dead = []
        for ws in list(self.clients):
            try:
                await ws.send_text(payload)
            except Exception:  # noqa: BLE001 - client vanished
                dead.append(ws)
        for ws in dead:
            self.disconnect(ws)

    @staticmethod
    async def _send(ws: WebSocket, state) -> None:
        try:
            await ws.send_text(state.model_dump_json())
        except Exception:  # noqa: BLE001
            pass

    # --------------------------------------------------------- runs / logs
    def run_summaries(self) -> list[dict]:
        return [r.summary() for r in self.runs.values()]

    def get_run(self, run_id: str) -> Optional[RunRecord]:
        return self.runs.get(run_id)
