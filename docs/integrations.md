# Integration guide (CARLA / SUMO / ROS 2 / ONNX)

The platform is designed with an abstraction seam so higher-fidelity backends
can replace the lightweight built-in simulator **without** touching the ADAS
logic. None of these are required to run the base application.

## Simulation-backend abstraction

The engine consumes and produces the typed schemas in `app/core/schemas.py`.
Any backend that can supply `VehicleState` (ego + NPCs) and accept a
`ControlCommand` can drive the same perception → planning → safety stack. The
recommended seam is a `WorldAdapter` protocol:

```python
class WorldAdapter(Protocol):
    def reset(self, scenario) -> None: ...
    def ego_state(self) -> VehicleState: ...
    def npc_states(self) -> list[VehicleState]: ...
    def apply_control(self, cmd: ControlCommand, dt: float) -> None: ...
    def step(self, dt: float) -> None: ...
```

The built-in `SimulationEngine` is the reference implementation. Adapters below
implement the same shape.

## CARLA

1. Install CARLA (0.9.15+) and the `carla` Python API.
2. Implement `CarlaWorldAdapter`:
   - `reset()` spawns the ego + traffic from the scenario.
   - `ego_state()` / `npc_states()` read CARLA actor transforms/velocities and
     convert them to `VehicleState`.
   - `apply_control()` maps `ControlCommand` (throttle/brake/steer) to
     `carla.VehicleControl`.
3. Optionally replace the sensor suite with CARLA camera/LiDAR/radar sensors,
   feeding real detections into `PerceptionPipeline`.
4. Set `ADAS_WORLD=carla` (env) and point to the CARLA host/port.

Keep CARLA optional — guard the import so the base app runs without it.

## SUMO

Use Eclipse SUMO for large-scale traffic flow:

1. Install SUMO + `traci`.
2. Implement `SumoWorldAdapter` that advances a SUMO network and reads vehicle
   positions via TraCI, mapping the ego to a controlled vehicle
   (`traci.vehicle.moveToXY`).
3. Useful for realistic multi-vehicle density feeding the ADAS ego.

## ROS 2

Bridge the simulator into a ROS 2 graph:

- Publish `SimulationState` fields as topics (`/ego/odom`, `/perception/objects`,
  `/adas/takeover`, `/safety/alerts`).
- Subscribe to `/cmd_vel` or a custom control topic to accept external planners.
- A thin `rclpy` node can wrap `SimulationSession`, calling `engine.step()` on a
  timer and (de)serialising messages.

## ONNX / PyTorch perception

Replace ground-truth-plus-noise detection with a learned model:

- Implement a `PerceptionModel` that takes a rendered camera/LiDAR frame and
  returns detections in the same `DetectedObject` shape.
- Load via `onnxruntime.InferenceSession` (CPU by default; GPU optional).
- The fusion/tracking stage downstream is unchanged.

## Recorded-sensor playback

The event logger already records every frame. A `PlaybackWorldAdapter` can read
an exported run JSON and re-emit frames, enabling deterministic replay and
regression against captured data.
