"""Operational Design Domain (ODD) manager.

Evaluates, every frame, whether Level 3 automation may remain active. It checks
road type, lane-marking quality, speed range, traffic density, weather,
visibility, sensor health, localization confidence and map/geographic limits.
Crucially it *explains* why automation is unavailable or being disengaged
(section 7) by returning human-readable reasons.
"""

from __future__ import annotations

from ..core.config import ODDParams
from ..core.enums import (
    Lighting,
    ODDState,
    RoadType,
    SensorHealth,
    Weather,
)
from ..core.schemas import ODDStatus, SensorState


class ODDManager:
    """Rule-based ODD evaluator producing an :class:`ODDStatus`."""

    # Road types where L3 is permitted in this simulator.
    SUPPORTED_ROADS = {RoadType.HIGHWAY, RoadType.EXPRESSWAY, RoadType.URBAN}

    def __init__(self, params: ODDParams) -> None:
        self.p = params

    def evaluate(
        self,
        road_type: RoadType,
        weather: Weather,
        lighting: Lighting,
        ego_speed: float,
        traffic_density: float,
        lane_marking_quality: float,
        localization_confidence: float,
        sensors: list[SensorState],
        distance_to_boundary: float | None,
        driver_available: bool,
        forced_state: ODDState | None = None,
    ) -> ODDStatus:
        """Return the current ODD status with reasons.

        ``forced_state`` allows a scenario/fault to pin the ODD (e.g. an
        "ODD unavailable" trigger) while still reporting genuine reasons.
        """

        reasons: list[str] = []
        supported = True

        if road_type not in self.SUPPORTED_ROADS:
            reasons.append(f"Road type '{road_type.value}' not in supported ODD")
            supported = False

        if ego_speed > self.p.max_speed:
            reasons.append(
                f"Speed {ego_speed:.1f} m/s exceeds ODD max {self.p.max_speed:.0f}"
            )
            supported = False

        if lane_marking_quality < self.p.min_lane_marking_quality:
            reasons.append(
                f"Lane-marking quality {lane_marking_quality:.2f} below "
                f"{self.p.min_lane_marking_quality:.2f}"
            )
            supported = False

        if localization_confidence < self.p.min_localization_confidence:
            reasons.append(
                f"Localization confidence {localization_confidence:.2f} too low"
            )
            supported = False

        if traffic_density > self.p.max_traffic_density:
            reasons.append("Traffic density above ODD limit")
            supported = False

        if weather in (Weather.HEAVY_RAIN, Weather.FOG):
            reasons.append(f"Adverse weather: {weather.value}")
            supported = False

        # Critical perception sensor blocked/failed -> outside ODD.
        blocked = [
            s.sensor_type.value
            for s in sensors
            if s.health in (SensorHealth.BLOCKED, SensorHealth.FAILED)
            and s.sensor_type.value in ("camera_front", "radar", "lidar", "gnss")
        ]
        if blocked:
            reasons.append(f"Critical sensor(s) unavailable: {', '.join(blocked)}")
            supported = False

        if not driver_available:
            reasons.append("Driver unavailable (fallback readiness lost)")

        # Determine the state.
        if forced_state is not None:
            state = forced_state
            if state in (ODDState.UNAVAILABLE, ODDState.EXITED) and not reasons:
                reasons.append("ODD boundary reached (scenario trigger)")
        elif not supported:
            state = ODDState.DEGRADED if len(reasons) == 1 else ODDState.UNAVAILABLE
        elif (
            distance_to_boundary is not None
            and distance_to_boundary <= self.p.boundary_warn_distance
        ):
            state = ODDState.APPROACHING_BOUNDARY
            reasons.append(
                f"ODD boundary in {distance_to_boundary:.0f} m"
            )
        else:
            state = ODDState.AVAILABLE

        if state == ODDState.AVAILABLE and not reasons:
            reasons.append("All ODD conditions satisfied")

        return ODDStatus(
            state=state,
            reasons=reasons,
            distance_to_boundary=distance_to_boundary,
            road_type=road_type,
            weather=weather,
            lighting=lighting,
            localization_confidence=round(localization_confidence, 3),
            lane_marking_quality=round(lane_marking_quality, 3),
            supported=supported and state
            in (ODDState.AVAILABLE, ODDState.APPROACHING_BOUNDARY),
        )
