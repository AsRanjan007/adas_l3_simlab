"""Strongly typed Pydantic schemas — the data contract of the platform.

Every message that crosses a module boundary or the WebSocket/REST API is one
of these models. They are intentionally serialisation friendly (plain floats,
enums as strings) so the same JSON shape is consumed by the TypeScript frontend.
"""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field

from .enums import (
    AutomationLevel,
    BehaviourState,
    DriverState,
    DrivingMode,
    Lighting,
    ObjectType,
    ODDState,
    RoadType,
    SafetyLevel,
    ScenarioResult,
    SensorHealth,
    SensorType,
    SimStatus,
    TakeoverState,
    Weather,
)


class Vector2(BaseModel):
    """A 2D vector / point in world coordinates (metres)."""

    x: float = 0.0
    y: float = 0.0


class VehicleState(BaseModel):
    """Complete kinematic state of a vehicle (ego or NPC)."""

    id: str
    type: ObjectType = ObjectType.CAR
    x: float
    y: float
    heading: float  # radians, 0 = +x (east)
    velocity: float  # m/s along heading
    acceleration: float = 0.0  # m/s^2
    steering_angle: float = 0.0  # radians
    yaw_rate: float = 0.0  # rad/s
    lane: int = 0  # 0 = rightmost lane
    length: float = 4.5
    width: float = 1.8
    is_ego: bool = False


class DetectedObject(BaseModel):
    """A perceived object produced by the perception / fusion pipeline."""

    track_id: str
    type: ObjectType
    x: float
    y: float
    vx: float = 0.0
    vy: float = 0.0
    heading: float = 0.0
    length: float = 4.5
    width: float = 1.8
    lane: int = 0
    confidence: float = 1.0
    distance: float = 0.0  # longitudinal distance from ego (m)
    relative_speed: float = 0.0  # closing speed (m/s, positive = approaching)
    ttc: Optional[float] = None  # time to collision (s), None if diverging
    collision_risk: float = 0.0  # 0..1
    detected_by: list[SensorType] = Field(default_factory=list)


class SensorState(BaseModel):
    """Per-sensor telemetry: health, latency, noise and failure state."""

    sensor_type: SensorType
    health: SensorHealth = SensorHealth.OK
    confidence: float = 1.0
    latency_ms: float = 0.0
    noise_level: float = 0.0
    detections: int = 0
    timestamp: float = 0.0
    failure: Optional[str] = None


class ODDStatus(BaseModel):
    """Operational Design Domain evaluation result."""

    state: ODDState = ODDState.AVAILABLE
    reasons: list[str] = Field(default_factory=list)
    distance_to_boundary: Optional[float] = None  # metres, None = unknown
    road_type: RoadType = RoadType.HIGHWAY
    weather: Weather = Weather.CLEAR
    lighting: Lighting = Lighting.DAY
    localization_confidence: float = 1.0
    lane_marking_quality: float = 1.0
    supported: bool = True


class DriverStatus(BaseModel):
    """Driver monitoring output."""

    state: DriverState = DriverState.ATTENTIVE
    eyes_on_road: bool = True
    hands_on_wheel: bool = True
    drowsiness: float = 0.0  # 0..1
    distraction: float = 0.0  # 0..1
    phone_use: bool = False
    availability: float = 1.0  # 0..1 readiness to take over
    takeover_readiness_s: float = 0.0  # estimated time to be ready (s)


class TakeoverRequest(BaseModel):
    """A Level 3 transition demand shown to the driver."""

    active: bool = False
    state: TakeoverState = TakeoverState.AUTOMATION_ACTIVE
    reason: Optional[str] = None
    severity: SafetyLevel = SafetyLevel.INFO
    remaining_s: float = 0.0  # remaining response time
    total_s: float = 10.0
    visual_alert: bool = False
    audio_alert: bool = False
    haptic_alert: bool = False
    suggested_action: Optional[str] = None
    driver_acknowledged: bool = False


