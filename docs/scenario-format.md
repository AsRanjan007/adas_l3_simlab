# Scenario format

Scenarios are human-readable YAML files in `scenarios/`, validated on load by
the Pydantic models in `backend/app/scenarios/schema.py`. The same models back
the (form-based) scenario editor and `POST /api/scenarios`.

## Full example

```yaml
id: "example_cut_in"                 # unique id (also the filename stem)
name: "Sudden Cut-In"                # display name
description: "A vehicle cuts into the ego lane at a short gap."
region: generic                      # generic | india | europe | usa | mixed

road:
  type: highway                      # highway | expressway | urban | rural | village
  num_lanes: 3
  lane_width: 3.5                    # metres
  length: 3000.0                     # metres (segment length)
  speed_limit: 30.0                  # m/s
  lane_marking_quality: 1.0          # 0..1
  odd_boundary_x: null               # x (m) where the ODD ends, or null

ego:
  x: 0.0
  lane: 1                            # 0 = rightmost lane
  speed: 27.0                        # m/s
  target_speed: 30.0                 # m/s (ACC set-point)
  time_gap: 1.8                      # s (ACC headway)
  automation: l3_conditional         # manual | adas | l2_supervised | l3_conditional

participants:
  - id: left_1
    type: car                        # car|truck|bus|motorcycle|auto_rickshaw|
    lane: 2                          #   bicycle|pedestrian|animal|
    x: 30.0                          #   emergency_vehicle|static_obstacle
    speed: 22.0
    # optional: y, heading, length, width, crossing

environment:
  weather: clear                     # clear | rain | heavy_rain | fog | dust
  lighting: day                      # day | dusk | night | night_glare
  traffic_density: 0.3               # 0..1
  profile: disciplined               # disciplined | indian_mixed

triggers:                            # timed events (sim seconds)
  - time: 4.0
    action: cut_in
    params: { id: cutin_1, gap: 20.0, delta_v: 5.0 }
    description: "Adjacent vehicle cuts in"

pass_criteria:
  max_collisions: 0
  min_ttc: 0.8                       # informational floor
  max_lane_departures: 3             # optional
  require_mrm: false                 # require a completed safe stop
  require_takeover_ack: false        # require the driver to acknowledge

max_duration_s: 25.0
expected_behaviour: "Detect cut-in, decelerate, restore gap."
```

## Fields

- **road** — geometry and legal speed; `odd_boundary_x` defines a hard ODD edge.
- **ego** — start pose, ACC set-points and requested automation level.
- **participants** — vehicles, VRUs and obstacles. `crossing: true` marks a
  pedestrian/animal that walks laterally across the road. `heading: 3.1415`
  makes a wrong-way vehicle.
- **environment** — weather/lighting affect sensor confidence and ODD;
  `profile` selects the NPC behaviour model (`indian_mixed` = dense, lane-loose).
- **triggers** — timed `action`s (see [api.md](api.md#trigger--event-actions)).
- **pass_criteria** — measurable thresholds evaluated continuously and at the
  end of the run to set `scenario_result` to `pass` / `fail`.

## Authoring & saving

- Drop a new `*.yaml` into `scenarios/` and it is picked up on backend restart.
- Or `POST /api/scenarios` with a `Scenario` body — it is validated and written
  to `scenarios/{id}.yaml`.
- Run `python -m app.tools.run_all_scenarios` to regression-check every
  scenario headlessly.
