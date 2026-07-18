# ADAS L3+ Simulator — Streamlit Dashboard

A second, self-contained front-end for the simulator that reproduces the dark
automotive UI/UX of the project banner and exposes **all** simulator
functionality. Unlike the React frontend (which talks to the FastAPI backend
over WebSocket), the Streamlit app drives the same `SimulationEngine`
**in-process** — no API server required.

![banner](../docs/assets/banner.png)

## Run

```bash
# from the repository root
pip install -r streamlit_app/requirements.txt
pip install -r backend/requirements.txt      # engine dependencies
streamlit run streamlit_app/app.py
# open http://localhost:8501
```

Docker:

```bash
docker build -f streamlit_app/Dockerfile -t adas-streamlit .
docker run -p 8501:8501 adas-streamlit
```

## Layout (mirrors the banner)

- **Top bar** — brand, scenario, automation level, ODD state, sim time and the
  start / pause / step / reset / stop transport controls.
- **Left panel** — scenario selection, L2/L3 activation, lane-change requests,
  takeover acknowledge, ACC target-speed & time-gap sliders, fault injection
  (camera / radar / LiDAR / GNSS) and one-click event triggers (cut-in,
  pedestrian, ambulance, heavy rain, fog, lost markings, ODD exit, driver
  ignore).
- **Centre** — the bird's-eye view (road, lanes, ego, other road users, sensor
  cones, detected-object boxes, planned path & corridor), a speed HUD, the sim-
  speed control, live metrics and the speed-vs-target chart.
- **Right panel** — the takeover countdown card plus vehicle, automation, ODD,
  driver-monitoring, sensor-health and safety-supervisor telemetry.
- **Bottom** — the event log / timeline.

## Functionality covered

Every simulator capability is reachable: all 24 scenarios, transport controls,
single-frame stepping, adjustable sim speed, L2/L3 activation and deactivation,
lane changes, the Level 3 takeover workflow (request → countdown → acknowledge
→ manual, or → minimum-risk manoeuvre), ACC set-points, sensor fault injection
and clearing, environmental / behavioural event triggers, live metrics, event
logging and the real-time bird's-eye visualisation.

## Notes

- Streamlit reruns the script each frame; the engine, catalogue and event feed
  live in `st.session_state` so state persists across reruns.
- Press **▶** to run; the app auto-advances the simulation and reruns. Use
  **⏭** to step a single frame while paused.
- This is a software simulation — not for controlling a real vehicle.
