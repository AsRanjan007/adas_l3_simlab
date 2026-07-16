// TypeScript mirror of the backend Pydantic schemas (app/core/schemas.py).
// Kept intentionally close to the JSON shape streamed over the WebSocket.

export interface Vector2 { x: number; y: number }

export interface VehicleState {
  id: string
  type: string
  x: number
  y: number
  heading: number
  velocity: number
  acceleration: number
  steering_angle: number
  yaw_rate: number
  lane: number
  length: number
  width: number
  is_ego: boolean
}

export interface DetectedObject {
  track_id: string
  type: string
  x: number
  y: number
  vx: number
  vy: number
  heading: number
  length: number
  width: number
  lane: number
  confidence: number
  distance: number
  relative_speed: number
  ttc: number | null
  collision_risk: number
  detected_by: string[]
}

export interface SensorState {
  sensor_type: string
  health: string
  confidence: number
  latency_ms: number
  noise_level: number
  detections: number
  timestamp: number
  failure: string | null
}

export interface ODDStatus {
  state: string
  reasons: string[]
  distance_to_boundary: number | null
  road_type: string
  weather: string
  lighting: string
  localization_confidence: number
  lane_marking_quality: number
  supported: boolean
}

export interface DriverStatus {
  state: string
  eyes_on_road: boolean
  hands_on_wheel: boolean
  drowsiness: number
  distraction: number
  phone_use: boolean
  availability: number
  takeover_readiness_s: number
}

export interface TakeoverRequest {
  active: boolean
  state: string
  reason: string | null
  severity: string
  remaining_s: number
  total_s: number
  visual_alert: boolean
  audio_alert: boolean
  haptic_alert: boolean
  suggested_action: string | null
  driver_acknowledged: boolean
}

export interface SafetyAlert {
  id: string
  level: string
  message: string
  source: string
  timestamp: number
}

export interface ControlCommand {
  throttle: number
  brake: number
  steering: number
  target_acceleration: number
  emergency_brake: boolean
  overridden_by_safety: boolean
}

export interface PlannerState {
  behaviour: string
  target_speed: number
  target_acceleration: number
  lead_distance: number | null
  lead_id: string | null
  time_gap: number
  reference_path: Vector2[]
  corridor_left: Vector2[]
  corridor_right: Vector2[]
  selected_cost: number
  valid: boolean
}

export interface MRMStatus {
  active: boolean
  strategy: string | null
  reasoning: string | null
  target_lane: number | null
  completed: boolean
}

export interface Metrics {
  sim_time: number
  collisions: number
  near_misses: number
  min_ttc: number | null
  min_obstacle_distance: number | null
  lane_departures: number
  lane_center_error: number
  speed_violations: number
  harsh_braking_events: number
  harsh_steering_events: number
  max_acceleration: number
  max_deceleration: number
  max_jerk: number
  takeover_response_time: number | null
  mrm_completed: boolean
}

export interface LaneInfo {
  current_lane: number
  num_lanes: number
  lane_width: number
  lane_center_y: number
  lateral_offset: number
  heading_error: number
  speed_limit: number
}

export interface SimulationState {
  frame: number
  sim_time: number
  status: string
  scenario_id: string | null
  scenario_name: string | null
  ego: VehicleState
  npcs: VehicleState[]
  objects: DetectedObject[]
  sensors: SensorState[]
  automation_level: string
  driving_mode: string
  odd: ODDStatus
  driver: DriverStatus
  takeover: TakeoverRequest
  planner: PlannerState
  control: ControlCommand
  mrm: MRMStatus
  lane: LaneInfo
  alerts: SafetyAlert[]
  metrics: Metrics
  scenario_result: string
  messages: string[]
}

export interface ScenarioSummary {
  id: string
  name: string
  description: string
  region: string
  road_type: string
  weather: string
  max_duration_s: number
}
