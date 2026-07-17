# Module reference

Every module lives under `backend/app/` and exposes a small, typed interface.

## core
- `enums.py` — shared vocabulary (automation levels, modes, states, types).
- `schemas.py` — Pydantic data contract (`SimulationState` and its parts).
- `config.py` — layered configuration (dataclass defaults → YAML → env vars).

## simulation
- `road.py` — `Road`: straight multi-lane geometry; `lane_center_y`, `lane_of`,
  `lateral_offset`, `shoulder_y`, ODD-boundary support.
- `npc.py` — `NPCController` (Intelligent-Driver-Model longitudinal policy +
  lateral lane keeping) and `BehaviourProfile` (aggressiveness, lane discipline,
  gap acceptance, cut-in probability, … including an `indian_mixed` preset).
- `engine.py` — `SimulationEngine`: the orchestrator. Owns every module, runs
  the per-tick pipeline, handles triggers/faults, evaluates pass/fail and builds
  the `SimulationState` snapshot.

## vehicle
- `dynamics.py` — `BicycleModel` (jerk-limited, envelope-clamped kinematic
  bicycle integrator) and `integrate_npc` (simple NPC integrator).

## sensors
- `sensor_suite.py` — `SensorSuite` aggregating `RadarSensor`,
  `FrontCameraSensor`, `LidarSensor`, `UltrasonicSensor` and `GNSSIMU`. Handles
  range/FOV gating, weather/lighting degradation, noise, latency, health and
  fault injection. Emits `RawDetection`s and `SensorState` telemetry.

## fusion
- `kalman.py` — `KalmanTrack` (constant-velocity filter, state `[x,y,vx,vy]`)
  and `MultiObjectTracker` (nearest-neighbour association, track birth/death).

## perception
- `ttc.py` — `longitudinal_ttc`, `collision_risk`.
- `pipeline.py` — `PerceptionPipeline`: confidence-weighted multi-sensor fusion,
  tracking, and enrichment into `DetectedObject`s (lane, distance, relative
  speed, TTC, collision risk, detecting sensors).

## localization
- `localizer.py` — `Localizer`: complementary GNSS/IMU + dead-reckoning blend
  with map matching to recover global + lane-relative pose, confidence and
  uncertainty; reports distance to the ODD boundary.

## odd
- `odd_manager.py` — `ODDManager`: rule-based ODD evaluation across road type,
  weather, lighting, speed, traffic density, lane-marking quality, localization
  confidence, sensor health and driver availability, with human-readable
  reasons and states (available / approaching / degraded / unavailable / exited).

## driver_monitoring
- `driver_monitor.py` — `DriverMonitor`: attentiveness, drowsiness, distraction,
  phone use, availability and takeover readiness; models a driver that responds
  to or ignores a takeover request.

## planning
- `behaviour.py` — `BehaviourPlanner`: FSM selecting keep-lane / follow / yield /
  lane-change / avoid-obstacle / prepare-takeover / MRM / emergency-stop, with
  gap acceptance (blind-spot + rear-speed) and Evasive Steering Assist.
- `motion.py` — `MotionPlanner`: reference path, drivable corridor, candidate
  speed profiles evaluated by weighted cost (collision, comfort, progress).

## control
- `controllers.py` — `ACCController` (speed + constant-time-gap following with
  stop-and-go), `LaneKeepController` (Stanley), `AEBController` (staged braking).

## safety
- `takeover.py` — `TakeoverStateMachine`: the L3 transition-demand workflow with
  a configurable countdown and multi-modal alerts.
- `mrm.py` — `MRMPlanner`: selects and executes a minimum-risk manoeuvre
  (maintain-lane / move-to-shoulder / clear-intersection) to a safe stop.
- `supervisor.py` — `SafetySupervisor`: independent arbitration + watchdogs.

## scenarios
- `schema.py` — Pydantic scenario models (road, ego, participants, environment,
  triggers, pass criteria).
- `loader.py` — `ScenarioCatalogue`: load/validate/list/save scenarios.

## metrics
- `metrics.py` — `MetricsCollector`: safety & comfort KPIs, bounding-box
  collision/near-miss detection.

## logging
- `event_log.py` — `EventLogger` / `RunRecord`: timeline events + per-frame
  recording, JSON and CSV export.

## api
- `session.py` — `SimulationSession`: async stepping loop + WebSocket
  broadcast + command dispatch + run archive.
- `routes.py` — REST + WebSocket endpoints.

## tools
- `run_all_scenarios.py` — headless scenario regression runner (CI gate).
