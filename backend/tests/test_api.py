"""Tests for the REST + WebSocket API and message schema."""

from __future__ import annotations

import json

from fastapi.testclient import TestClient

from app.main import app
from app.core.schemas import SimulationState


client = TestClient(app)


def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_list_scenarios():
    r = client.get("/api/scenarios")
    assert r.status_code == 200
    data = r.json()
    assert len(data) >= 20
    assert "id" in data[0]


def test_get_scenario():
    scenarios = client.get("/api/scenarios").json()
    sid = scenarios[0]["id"]
    r = client.get(f"/api/scenarios/{sid}")
    assert r.status_code == 200
    assert r.json()["id"] == sid


def test_get_missing_scenario_404():
    assert client.get("/api/scenarios/does_not_exist").status_code == 404


def test_simulation_lifecycle():
    assert client.post("/api/scenarios/01_highway_l3_cruise/load").status_code == 200
    assert client.post("/api/simulation/start").json()["status"] == "running"
    assert client.post("/api/simulation/pause").json()["status"] == "paused"
    assert client.post("/api/simulation/resume").json()["status"] == "running"
    assert client.post("/api/simulation/stop").json()["status"] in ("stopped", "finished")


def test_automation_and_faults():
    client.post("/api/scenarios/01_highway_l3_cruise/load")
    assert client.post("/api/automation/activate", json={"level": "l3_conditional"}).status_code == 200
    assert client.post("/api/faults/inject", json={"sensor": "camera", "mode": "blocked"}).status_code == 200
    assert client.post("/api/faults/clear").status_code == 200


def test_event_injection():
    client.post("/api/scenarios/01_highway_l3_cruise/load")
    r = client.post("/api/simulation/event", json={"event": "cut_in", "params": {"gap": 15.0}})
    assert r.status_code == 200


def test_websocket_streams_valid_state():
    client.post("/api/scenarios/01_highway_l3_cruise/load")
    with client.websocket_connect("/ws") as ws:
        message = ws.receive_text()
        data = json.loads(message)
        # The payload must validate against the SimulationState schema.
        state = SimulationState.model_validate(data)
        assert state.ego.id == "ego"
        assert "odd" in data
        assert "takeover" in data


def test_step_endpoint_advances_frame():
    client.post("/api/scenarios/01_highway_l3_cruise/load")
    r = client.post("/api/simulation/step")
    assert r.status_code == 200
    assert r.json()["frame"] >= 1
