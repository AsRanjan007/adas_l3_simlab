# ADAS L3+ Simulator

![ADAS L3+ Simulator](docs/assets/banner.png)

**Advanced Driving Assistance System — Level 3+ Simulation Platform**
*Simulate · Validate · Trust*

A production-quality, modular simulation platform for **demonstrating and testing
ADAS Level 3+ driving functions** — perception, sensor fusion, localization,
prediction, planning, control, driver monitoring, ODD monitoring, Level 3
takeover management, minimum-risk manoeuvres, an independent safety supervisor,
scenario-based validation, metrics and a real-time engineering HMI.

> ⚠️ **Disclaimer.** This is a **software simulation and prototyping
> environment**. It is **not** intended to control a real vehicle and makes **no
> claim of certification or compliance** with any standard. It is structured
> using concepts *inspired by* ISO 26262, ISO 21448 (SOTIF), UL 4600 and UNECE
> automated-driving principles for educational and research purposes only.

The banner above is a design reference for the built dashboard; the live app
reproduces the same layout (top status bar, left scenario/controls/fault panel,
central bird's-eye view, right telemetry stack, bottom event-log/metrics/charts).

---

## Contents

- [Features](#features)
- [Architecture](#architecture)
- [Quick start](#quick-start)
- [Docker](#docker)
- [Scenarios](#scenarios)
- [API](#api)
- [Testing](#testing)
- [Documentation](#documentation)
- [Project layout](#project-layout)
- [Known limitations](#known-limitations)
- [Roadmap](#roadmap)

---

## Features

**Automation & modes.** Manual · ADAS · L2 supervised · L3 conditional ·
takeover requested · minimum-risk manoeuvre · emergency intervention · system
unavailable · sensor-degraded — each visibly distinguished on the HMI.

**ADAS functions.** Adaptive Cruise Control (with stop-and-go), Automated Lane
Keeping (Stanley controller), Automatic Emergency Braking (staged), Evasive
Steering Assist, automatic lane change with gap acceptance & blind-spot check,
pedestrian/cyclist protection, emergency-vehicle yielding.

**Level 3 stack.** ODD manager (with explanations), driver monitoring, a full
takeover state machine with a **configurable 10-second countdown**, and a
minimum-risk-manoeuvre planner that safely stops the vehicle when the driver
does not respond.

**Perception.** Simulated radar, front camera, LiDAR, ultrasonic and GNSS/IMU
with per-sensor confidence, health, latency, noise and failure injection.
Confidence-weighted fusion feeds a **Kalman-filter multi-object tracker**; TTC
and collision risk are derived per object.

**Independent safety supervisor.** Monitors TTC, command envelopes, perception/
localization confidence, sensor health, ODD status and module heartbeats
(watchdogs); can override commands and force emergency braking or a safe stop.

**Scenarios.** 24 built-in scenarios (highway, urban, and Indian mixed-traffic)
defined in human-readable YAML with timed triggers, fault injection and
measurable pass/fail criteria.

**Analytics.** Live metrics (collisions, near-misses, min TTC, lane error, harsh
events, jerk, takeover response), an event timeline, and JSON/CSV run export.

**HMI.** Dark automotive dashboard, real-time bird's-eye view with sensor cones,
radar rings, detected-object overlays, planned path & corridor, takeover
countdown overlay and live charts.

---

## Architecture

```mermaid
flowchart LR
  subgraph World["Simulation World"]
    ROAD[Road network]
    NPC[NPC traffic / VRUs]
    EGO[Ego vehicle<br/>bicycle model]
  end
  subgraph Perception["Perception & Localization"]
    SENS[Sensor suite]
    FUSE[Fusion + Kalman tracker]
    LOC[Localization]
  end
  subgraph Decision["Decision & Control"]
    ODD[ODD manager]
    DM[Driver monitoring]
    BEH[Behaviour planner FSM]
    MOT[Motion planner]
    CTRL[ACC / Lane-keep / AEB]
    TK[Takeover state machine]
    MRM[Min-risk manoeuvre]
  end
  SAFE[[Independent Safety Supervisor]]

  NPC --> SENS --> FUSE --> BEH
  EGO --> SENS
  SENS --> LOC --> ODD
  FUSE --> ODD
  DM --> ODD --> TK
  ODD --> BEH --> MOT --> CTRL
  TK --> MRM --> CTRL
  CTRL --> SAFE --> EGO
  FUSE --> SAFE
  ODD --> SAFE
  SAFE -->|override / e-brake| CTRL

  CTRL --> API[[FastAPI + WebSocket]] --> UI[React dashboard]
```

The backend is a deterministic, tick-based engine (default 20 Hz) that runs the
full pipeline each frame and streams a single strongly-typed `SimulationState`
snapshot over a WebSocket. See [`docs/architecture.md`](docs/architecture.md)
for data-flow, state-machine, takeover-sequence, safety-flow and fusion
diagrams.

---

## Quick start

### Prerequisites
- Python 3.12+ (3.11 works)
- Node.js 20+

### Backend
```bash
cd backend
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
# API docs at http://localhost:8000/docs
```

### Frontend
```bash
cd frontend
npm install
npm run dev
# Dashboard at http://localhost:5173 (proxies /api and /ws to :8000)
```

Then open the dashboard, pick a scenario (e.g. *Normal Highway Level 3
Driving*), press **▶**, and press **Activate L3**. Try **Heavy Rain** or **Lose
Markings** to force a takeover, and **Driver Ignore** to watch the minimum-risk
stop.

### Streamlit 3D dashboard (alternative front-end)

A second UI with a **real 3D perspective visualisation** (Three.js: road
geometry, 3D vehicles, chase camera, sensor cones, full HUD) that drives the
engine **in-process** — no API server needed (works on Streamlit Cloud). It uses
a *precompute-and-replay* model with an **event timeline**, so you can schedule
**multiple events/faults to fire together** and the browser plays the whole run
smoothly in 3D (no rerun stutter). Controls live in the sidebar, so it stays
usable on mobile.

```bash
pip install -r streamlit_app/requirements.txt
streamlit run streamlit_app/app.py
# Dashboard at http://localhost:8501
```

See [`streamlit_app/README.md`](streamlit_app/README.md) for details.

---

## Docker

```bash
docker compose up --build
# React frontend:      http://localhost:8080
# Streamlit dashboard: http://localhost:8501
# Backend API/docs:    http://localhost:8000/docs
```

Neither CARLA, ROS 2, SUMO nor a GPU is required to run the platform.

---

## Scenarios

24 scenarios ship in [`scenarios/`](scenarios). The first-milestone set:

| # | Scenario | Demonstrates |
|---|----------|--------------|
| 01 | Normal Highway L3 Driving | Baseline highway pilot, ODD available |
| 02 | Lead Vehicle Slowing | ACC follow / smooth deceleration |
| 03 | Sudden Cut-In | Cut-in detection & response |
| 04 | Pedestrian Crossing | VRU yield / braking |
| 05 | Lane Markings Lost | ODD degrade → takeover (driver responds) |
| 06 | Camera Blocked | Sensor-degraded mode → takeover |
| 07 | Heavy Rain | Weather ODD exit → takeover |
| 08 | Driver Responds to Takeover | Control transfer to manual |
| 09 | Driver Ignores Takeover | Escalation → minimum-risk manoeuvre |
| 10 | Minimum-Risk Stop | Fault + unavailable driver → safe stop |

Plus Indian-road & edge cases (11–24): motorcycle filtering, wrong-way vehicle,
stationary obstacle, AEB, construction zone, dense fog, dual-sensor blockage,
toll plaza, ambulance passage, animal crossing, school zone, urban mixed
traffic, night-time glare, dense-expressway lane change.

Scenario format is documented in
[`docs/scenario-format.md`](docs/scenario-format.md).

---

## API

REST + WebSocket. Highlights:

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/health` | Liveness + engine status |
| GET | `/api/scenarios` | List scenarios |
| POST | `/api/scenarios/{id}/load` | Load a scenario |
| POST | `/api/simulation/{start,pause,resume,reset,stop,step}` | Transport |
| POST | `/api/automation/activate` | Activate L2/L3 |
| POST | `/api/takeover/acknowledge` | Driver acknowledges |
| POST | `/api/faults/inject` | Inject a sensor fault |
| POST | `/api/simulation/event` | Fire a trigger (cut-in, rain, …) |
| GET | `/api/runs/{id}/metrics` | Export run metrics (CSV) |
| WS | `/ws` | Real-time `SimulationState` stream |

Full reference: [`docs/api.md`](docs/api.md). Interactive OpenAPI at `/docs`.

---

## Testing

```bash
cd backend
python -m pytest                        # 67 unit + integration tests
python -m app.tools.run_all_scenarios   # headless scenario regression

cd ../streamlit_app
python -m pytest test_smoke.py          # Streamlit dashboard smoke test
```

Tests cover vehicle dynamics, sensor noise, the Kalman filter & tracker, TTC,
ACC, lane keeping, AEB, behaviour transitions, gap acceptance, the ODD manager,
the takeover state machine, MRM, the safety supervisor, trajectory prediction,
scenario parsing, metrics, the event logger, the REST/WebSocket API and the
Streamlit dashboard. All simulation is deterministic under a fixed seed.

---

## Documentation

- [`docs/architecture.md`](docs/architecture.md) — architecture & all diagrams
- [`docs/modules.md`](docs/modules.md) — module-by-module reference
- [`docs/api.md`](docs/api.md) — REST/WebSocket API & schemas
- [`docs/scenario-format.md`](docs/scenario-format.md) — scenario YAML format
- [`docs/safety.md`](docs/safety.md) — safety goals, hazards, degraded modes, traceability
- [`docs/integrations.md`](docs/integrations.md) — CARLA / SUMO / ROS 2 / ONNX adapters
- [`docs/troubleshooting.md`](docs/troubleshooting.md) — troubleshooting & limitations

---

## Project layout

```
adas_l3_simlab/
├── backend/          FastAPI + simulation engine (Python)
│   └── app/          api, core, simulation, vehicle, sensors, perception,
│                     fusion, localization, planning, control, safety, odd,
│                     driver_monitoring, scenarios, metrics, logging, tools
├── frontend/         React + TypeScript + Vite dashboard
├── streamlit_app/    Streamlit dashboard (drives the engine in-process)
├── scenarios/        24 YAML scenarios
├── configs/          default.yaml tuning
├── docs/             architecture, API, scenario format, safety, integrations
├── .streamlit/       Streamlit dark-theme config
├── docker-compose.yml
└── Makefile
```

---

## Known limitations

- Straight multi-lane road model (curved roads / full map matching are future
  work); the road interface is abstracted so a curved implementation can slot in.
- Perception uses ground-truth-plus-noise, not learned models (ONNX hooks are
  provided for later integration).
- CARLA / SUMO / ROS 2 are documented adapter points, not bundled.
- Simplified but fully-implemented algorithms (no stubs/placeholders).

## Roadmap

Phase 8 adapters (CARLA, SUMO, ROS 2, ONNX perception, recorded-sensor
playback), curved-road geometry, richer intersection modelling, a visual
scenario editor UI, and a replay timeline scrubber. See
[`docs/architecture.md`](docs/architecture.md) for the phased plan.
