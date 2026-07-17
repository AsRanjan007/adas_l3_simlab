"""Configuration system.

Configuration is layered: sane dataclass defaults -> optional YAML file ->
environment variables. All tuning lives here rather than being scattered as
magic numbers through the modules (coding standard 26).
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field, asdict
from typing import Any

import yaml


@dataclass
class VehicleParams:
    """Physical parameters of the ego vehicle (kinematic bicycle model)."""

    wheelbase: float = 2.7  # m
    mass: float = 1500.0  # kg
    length: float = 4.5  # m
    width: float = 1.8  # m
    max_steer: float = 0.6  # rad (~34 deg)
    max_steer_rate: float = 0.8  # rad/s
    max_acceleration: float = 3.0  # m/s^2
    max_braking: float = 8.0  # m/s^2 (comfort/emergency envelope)
    max_jerk: float = 5.0  # m/s^3
    reaction_delay: float = 0.2  # s actuation delay


@dataclass
class ACCParams:
    """Adaptive Cruise Control tuning."""

    default_target_speed: float = 27.0  # m/s
    default_time_gap: float = 1.8  # s
    min_gap: float = 5.0  # m standstill distance
    kp_speed: float = 0.6
    kp_gap: float = 0.45
    kd_gap: float = 0.6
    comfort_decel: float = 2.5  # m/s^2


@dataclass
class LaneKeepParams:
    """Lane keeping (Stanley-style) controller tuning."""

    k_crosstrack: float = 0.6
    k_heading: float = 1.2
    k_soft: float = 1.0  # softening term to avoid divide-by-zero at low speed


@dataclass
class AEBParams:
    """Automatic Emergency Braking thresholds."""

    warn_ttc: float = 2.6  # s -> forward collision warning
    partial_ttc: float = 1.8  # s -> partial braking
    full_ttc: float = 1.1  # s -> full emergency braking
    partial_decel: float = 4.0  # m/s^2
    full_decel: float = 8.0  # m/s^2


@dataclass
class SafetyParams:
    """Independent safety supervisor limits."""

    min_ttc: float = 1.0  # s below which emergency braking is forced
    max_lateral_accel: float = 4.0  # m/s^2
    max_steer_rate: float = 0.9  # rad/s
    max_accel_cmd: float = 3.5  # m/s^2
    max_decel_cmd: float = 9.0  # m/s^2
    module_timeout_s: float = 0.5  # watchdog timeout
    min_perception_confidence: float = 0.35
    min_localization_confidence: float = 0.4
    near_miss_distance: float = 2.0  # m


@dataclass
class TakeoverParams:
    """Level 3 takeover / transition-demand tuning."""

    countdown_s: float = 10.0  # configurable takeover budget
    prepare_lead_s: float = 3.0  # advance warning before the countdown starts
    escalate_at_s: float = 4.0  # remaining time when warnings intensify


@dataclass
class SimParams:
    """Simulation loop parameters."""

    dt: float = 0.05  # s (20 Hz)
    real_time_factor: float = 1.0  # 1.0 = real time, >1 faster
    max_duration_s: float = 120.0
    seed: int = 42
    deterministic: bool = True


@dataclass
class ODDParams:
    """ODD boundary thresholds."""

    min_speed: float = 0.0  # m/s
    max_speed: float = 35.0  # m/s (~126 km/h)
    max_traffic_density: float = 0.9  # 0..1
    min_lane_marking_quality: float = 0.45
    min_localization_confidence: float = 0.45
    boundary_warn_distance: float = 150.0  # m to ODD edge -> approaching


@dataclass
class AppConfig:
    """Top level configuration aggregating all sub-configs."""

    vehicle: VehicleParams = field(default_factory=VehicleParams)
    acc: ACCParams = field(default_factory=ACCParams)
    lane_keep: LaneKeepParams = field(default_factory=LaneKeepParams)
    aeb: AEBParams = field(default_factory=AEBParams)
    safety: SafetyParams = field(default_factory=SafetyParams)
    takeover: TakeoverParams = field(default_factory=TakeoverParams)
    sim: SimParams = field(default_factory=SimParams)
    odd: ODDParams = field(default_factory=ODDParams)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _apply_overrides(cfg: AppConfig, data: dict[str, Any]) -> None:
    """Apply a nested dict of overrides onto the dataclass config in place."""

    for section, values in data.items():
        target = getattr(cfg, section, None)
        if target is None or not isinstance(values, dict):
            continue
        for key, value in values.items():
            if hasattr(target, key):
                setattr(target, key, value)


def load_config(path: str | None = None) -> AppConfig:
    """Load configuration from YAML (if present) then env var overrides.

    Environment variables of the form ``ADAS_SIM_DT`` map to ``sim.dt``.
    """

    cfg = AppConfig()

    path = path or os.environ.get("ADAS_CONFIG")
    if path and os.path.exists(path):
        with open(path, "r", encoding="utf-8") as handle:
            data = yaml.safe_load(handle) or {}
        _apply_overrides(cfg, data)

    # Selected environment overrides for containerised deployment.
    if "ADAS_SIM_DT" in os.environ:
        cfg.sim.dt = float(os.environ["ADAS_SIM_DT"])
    if "ADAS_SIM_SEED" in os.environ:
        cfg.sim.seed = int(os.environ["ADAS_SIM_SEED"])
    if "ADAS_TAKEOVER_COUNTDOWN" in os.environ:
        cfg.takeover.countdown_s = float(os.environ["ADAS_TAKEOVER_COUNTDOWN"])

    return cfg
