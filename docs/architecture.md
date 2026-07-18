# Architecture

This document describes the system architecture of the ADAS L3+ Simulator and
contains the required diagrams: system architecture, data flow, the Level 3
state machine, the takeover sequence, the safety-supervisor flow, the
sensor-fusion pipeline and the scenario-execution flow.

## Design principles

- **Clean, modular layers.** Simulation world, perception, decision, control,
  safety and HMI are separate; every module exposes a small, typed interface.
- **Single source of truth.** Each tick the engine produces one
  `SimulationState` (Pydantic) that is streamed verbatim to the frontend.
- **Deterministic.** A fixed seed makes every run reproducible (required for
  regression testing).
- **Safety independent of nominal planning.** The safety supervisor is a
  separate module that arbitrates the final command and can override it.
- **Configuration over constants.** All tuning lives in `core/config.py` /
  `configs/default.yaml`, overridable via YAML and environment variables.

## System architecture

```mermaid
flowchart TB
  subgraph FE["Frontend (React + TypeScript + Vite)"]
    TB[Top bar]
    BEV[Bird's-eye canvas view]
    LP[Left panel: scenario / controls / faults]
    RP[Right panel: telemetry]
    BP[Bottom panel: log / metrics / charts]
    STORE[(Zustand store)]
    WSC[WebSocket client]
  end

  subgraph ST["Streamlit 3D dashboard (Python + Three.js)"]
    SUI[Sidebar controls + event timeline]
    SREP[Replay: run scenario -> frames]
    S3D[Three.js 3D scene<br/>client-side playback + HUD]
  end

  subgraph BE["Backend (FastAPI + asyncio)"]
    API[REST routes]
    WS[WebSocket /ws]
    SESS[Simulation session + loop]
    ENG[[Simulation engine]]
    CAT[Scenario catalogue]
    LOG[Event logger / runs]
  end

  WSC <-->|SimulationState JSON| WS
  LP -->|commands| API
  API --> SESS
  WS --> SESS
  SESS --> ENG
  CAT --> ENG
  ENG --> LOG
  ENG --> SESS --> WS
  STORE --> TB & BEV & RP & BP
  WSC --> STORE

  %% The Streamlit dashboard is an alternative front-end that drives the SAME
  %% engine in-process (no HTTP/WebSocket hop), then replays the run in 3D.
  SREP -->|in-process| ENG
  SUI --> SREP --> S3D
```

### Front-ends

The platform ships **two interchangeable front-ends over one engine**:

| Front-end | Stack | How it talks to the engine | Rendering | Best for |
|-----------|-------|----------------------------|-----------|----------|
| **React dashboard** | React + TypeScript + Vite | REST + WebSocket to the FastAPI backend, live at 20 Hz | 2D bird's-eye canvas | Production-style, multi-client, real-time streaming |
| **Streamlit 3D dashboard** | Streamlit + Three.js | Drives `SimulationEngine` **in-process** (no server) | **3D perspective** (real road + 3D vehicles) | Demos, mobile, Streamlit Cloud, compound-event studies |

The **Streamlit dashboard** uses a *precompute-and-replay* model: Python runs
the whole scenario deterministically (with a user-defined **event timeline** —
any number of events/faults that may overlap), serialises one compact frame per
tick, and hands the run to an embedded **Three.js** scene that plays it back
smoothly in 3D (client-side interpolation, no Streamlit reruns during playback)
with the full automotive HUD. This avoids Streamlit's per-interaction rerun
stutter, supports simulating many events *together*, and needs no API server
(works on Streamlit Community Cloud). Controls live in the sidebar so the 3D
view fills the screen and stays usable on mobile.

```mermaid
flowchart LR
  CFG[Sidebar: scenario, automation,<br/>ACC set-points, event timeline]
  RUN[run_replay: engine steps to end<br/>firing timeline events] --> FR[Compact frame list]
  CFG --> RUN
  FR --> SC[Three.js scene]
  SC --> PLAY[Client-side playback:<br/>interpolate, camera, HUD]
  PLAY --> USER((Chase / Top / Cockpit,<br/>pause / scrub / speed))
```

## Data flow (per simulation tick)

```mermaid
flowchart LR
  NPC[Advance NPC traffic] --> SENSE[Sensor suite]
  SENSE --> FUSE[Fusion + Kalman tracking]
  SENSE --> LOC[Localization]
  FUSE --> OBJ[Detected objects + TTC]
  LOC --> ODD[ODD evaluation]
  OBJ --> ODD
  DM[Driver monitoring] --> ODD
  ODD --> AUTO[Automation arbitration]
  AUTO --> TK[Takeover management]
  OBJ --> BEH[Behaviour planner]
  TK --> BEH
  BEH --> MOT[Motion planner]
  MOT --> CTRL[ACC / Lane-keep / AEB / MRM]
  CTRL --> SUP[[Safety supervisor]]
  OBJ --> SUP
  ODD --> SUP
  SUP --> DYN[Ego dynamics integration]
  DYN --> MET[Metrics + scenario eval]
  MET --> STATE[(SimulationState)]
  STATE --> WSOUT[WebSocket broadcast]
```

