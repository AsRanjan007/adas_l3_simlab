"""Scenario definition schema.

Scenarios are human-readable YAML/JSON files describing the road, the initial
ego state, traffic participants, environment, timed trigger events and the
pass/fail criteria (sections 17 & 18). These Pydantic models validate a
scenario on load and are the contract used by the scenario editor.
"""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field

from ..core.enums import (
    Lighting,
    ObjectType,
    RoadType,
    SensorType,
    Weather,
)


class RoadSpec(BaseModel):
    """Road layout for a scenario."""

    type: RoadType = RoadType.HIGHWAY
    num_lanes: int = 3
    lane_width: float = 3.5
    length: float = 2000.0
    speed_limit: float = 27.0  # m/s
    lane_marking_quality: float = 1.0
    odd_boundary_x: Optional[float] = None


class EgoSpec(BaseModel):
    """Initial ego state and automation intent."""

    x: float = 0.0
    lane: int = 1
    speed: float = 25.0
    target_speed: float = 27.0
    time_gap: float = 1.8
    automation: str = "l3_conditional"  # requested automation level


class ParticipantSpec(BaseModel):
    """A traffic participant (vehicle / pedestrian / cyclist / obstacle)."""

    id: str
    type: ObjectType = ObjectType.CAR
    lane: int = 1
    x: float = 50.0  # initial longitudinal position (m)
    speed: float = 20.0  # m/s (0 for static / crossing on-trigger)
    y: Optional[float] = None  # explicit lateral position (else lane centre)
    heading: Optional[float] = None  # radians; default = +x
    length: Optional[float] = None
    width: Optional[float] = None
    crossing: bool = False  # pedestrian/cyclist that crosses the road


class EnvironmentSpec(BaseModel):
    """Weather / lighting / traffic conditions."""

    weather: Weather = Weather.CLEAR
    lighting: Lighting = Lighting.DAY
    traffic_density: float = 0.3  # 0..1
    profile: str = "disciplined"  # NPC behaviour profile name


class TriggerSpec(BaseModel):
    """A timed event injected during the run.

    ``action`` is a verb understood by the trigger engine, e.g.
    ``inject_fault``, ``cut_in``, ``pedestrian_cross``, ``lose_lane_markings``,
    ``set_weather``, ``odd_exit``, ``driver_ignore``, ``driver_ack``,
    ``request_lane_change``, ``emergency_vehicle``.
    """

    time: float  # sim seconds at which to fire
    action: str
    params: dict = Field(default_factory=dict)
    description: str = ""


class PassCriteria(BaseModel):
    """Measurable pass/fail thresholds (section 20)."""

    max_collisions: int = 0
    min_ttc: Optional[float] = None  # run fails if TTC ever drops below this
    max_lane_departures: Optional[int] = None
    require_mrm: bool = False  # a safe MRM stop must be completed
    require_takeover_ack: bool = False  # driver must acknowledge takeover
    max_min_obstacle_distance: Optional[float] = None  # informational


class Scenario(BaseModel):
    """A complete, validated scenario definition."""

    id: str
    name: str
    description: str = ""
    region: str = "generic"  # generic | india | europe | usa | mixed
    road: RoadSpec = Field(default_factory=RoadSpec)
    ego: EgoSpec = Field(default_factory=EgoSpec)
    participants: list[ParticipantSpec] = Field(default_factory=list)
    environment: EnvironmentSpec = Field(default_factory=EnvironmentSpec)
    triggers: list[TriggerSpec] = Field(default_factory=list)
    pass_criteria: PassCriteria = Field(default_factory=PassCriteria)
    max_duration_s: float = 60.0
    expected_behaviour: str = ""


# Faults that can be injected via a trigger or the API map sensor names here.
SENSOR_NAME_MAP = {
    "camera": SensorType.CAMERA_FRONT,
    "camera_front": SensorType.CAMERA_FRONT,
    "surround": SensorType.CAMERA_SURROUND,
    "radar": SensorType.RADAR,
    "lidar": SensorType.LIDAR,
    "ultrasonic": SensorType.ULTRASONIC,
    "gnss": SensorType.GNSS,
    "gps": SensorType.GNSS,
    "imu": SensorType.IMU,
}
