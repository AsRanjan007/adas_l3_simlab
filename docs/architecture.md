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

  subgraph ST["Streamlit dashboard (Python)"]
    SUI[Top bar / panels / controls]
    SREN[Matplotlib bird's-eye + charts]
    SSVC[Engine service<br/>st.session_state]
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
  %% engine in-process (no HTTP/WebSocket hop).
  SSVC -->|in-process| ENG
  SUI --> SSVC --> SREN
```

### Front-ends

The platform ships **two interchangeable front-ends over one engine**:

| Front-end | Stack | How it talks to the engine | Best for |
|-----------|-------|----------------------------|----------|
| **React dashboard** | React + TypeScript + Vite + Three-ready Canvas | REST + WebSocket to the FastAPI backend | Production-style, multi-client, real-time streaming |
| **Streamlit dashboard** | Streamlit + Matplotlib | Drives `SimulationEngine` **in-process** (no server) | Quick demos, notebooks, single-user prototyping |

Both reproduce the same dark automotive UI/UX (top status bar, left scenario/
controls/fault panel, centre bird's-eye view, right telemetry stack, bottom
event log / metrics) and expose the full control surface (scenarios, transport,
automation, lane change, takeover, ACC set-points, fault injection, event
triggers). Because the Streamlit app imports the engine directly, it needs no
API server — it is the thinnest possible path from Python to the full simulator.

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
