# Troubleshooting & limitations

## Troubleshooting

**Frontend shows "OFFLINE".**
The backend is not reachable. Start it (`uvicorn app.main:app --port 8000`) and
confirm `http://localhost:8000/health` returns `{"status":"ok"}`. In dev the
Vite proxy forwards `/api` and `/ws` to port 8000 (see `vite.config.ts`).

**No vehicles move.**
The simulation starts in `idle`. Press **▶** (start) in the top bar, or
`POST /api/simulation/start`. Nothing advances while `paused`/`idle` except a
single-frame **step**.

**Automation stays "MANUAL" after activating L3.**
L3 only engages when the ODD is available. Check the ODD panel's reason line —
adverse weather, low lane-marking quality, a blocked sensor or low localization
confidence will hold it in L2/handover. Use **Clear All Faults** and a clear-
weather scenario.

**Takeover never fires when I expect it.**
A takeover is raised when L3 is requested *and* the ODD becomes
degraded/unavailable/exited. `approaching_boundary` alone does not trigger it.
Use **Lose Markings**, **Heavy Rain**, **ODD Exit**, or a scenario with an
`odd_boundary_x`.

**WebSocket disconnects / reconnects.**
The client auto-reconnects every second. Persistent drops usually mean the
backend restarted (e.g. `--reload` picking up a code change).

**Docker frontend can't reach the backend.**
The nginx config proxies to the `backend` service name on the compose network.
Ensure both services are up (`docker compose ps`).

**`pytest` import errors.**
Run from `backend/` so `app` is importable (`cd backend && python -m pytest`).

**Ports already in use.**
Change `--port` for uvicorn / the `server.port` in `vite.config.ts`, or the
published ports in `docker-compose.yml`.

## Known limitations

- **Road model** is a straight multi-lane segment. Curves, junctions and full
  map matching are future work; the `Road` interface is abstracted to allow a
  drop-in replacement.
- **Perception** is ground-truth-plus-noise, not a learned detector. ONNX hooks
  are documented in `integrations.md`.
- **Intersections** are simplified (no full cross-traffic topology); the MRM
  logic includes intersection-aware branches for when that arrives.
- **CARLA / SUMO / ROS 2** are documented adapter points, not bundled.
- **Single ego** vehicle; no V2X, no multi-agent RL.
- Algorithms are intentionally simplified but fully implemented — there are no
  `TODO`/placeholder stubs in the runtime path.

## Getting help

- Backend interactive API docs: `http://localhost:8000/docs`.
- Run the regression gate: `python -m app.tools.run_all_scenarios`.
- Inspect a run: `GET /api/runs`, then `/api/runs/{id}/export`.
