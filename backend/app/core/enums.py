"""Enumerations shared across the ADAS L3+ simulation platform.

These enums form the vocabulary of the whole system: automation levels,
driving modes, behaviour states, ODD states, driver states and so on.
Keeping them centralised guarantees the backend, API schemas and (via the
generated JSON) the frontend all agree on the exact set of allowed values.
"""

from __future__ import annotations

from enum import Enum


class AutomationLevel(str, Enum):
    """SAE-inspired automation levels used by the simulator."""

    MANUAL = "manual"  # L0 - human drives
    ADAS = "adas"  # L1 - single assistance (e.g. ACC only)
    L2_SUPERVISED = "l2_supervised"  # L2 - combined, driver supervises
    L3_CONDITIONAL = "l3_conditional"  # L3 - system drives within ODD


class DrivingMode(str, Enum):
    """High level driving mode surfaced on the HMI.

    This is the mode that colours the dashboard; it is derived from the
    automation level combined with the current safety / takeover situation.
    """

    MANUAL = "manual"
    ADAS_ASSIST = "adas_assist"
    L2_SUPERVISED = "l2_supervised"
    L3_CONDITIONAL = "l3_conditional"
    TAKEOVER_REQUESTED = "takeover_requested"
    MINIMUM_RISK_MANOEUVRE = "minimum_risk_manoeuvre"
    EMERGENCY_INTERVENTION = "emergency_intervention"
    SYSTEM_UNAVAILABLE = "system_unavailable"
    SENSOR_DEGRADED = "sensor_degraded"


class BehaviourState(str, Enum):
    """Discrete behaviour planner states (finite state machine)."""

    KEEP_LANE = "keep_lane"
    FOLLOW_VEHICLE = "follow_vehicle"
    STOP = "stop"
    YIELD = "yield"
    CHANGE_LANE_LEFT = "change_lane_left"
    CHANGE_LANE_RIGHT = "change_lane_right"
    MERGE = "merge"
    EXIT_HIGHWAY = "exit_highway"
    OVERTAKE = "overtake"
    AVOID_OBSTACLE = "avoid_obstacle"
    YIELD_PEDESTRIAN = "yield_pedestrian"
    YIELD_EMERGENCY_VEHICLE = "yield_emergency_vehicle"
    PREPARE_TAKEOVER = "prepare_takeover"
    MINIMUM_RISK_MANOEUVRE = "minimum_risk_manoeuvre"
    EMERGENCY_STOP = "emergency_stop"


class ODDState(str, Enum):
    """Operational Design Domain availability states."""

    AVAILABLE = "available"
    APPROACHING_BOUNDARY = "approaching_boundary"
    DEGRADED = "degraded"
    UNAVAILABLE = "unavailable"
    EXITED = "exited"


class DriverState(str, Enum):
    """Driver availability / readiness classification."""

    ATTENTIVE = "attentive"
    DISTRACTED = "distracted"
    DROWSY = "drowsy"
    HANDS_OFF = "hands_off"
    UNAVAILABLE = "unavailable"


class TakeoverState(str, Enum):
    """States of the Level 3 transition-demand (takeover) state machine."""

    AUTOMATION_AVAILABLE = "automation_available"
    AUTOMATION_READY = "automation_ready"
    AUTOMATION_ACTIVE = "automation_active"
    DRIVER_MONITORING = "driver_monitoring"
    TAKEOVER_PREPARATION = "takeover_preparation"
    TAKEOVER_REQUESTED = "takeover_requested"
    TAKEOVER_COUNTDOWN = "takeover_countdown"
    DRIVER_ACKNOWLEDGED = "driver_acknowledged"
    MANUAL_CONTROL_TRANSFERRED = "manual_control_transferred"
    DRIVER_NOT_RESPONDING = "driver_not_responding"
    MINIMUM_RISK_MANOEUVRE = "minimum_risk_manoeuvre"
    VEHICLE_STOPPED = "vehicle_stopped"


class ObjectType(str, Enum):
    """Classification of road users and obstacles."""

    CAR = "car"
    TRUCK = "truck"
    BUS = "bus"
    MOTORCYCLE = "motorcycle"
    AUTO_RICKSHAW = "auto_rickshaw"
    BICYCLE = "bicycle"
    PEDESTRIAN = "pedestrian"
    ANIMAL = "animal"
    EMERGENCY_VEHICLE = "emergency_vehicle"
    STATIC_OBSTACLE = "static_obstacle"
    UNKNOWN = "unknown"


class SensorType(str, Enum):
    """Simulated sensor modalities."""

    CAMERA_FRONT = "camera_front"
    CAMERA_SURROUND = "camera_surround"
    RADAR = "radar"
    LIDAR = "lidar"
    ULTRASONIC = "ultrasonic"
    GNSS = "gnss"
    IMU = "imu"
    DRIVER_CAMERA = "driver_camera"


class SensorHealth(str, Enum):
    """Health status reported by every sensor."""

    OK = "ok"
    DEGRADED = "degraded"
    BLOCKED = "blocked"
    FAILED = "failed"


class Weather(str, Enum):
    """Environmental weather conditions affecting perception."""

    CLEAR = "clear"
    RAIN = "rain"
    HEAVY_RAIN = "heavy_rain"
    FOG = "fog"
    DUST = "dust"


class Lighting(str, Enum):
    """Ambient lighting conditions."""

    DAY = "day"
    DUSK = "dusk"
    NIGHT = "night"
    NIGHT_GLARE = "night_glare"


class RoadType(str, Enum):
    """Supported road categories (drives ODD evaluation)."""

    HIGHWAY = "highway"
    EXPRESSWAY = "expressway"
    URBAN = "urban"
    RURAL = "rural"
    VILLAGE = "village"


class SimStatus(str, Enum):
    """Top level simulation lifecycle status."""

    IDLE = "idle"
    RUNNING = "running"
    PAUSED = "paused"
    STOPPED = "stopped"
    FINISHED = "finished"


class SafetyLevel(str, Enum):
    """Severity levels used by safety alerts and takeover requests."""

    INFO = "info"
    CAUTION = "caution"
    WARNING = "warning"
    CRITICAL = "critical"


class ScenarioResult(str, Enum):
    """Outcome of a scenario run against its pass/fail criteria."""

    PASS = "pass"
    FAIL = "fail"
    RUNNING = "running"
    INCONCLUSIVE = "inconclusive"
