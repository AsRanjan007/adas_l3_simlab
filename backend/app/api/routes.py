"""REST + WebSocket API routes.

Implements the endpoints from section 22 on top of a :class:`SimulationSession`.
Request bodies are validated with Pydantic models so the API is strongly typed
and self-documenting via FastAPI's OpenAPI schema.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel

from ..scenarios.schema import Scenario
from .session import SimulationSession


class AutomationBody(BaseModel):
    level: str = "l3_conditional"


class FaultBody(BaseModel):
    sensor: str
    mode: str = "blocked"


class EventBody(BaseModel):
    event: str
    params: dict = {}


class SpeedBody(BaseModel):
    value: float


class LaneChangeBody(BaseModel):
    direction: str = "left"


def build_router(session: SimulationSession) -> APIRouter:
    """Construct the API router bound to a session instance."""

    router = APIRouter()

    @router.get("/health")
    async def health() -> dict:
        return {
            "status": "ok",
            "engine": session.engine.status.value,
            "scenario": session.engine.scenario.id if session.engine.scenario else None,
            "clients": len(session.clients),
        }

    # ----------------------------------------------------------- scenarios
    @router.get("/api/scenarios")
    async def list_scenarios() -> list[dict]:
        return session.catalogue.list()

    @router.get("/api/scenarios/{scenario_id}")
    async def get_scenario(scenario_id: str) -> dict:
        scenario = session.catalogue.get(scenario_id)
        if scenario is None:
            raise HTTPException(status_code=404, detail="Scenario not found")
        return scenario.model_dump(mode="json")

    @router.post("/api/scenarios")
    async def create_scenario(scenario: Scenario) -> dict:
        path = session.catalogue.save(scenario)
        return {"saved": scenario.id, "path": path}

    @router.post("/api/scenarios/{scenario_id}/load")
    async def load_scenario(scenario_id: str) -> dict:
        ok = await session.load_scenario(scenario_id)
        if not ok:
            raise HTTPException(status_code=404, detail="Scenario not found")
        return {"loaded": scenario_id}

    # ---------------------------------------------------------- simulation
    @router.post("/api/simulation/start")
    async def start() -> dict:
        await session.command("start")
        return {"status": session.engine.status.value}

    @router.post("/api/simulation/pause")
    async def pause() -> dict:
        await session.command("pause")
        return {"status": session.engine.status.value}

    @router.post("/api/simulation/resume")
    async def resume() -> dict:
        await session.command("resume")
        return {"status": session.engine.status.value}

    @router.post("/api/simulation/reset")
    async def reset() -> dict:
        await session.command("reset")
        return {"status": session.engine.status.value}

    @router.post("/api/simulation/stop")
    async def stop() -> dict:
        await session.command("stop")
        return {"status": session.engine.status.value}

    @router.post("/api/simulation/step")
    async def step() -> dict:
        await session.command("step")
        return {"status": session.engine.status.value, "frame": session.engine.frame}

    @router.post("/api/simulation/speed")
    async def speed(body: SpeedBody) -> dict:
        await session.command("speed", value=body.value)
        return {"speed_factor": session.speed_factor}

    @router.post("/api/simulation/event")
    async def event(body: EventBody) -> dict:
        await session.command("event", event=body.event, params=body.params)
        return {"triggered": body.event}

    # ---------------------------------------------------------- automation
    @router.post("/api/automation/activate")
    async def activate(body: AutomationBody) -> dict:
        await session.command("automation", level=body.level)
        return {"automation": body.level}

    @router.post("/api/automation/deactivate")
    async def deactivate() -> dict:
        await session.command("automation", level="manual")
        return {"automation": "manual"}

    @router.post("/api/automation/lane_change")
    async def lane_change(body: LaneChangeBody) -> dict:
        await session.command("lane_change", direction=body.direction)
        return {"lane_change": body.direction}

    @router.post("/api/takeover/acknowledge")
    async def acknowledge() -> dict:
        await session.command("acknowledge")
        return {"acknowledged": True}

    @router.post("/api/faults/inject")
    async def inject_fault(body: FaultBody) -> dict:
        await session.command("fault", sensor=body.sensor, mode=body.mode)
        return {"injected": body.sensor, "mode": body.mode}

    @router.post("/api/faults/clear")
    async def clear_faults() -> dict:
        await session.command("clear_faults")
        return {"cleared": True}

    @router.post("/api/acc/target_speed")
    async def target_speed(body: SpeedBody) -> dict:
        await session.command("target_speed", value=body.value)
        return {"target_speed": body.value}

    @router.post("/api/acc/time_gap")
    async def time_gap(body: SpeedBody) -> dict:
        await session.command("time_gap", value=body.value)
        return {"time_gap": body.value}

    # ---------------------------------------------------------------- runs
    @router.get("/api/runs")
    async def list_runs() -> list[dict]:
        return session.run_summaries()

    @router.get("/api/runs/{run_id}")
    async def get_run(run_id: str) -> dict:
        run = session.get_run(run_id)
        if run is None:
            raise HTTPException(status_code=404, detail="Run not found")
        return {
            "summary": run.summary(),
            "events": [e.model_dump(mode="json") for e in run.events],
        }

    @router.get("/api/runs/{run_id}/metrics", response_class=PlainTextResponse)
    async def run_metrics(run_id: str) -> str:
        run = session.get_run(run_id)
        if run is None:
            raise HTTPException(status_code=404, detail="Run not found")
        # Reuse the logger's CSV exporter against the archived run.
        session.logger.run = run
        return session.logger.export_metrics_csv()

    @router.get("/api/runs/{run_id}/export", response_class=PlainTextResponse)
    async def run_export(run_id: str) -> str:
        run = session.get_run(run_id)
        if run is None:
            raise HTTPException(status_code=404, detail="Run not found")
        session.logger.run = run
        return session.logger.export_json()

    # ----------------------------------------------------------- websocket
    @router.websocket("/ws")
    async def websocket_endpoint(ws: WebSocket) -> None:
        await session.connect(ws)
        try:
            while True:
                # Accept optional inbound commands over the socket too.
                message = await ws.receive_text()
                await _handle_ws_message(session, message)
        except WebSocketDisconnect:
            session.disconnect(ws)
        except Exception:  # noqa: BLE001
            session.disconnect(ws)

    return router


async def _handle_ws_message(session: SimulationSession, message: str) -> None:
    """Parse and dispatch a command received over the WebSocket."""

    import json

    try:
        data = json.loads(message)
    except json.JSONDecodeError:
        return
    action = data.get("action")
    if not action:
        return
    await session.command(action, **{k: v for k, v in data.items() if k != "action"})
