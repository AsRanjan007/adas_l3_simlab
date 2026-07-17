# Safety-oriented design

> **This is a simulation, not a certified safety product.** Nothing here claims
> compliance with ISO 26262, ISO 21448 (SOTIF), UL 4600 or any UNECE
> regulation. The software is merely *structured using concepts inspired by*
> those frameworks for educational and research purposes.

## Assumptions

- A single ego vehicle on a straight, multi-lane road segment.
- Perception is modelled as ground-truth plus configurable noise/degradation
  (no learned models in the base build).
- The simulated driver behaves per a configurable responsiveness profile.
- Time is discrete (default 20 Hz) and deterministic under a fixed seed.

## Safety goals (illustrative)

| ID | Goal | Realised by |
|----|------|-------------|
| SG-1 | Avoid rear-end collision with a lead vehicle | ACC + AEB + safety TTC monitor |
| SG-2 | Keep the ego within its lane | Lane-keep controller + lane-departure metric |
| SG-3 | Do not operate L3 outside the ODD | ODD manager + automation arbitration |
| SG-4 | Bring the vehicle to a safe state if the driver is unavailable | Takeover FSM + MRM |
| SG-5 | Prevent unsafe actuation commands | Independent safety supervisor envelopes |
| SG-6 | Protect vulnerable road users | VRU yield behaviour + AEB (no swerve into VRU path) |

## Hazard examples & fault reactions

| Hazard | Detection | Reaction |
|--------|-----------|----------|
| Lead brakes hard | Short TTC | Staged AEB → emergency braking |
| Cut-in vehicle | TTC in adjacent/overlapping lane | Decelerate, restore gap |
| Wrong-way / stationary in-lane | Oncoming vx / near-zero speed, short TTC | Evasive Steering Assist or brake |
| Lane markings lost | Lane-marking quality < threshold | ODD degrade → takeover request |
| Sensor blocked/failed | Sensor health | Sensor-degraded mode → takeover / MRM |
| Heavy rain / fog | Weather → confidence drop | ODD exit → takeover |
| Localization lost | GNSS confidence < threshold | Warning → takeover → MRM |
| Driver unresponsive | Driver monitor availability | Escalate → minimum-risk manoeuvre |
| Module hang | Watchdog timeout | Safe stop |

## Degraded modes

- **Sensor-degraded** — a sensor is degraded/blocked but automation continues at
  reduced capability while requesting handover.
- **L2 fallback** — L3 requested but ODD only partially satisfied → supervised L2.
- **Takeover requested** — transition demand active with countdown.
- **Minimum-risk manoeuvre** — controlled deceleration toward the shoulder with
  hazard lights, ending in a safe stop.
- **Emergency intervention** — safety supervisor forces braking.

## Minimum-risk conditions

The MRM planner chooses a strategy from the situation: maintain-lane-and-stop
(already rightmost), move-to-shoulder-and-stop (from an inner lane) or
clear-intersection-then-stop. It avoids stopping in an intersection or on a
blind curve where the model supports it, keeps collision avoidance active during
the manoeuvre, and reports the selected strategy and reasoning to the HMI.

## Independence

The safety supervisor (`app/safety/supervisor.py`) does not share state with the
nominal planner/controller. It re-derives its own view (TTC, envelopes,
confidences, watchdogs) and has final authority over the actuation command. This
mirrors the principle of an independent safety channel.

## Traceability

Scenario → requirement → test → result is traceable:

- Each scenario declares `expected_behaviour` and machine-checkable
  `pass_criteria`.
- Unit/integration tests in `backend/tests/` assert the underlying behaviours
  (e.g. `test_ignored_takeover_triggers_mrm`, `test_emergency_braking_avoids_collision`).
- `python -m app.tools.run_all_scenarios` runs every scenario as a regression
  gate and reports pass/fail per scenario, wired into CI.

| Safety goal | Scenario(s) | Test(s) |
|-------------|-------------|---------|
| SG-1 | 02, 14 | `test_acc_follows_and_no_collision`, `test_emergency_braking_avoids_collision` |
| SG-3 | 05, 06, 07, 18 | `test_l3_requires_odd`, ODD unit tests |
| SG-4 | 08, 09, 10, 17 | `test_driver_ack_transfers_control`, `test_ignored_takeover_triggers_mrm` |
| SG-5 | — | `test_safety_supervisor_*`, watchdog test |
| SG-6 | 04, 20, 21 | pedestrian-yield behaviour tests |