## Level 3 automation state machine

```mermaid
stateDiagram-v2
  [*] --> Manual
  Manual --> L2: activate L2
  Manual --> L3: activate L3 (ODD available)
  L2 --> L3: ODD available
  L3 --> L2: ODD degraded
  L3 --> TakeoverRequested: ODD lost / fault
  TakeoverRequested --> Countdown: warnings active
  Countdown --> DriverAcknowledged: driver responds
  Countdown --> DriverNotResponding: timeout
  DriverAcknowledged --> Manual: control transferred
  DriverNotResponding --> MRM: escalate
  MRM --> VehicleStopped: safe stop
  VehicleStopped --> [*]
```

## Takeover sequence

```mermaid
sequenceDiagram
  participant ODD as ODD Manager
  participant TK as Takeover FSM
  participant DM as Driver Monitor
  participant HMI as HMI
  participant MRM as MRM Planner
  participant EGO as Ego Control

  ODD->>TK: ODD unavailable (reason)
  TK->>HMI: takeover requested (visual+audio)
  TK->>DM: on_takeover_requested()
  loop countdown (configurable, default 10 s)
    TK->>HMI: remaining time, escalate haptic < 4 s
    DM-->>TK: acknowledged?
  end
  alt driver acknowledges
    DM->>TK: acknowledge()
    TK->>EGO: transfer to manual
  else driver does not respond
    TK->>MRM: activate minimum-risk manoeuvre
    MRM->>EGO: decelerate + move to shoulder + hazards
    MRM->>TK: vehicle stopped
  end
```

## Safety-supervisor flow

```mermaid
flowchart TB
  CMD[Nominal control command] --> ENV{Within envelope?}
  ENV -- no --> CLAMP[Clamp accel/steer] --> TTCH
  ENV -- yes --> TTCH{TTC < min?}
  TTCH -- yes --> EB[Force emergency brake]
  TTCH -- no --> CONF{Perception / localization<br/>confidence OK?}
  CONF -- no --> WARN[Raise warning<br/>prepare handover]
  CONF -- yes --> WD{Watchdogs OK?}
  WARN --> WD
  EB --> WD
  WD -- expired --> STOP[Safe stop]
  WD -- ok --> OUT[Arbitrated safe command]
  STOP --> OUT
```

## Sensor-fusion pipeline

```mermaid
flowchart LR
  R[Radar] --> G
  C[Front camera] --> G
  L[LiDAR] --> G
  U[Ultrasonic] --> G
  G[Group by source] --> WF[Confidence-weighted fusion]
  WF --> KF[Kalman multi-object tracker<br/>state x,y,vx,vy]
  KF --> ENR[Enrich: lane, distance,<br/>relative speed, TTC, risk]
  ENR --> OUT[Detected object list]
```

## Scenario-execution flow

```mermaid
flowchart TB
  LOAD[Load scenario YAML] --> VAL[Validate with Pydantic]
  VAL --> INIT[Init road, ego, participants, environment]
  INIT --> RUN{Running?}
  RUN -- tick --> TRIG[Fire due triggers]
  TRIG --> STEP[Engine step]
  STEP --> EVAL[Evaluate pass/fail criteria]
  EVAL -- ongoing --> RUN
  EVAL -- collision / limit --> FAIL[Result = FAIL]
  EVAL -- duration reached --> CHECK{Criteria met?}
  CHECK -- yes --> PASS[Result = PASS]
  CHECK -- no --> FAIL
  PASS --> ARCH[Archive run + metrics]
  FAIL --> ARCH
```

## Delivery phases

The platform was built in the phased order requested by the specification:

1. **Foundation** — architecture, config, schemas, health endpoint.
2. **2D simulation** — road, ego bicycle model, NPCs, loop, WebSocket.
3. **Core ADAS** — ACC, lane keeping, TTC, AEB, behaviour FSM, safety.
4. **Level 3** — ODD manager, driver monitoring, takeover FSM, MRM, HMI alerts.
5. **Sensors & fusion** — camera/radar/LiDAR/ultrasonic/GNSS-IMU, noise,
   Kalman fusion, tracking, sensor health.
6. **Scenario system** — YAML format, loader, trigger engine, Indian-road
   scenarios, fault injection, pass/fail criteria.
7. **Analytics & replay** — logging, metrics, JSON/CSV export, timeline.
8. **Advanced integration (roadmap)** — CARLA/SUMO/ROS 2/ONNX adapters.
