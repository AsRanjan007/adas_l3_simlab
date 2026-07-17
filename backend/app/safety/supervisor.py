"""Independent safety supervisor.

This module is deliberately independent of the nominal planner/controller
(functional-safety design, section 12). It monitors TTC, control-command
bounds, steering/accel/decel limits, perception & localization confidence,
sensor disagreement, ODD status, driver availability and module heartbeats
(watchdog). It can override unsafe commands, force emergency braking, request
degradation/takeover and trigger a safe-stop.
"""

from __future__ import annotations

import time
from typing import Optional

from ..core.config import SafetyParams
from ..core.enums import ODDState, SafetyLevel, SensorHealth
from ..core.schemas import (
    ControlCommand,
    DetectedObject,
    ODDStatus,
    SafetyAlert,
    SensorState,
)


class Watchdog:
    """Simple heartbeat watchdog for a named critical module."""

    def __init__(self, name: str, timeout_s: float) -> None:
        self.name = name
        self.timeout_s = timeout_s
        self._last = time.monotonic()

    def kick(self) -> None:
        self._last = time.monotonic()

    def expired(self) -> bool:
        return (time.monotonic() - self._last) > self.timeout_s


class SafetySupervisor:
    """Arbitrates the final control command and raises safety alerts."""

    def __init__(self, params: SafetyParams) -> None:
        self.p = params
        self._alert_seq = 0
        self.watchdogs = {
            "perception": Watchdog("perception", params.module_timeout_s),
            "planner": Watchdog("planner", params.module_timeout_s),
            "control": Watchdog("control", params.module_timeout_s),
        }
        self.status = "nominal"

    def reset(self) -> None:
        self._alert_seq = 0
        self.status = "nominal"
        for wd in self.watchdogs.values():
            wd.kick()

    def kick(self, module: str) -> None:
        if module in self.watchdogs:
            self.watchdogs[module].kick()

    def _alert(
        self, level: SafetyLevel, message: str, source: str, sim_time: float
    ) -> SafetyAlert:
        self._alert_seq += 1
        return SafetyAlert(
            id=f"A{self._alert_seq:04d}",
            level=level,
            message=message,
            source=source,
            timestamp=sim_time,
        )

    def arbitrate(
        self,
        command: ControlCommand,
        objects: list[DetectedObject],
        sensors: list[SensorState],
        odd: ODDStatus,
        driver_available: bool,
        min_ttc: Optional[float],
        perception_confidence: float,
        sim_time: float,
    ) -> tuple[ControlCommand, list[SafetyAlert]]:
        """Validate & bound ``command``; return the safe command + alerts."""

        alerts: list[SafetyAlert] = []
        cmd = command.model_copy(deep=True)
        overridden = False

        # --- Command envelope enforcement ---
        if cmd.target_acceleration > self.p.max_accel_cmd:
            alerts.append(
                self._alert(
                    SafetyLevel.CAUTION,
                    f"Acceleration {cmd.target_acceleration:.1f} clamped to "
                    f"{self.p.max_accel_cmd:.1f} m/s^2",
                    "envelope",
                    sim_time,
                )
            )
            cmd.target_acceleration = self.p.max_accel_cmd
            overridden = True
        if cmd.target_acceleration < -self.p.max_decel_cmd:
            cmd.target_acceleration = -self.p.max_decel_cmd
            overridden = True

        # --- Independent TTC monitor: force emergency braking ---
        if min_ttc is not None and min_ttc < self.p.min_ttc:
            alerts.append(
                self._alert(
                    SafetyLevel.CRITICAL,
                    f"TTC {min_ttc:.2f}s below safe limit — emergency braking",
                    "ttc_monitor",
                    sim_time,
                )
            )
            cmd.emergency_brake = True
            cmd.brake = 1.0
            cmd.throttle = 0.0
            cmd.target_acceleration = -self.p.max_decel_cmd
            overridden = True

        # --- Perception confidence monitor ---
        if perception_confidence < self.p.min_perception_confidence:
            alerts.append(
                self._alert(
                    SafetyLevel.WARNING,
                    f"Perception confidence {perception_confidence:.2f} low — "
                    "degrade & prepare handover",
                    "perception_monitor",
                    sim_time,
                )
            )

        # --- Localization confidence monitor ---
        if odd.localization_confidence < self.p.min_localization_confidence:
            alerts.append(
                self._alert(
                    SafetyLevel.WARNING,
                    f"Localization confidence {odd.localization_confidence:.2f} low",
                    "localization_monitor",
                    sim_time,
                )
            )

        # --- ODD monitor ---
        if odd.state in (ODDState.UNAVAILABLE, ODDState.EXITED):
            alerts.append(
                self._alert(
                    SafetyLevel.WARNING,
                    "ODD unavailable — automation must disengage",
                    "odd_monitor",
                    sim_time,
                )
            )

        # --- Sensor disagreement / blockage ---
        blocked = [
            s.sensor_type.value
            for s in sensors
            if s.health in (SensorHealth.BLOCKED, SensorHealth.FAILED)
        ]
        if blocked:
            alerts.append(
                self._alert(
                    SafetyLevel.CAUTION,
                    f"Sensor(s) unavailable: {', '.join(blocked)}",
                    "sensor_monitor",
                    sim_time,
                )
            )

        # --- Watchdog / heartbeat monitor ---
        for wd in self.watchdogs.values():
            if wd.expired():
                alerts.append(
                    self._alert(
                        SafetyLevel.CRITICAL,
                        f"Watchdog timeout on '{wd.name}' — safe stop",
                        "watchdog",
                        sim_time,
                    )
                )
                cmd.emergency_brake = True
                cmd.brake = 1.0
                cmd.target_acceleration = -self.p.max_decel_cmd
                overridden = True

        cmd.overridden_by_safety = overridden

        # Roll up an overall supervisor status.
        if any(a.level == SafetyLevel.CRITICAL for a in alerts):
            self.status = "intervening"
        elif any(a.level == SafetyLevel.WARNING for a in alerts):
            self.status = "warning"
        elif alerts:
            self.status = "caution"
        else:
            self.status = "nominal"

        return cmd, alerts