class SafetyAlert(BaseModel):
    """A single alert emitted by the safety supervisor."""

    id: str
    level: SafetyLevel
    message: str
    source: str
    timestamp: float = 0.0


class ControlCommand(BaseModel):
    """Actuation command from the controller after safety arbitration."""

    throttle: float = 0.0  # 0..1
    brake: float = 0.0  # 0..1
    steering: float = 0.0  # radians, target steering angle
    target_acceleration: float = 0.0  # m/s^2 requested
    emergency_brake: bool = False
    overridden_by_safety: bool = False


class PlannerState(BaseModel):
    """Behaviour + motion planner output surfaced to the HMI."""

    behaviour: BehaviourState = BehaviourState.KEEP_LANE
    target_speed: float = 0.0
    target_acceleration: float = 0.0
    lead_distance: Optional[float] = None
    lead_id: Optional[str] = None
    time_gap: float = 2.0
    reference_path: list[Vector2] = Field(default_factory=list)
    corridor_left: list[Vector2] = Field(default_factory=list)
    corridor_right: list[Vector2] = Field(default_factory=list)
    selected_cost: float = 0.0
    valid: bool = True


class MRMStatus(BaseModel):
    """Minimum-risk manoeuvre planner status."""

    active: bool = False
    strategy: Optional[str] = None
    reasoning: Optional[str] = None
    target_lane: Optional[int] = None
    completed: bool = False


class Metrics(BaseModel):
    """Live metrics accumulated over a run."""

    sim_time: float = 0.0
    collisions: int = 0
    near_misses: int = 0
    min_ttc: Optional[float] = None
    min_obstacle_distance: Optional[float] = None
    lane_departures: int = 0
    lane_center_error: float = 0.0
    speed_violations: int = 0
    harsh_braking_events: int = 0
    harsh_steering_events: int = 0
    max_acceleration: float = 0.0
    max_deceleration: float = 0.0
    max_jerk: float = 0.0
    takeover_response_time: Optional[float] = None
    mrm_completed: bool = False


class LaneInfo(BaseModel):
    """Lane / road geometry relevant to the ego at this instant."""

    current_lane: int = 0
    num_lanes: int = 2
    lane_width: float = 3.5
    lane_center_y: float = 0.0
    lateral_offset: float = 0.0  # signed distance from lane centre (m)
    heading_error: float = 0.0  # radians
    speed_limit: float = 27.0  # m/s (~97 km/h)


class SimulationState(BaseModel):
    """The full per-frame snapshot streamed over the WebSocket.

    This is the single source of truth the frontend renders. It aggregates
    every module's output for the current simulation tick.
    """

    frame: int = 0
    sim_time: float = 0.0
    status: SimStatus = SimStatus.IDLE
    scenario_id: Optional[str] = None
    scenario_name: Optional[str] = None

    ego: VehicleState
    npcs: list[VehicleState] = Field(default_factory=list)
    objects: list[DetectedObject] = Field(default_factory=list)
    sensors: list[SensorState] = Field(default_factory=list)

    automation_level: AutomationLevel = AutomationLevel.MANUAL
    driving_mode: DrivingMode = DrivingMode.MANUAL

    odd: ODDStatus
    driver: DriverStatus
    takeover: TakeoverRequest
    planner: PlannerState
    control: ControlCommand
    mrm: MRMStatus
    lane: LaneInfo

    alerts: list[SafetyAlert] = Field(default_factory=list)
    metrics: Metrics

    scenario_result: ScenarioResult = ScenarioResult.RUNNING
    messages: list[str] = Field(default_factory=list)


class SimEvent(BaseModel):
    """A discrete, time-stamped event recorded to the event log / timeline."""

    sim_time: float
    frame: int
    category: str  # e.g. "takeover", "collision", "fault", "behaviour"
    level: SafetyLevel = SafetyLevel.INFO
    message: str
    data: dict = Field(default_factory=dict)
