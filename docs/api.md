# API reference

The backend exposes a REST API for control and a WebSocket for the real-time
state stream. Interactive OpenAPI docs are served at `/docs`.

## REST endpoints

### Health & scenarios
| Method | Path | Body | Description |
|--------|------|------|-------------|
| GET | `/health` | — | Liveness + engine status + connected clients |
| GET | `/api/scenarios` | — | List scenario summaries |
| GET | `/api/scenarios/{id}` | — | Full scenario definition |
| POST | `/api/scenarios` | `Scenario` | Create/save a scenario (editor) |
| POST | `/api/scenarios/{id}/load` | — | Load a scenario into the engine |

### Simulation transport
| Method | Path | Body | Description |
|--------|------|------|-------------|
| POST | `/api/simulation/start` | — | Start / begin a run |
| POST | `/api/simulation/pause` | — | Pause |
| POST | `/api/simulation/resume` | — | Resume |
| POST | `/api/simulation/reset` | — | Reset to scenario start |
| POST | `/api/simulation/stop` | — | Stop and archive the run |
| POST | `/api/simulation/step` | — | Advance a single frame |
| POST | `/api/simulation/speed` | `{value}` | Set real-time speed factor |
| POST | `/api/simulation/event` | `{event, params}` | Fire a trigger action |

### Automation, takeover & faults
| Method | Path | Body | Description |
|--------|------|------|-------------|
| POST | `/api/automation/activate` | `{level}` | Activate `l2_supervised` / `l3_conditional` |
| POST | `/api/automation/deactivate` | — | Back to manual |
| POST | `/api/automation/lane_change` | `{direction}` | Request a lane change |
| POST | `/api/takeover/acknowledge` | — | Driver acknowledges takeover |
| POST | `/api/faults/inject` | `{sensor, mode}` | Inject a sensor fault |
| POST | `/api/faults/clear` | — | Clear all faults |
| POST | `/api/acc/target_speed` | `{value}` | Set ACC target speed (m/s) |
| POST | `/api/acc/time_gap` | `{value}` | Set ACC time gap (s) |

### Runs
| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/runs` | List archived run summaries |
| GET | `/api/runs/{id}` | Run summary + events |
| GET | `/api/runs/{id}/metrics` | Metrics timeline as CSV |
| GET | `/api/runs/{id}/export` | Full run as JSON |

## Trigger / event actions

`POST /api/simulation/event` (and scenario triggers) accept these `action`s:

| Action | Params | Effect |
|--------|--------|--------|
| `inject_fault` | `sensor`, `mode` | Degrade/block/fail a sensor |
| `set_weather` | `weather` | Change weather (rain/heavy_rain/fog/dust) |
| `lose_lane_markings` | — | Drop lane-marking quality |
| `odd_exit` | — | Force the ODD unavailable |
| `driver_ignore` | — | Driver stops responding |
| `driver_ack` | — | Driver acknowledges takeover |
| `driver_distracted` | `level`, `phone` | Distract the driver |
| `request_lane_change` | `direction` | Queue a lane change |
| `cut_in` | `gap`, `delta_v`, `type` | Spawn a cutting-in vehicle |
| `pedestrian_cross` | `distance`, `speed` | Spawn a crossing pedestrian/animal |
| `emergency_vehicle` | `behind`, `delta_v` | Spawn an approaching ambulance |
| `localization_failure` | — | Fail GNSS (system fault) |
| `set_target_speed` | `value` | Change ACC target speed |

## WebSocket `/ws`

On connect the server sends the current `SimulationState` immediately, then a
new frame every tick while running. Clients may also send command messages as
JSON `{"action": "...", ...}` (same actions as the session command dispatch).

### `SimulationState` (streamed payload)

```jsonc
{
  "frame": 123, "sim_time": 6.15, "status": "running",
  "scenario_id": "01_highway_l3_cruise", "scenario_name": "…",
  "ego": { "id": "ego", "x": …, "y": …, "heading": …, "velocity": …,
           "acceleration": …, "steering_angle": …, "lane": 1, … },
  "npcs": [ { "id": "lead_1", … } ],
  "objects": [ { "track_id": "T001", "type": "car", "distance": …,
                 "relative_speed": …, "ttc": 2.4, "collision_risk": 0.3,
                 "detected_by": ["radar","camera_front"], … } ],
  "sensors": [ { "sensor_type": "radar", "health": "ok",
                 "confidence": 0.98, "latency_ms": 20, "detections": 2 } ],
  "automation_level": "l3_conditional", "driving_mode": "l3_conditional",
  "odd": { "state": "available", "reasons": [...], "localization_confidence": … },
  "driver": { "state": "attentive", "availability": 1.0, … },
  "takeover": { "active": false, "state": "automation_active",
                "remaining_s": 0.0, "severity": "info", … },
  "planner": { "behaviour": "keep_lane", "target_speed": …,
               "reference_path": [...], "corridor_left": [...], … },
  "control": { "throttle": …, "brake": …, "steering": …,
               "emergency_brake": false, "overridden_by_safety": false },
  "mrm": { "active": false, "strategy": null, "completed": false },
  "lane": { "current_lane": 1, "num_lanes": 3, "lateral_offset": … },
  "alerts": [ { "level": "warning", "message": "…", "source": "…" } ],
  "metrics": { "collisions": 0, "min_ttc": 2.1, "harsh_braking_events": 0, … },
  "scenario_result": "running", "messages": [ "…" ]
}
```

All fields are defined in `backend/app/core/schemas.py` and mirrored in
`frontend/src/types/index.ts`.
