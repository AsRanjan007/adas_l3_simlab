# ADAS L3+ Simulator — Streamlit 3D Dashboard

A second, self-contained front-end for the simulator featuring a **real 3D
perspective visualisation** (Three.js): actual road geometry, 3D vehicle meshes,
a chase camera, sensor cones, detection boxes and the full automotive HUD —
reproducing the project banner. It drives the same `SimulationEngine`
**in-process** (no API server, works on Streamlit Community Cloud).

![banner](../docs/assets/banner.png)

## Design: precompute-and-replay

Streamlit reruns the whole script on every interaction, which makes a live
per-frame loop stutter and fights user input. Instead, this app:

1. Runs the **entire scenario in Python** (deterministically), applying a
   user-defined **event timeline** — any number of events/faults, which may
   overlap or fire at the same instant, so compound situations are simulated
   *together*.
2. Streams the whole run to the browser, where **Three.js plays it back
   smoothly in 3D** with interpolation — no Streamlit reruns during playback, so
   it never stutters and the controls stay responsive.

This is what fixes the earlier issues: no rerun stutter, multiple simultaneous
events, and a proper 3D view instead of a flat 2D plot. All controls live in the
**sidebar**, so the 3D view fills the screen and the layout stays usable on
mobile (the sidebar collapses to a hamburger).

## Run

```bash
# from the repository root
pip install -r streamlit_app/requirements.txt
streamlit run streamlit_app/app.py
# open http://localhost:8501
```

Docker:

```bash
docker build -f streamlit_app/Dockerfile -t adas-streamlit .
docker run -p 8501:8501 adas-streamlit
```

## Using it

1. Pick a **scenario**, a **start automation** level (L3 / L2 / Manual), and set
   **target speed** / **ACC gap** in the sidebar.
2. Build an **event timeline**: choose an event, a **time** and an optional
   **duration** (persistent events like weather/faults auto-recover after the
   duration), press **Add event**. Stack several (e.g. *Heavy rain* + *Camera
   blocked* + *Driver ignores* all at 4 s) — they fire together.
3. Press **▶ Run simulation**. The 3D view plays the whole run.
4. Use the in-view controls: **Pause/Play**, **Restart**, **Loop**, **scrub**,
   **camera** (Chase / Top / Cockpit), **speed**, and **🔊 Sound** for event tones.
5. Review the **Event log** and **Fault log** tabs; download the fault report.

## Event visualisation & feedback (M1_RELEASE)

- **Vulnerable road users** (pedestrian / cyclist / animal) render as bright,
  tall figures with a pulsing ground ring and a light beam, so they are obvious
  even at highway speed and for the brief moment they are in view.
- **On-screen toasts** fire for every scheduled event (with its fault code), so
  even non-visual events (driver distracted, weather) are always noticeable.
- **Lane markings** fade to amber with a "LANE MARKINGS LOST" banner when their
  quality drops, and re-appear on recovery.
- **Audio cues**: distinct tones per event category, a takeover beep and an
  emergency alarm; toggle with **🔊 Sound**.
- **Fault codes** are assigned to every event and logged with time, recovery
  time and details; downloadable as a JSON fault report.
- **Loop** playback + a per-run nonce ensure re-running always restarts the
  video (no "frozen / dummy buttons" state).

## Available events

Cut-in, pedestrian crossing, ambulance, heavy rain, fog, lose lane markings,
ODD exit, driver ignores, driver distracted, camera blocked, radar failure,
LiDAR degraded, localization failure, lane change left/right — each schedulable
at any time, in any combination, with an optional auto-recovery duration.

## Files

- `app.py` — Streamlit app: sidebar controls, event timeline, run + embed.
- `replay.py` — runs a scenario with the event timeline → compact 3D frames.
- `scene3d.py` — builds the Three.js 3D scene (road, vehicles, camera, HUD,
  client-side playback). Three.js is **inlined** from `vendor/three.min.js`
  (no external CDN dependency).
- `test_smoke.py` — replay + `AppTest` smoke tests (CI gate).
- `vendor/three.min.js` — Three.js r128 (MIT), inlined into the scene.

## Notes

- This is a software simulation — not for controlling a real vehicle.
- The 3D scene needs WebGL (any modern browser / phone).
