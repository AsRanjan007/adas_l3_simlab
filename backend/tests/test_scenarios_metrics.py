"""Tests for scenario parsing, metrics, event logging and engine integration."""

from __future__ import annotations

from app.core.enums import ScenarioResult
from app.metrics.metrics import MetricsCollector
from app.scenarios.schema import Scenario
from app.simulation.road import Road
from app.core.enums import ObjectType
from app.core.schemas import VehicleState

from .conftest import run_scenario


def test_all_scenarios_parse(catalogue):
    assert len(catalogue.scenarios) >= 20
    for scenario in catalogue.scenarios.values():
        assert isinstance(scenario, Scenario)
        assert scenario.id
        assert scenario.max_duration_s > 0


def test_scenario_roundtrip_validation():
    data = {
        "id": "unit_test",
        "name": "Unit Test",
        "road": {"num_lanes": 2},
        "ego": {"lane": 0, "speed": 10.0},
        "participants": [{"id": "a", "type": "car", "lane": 0, "x": 40.0, "speed": 8.0}],
    }
    s = Scenario.model_validate(data)
    assert s.road.num_lanes == 2
    assert s.participants[0].type == ObjectType.CAR


def test_metrics_collision_bounding_box():
    road = Road(num_lanes=2)
    mc = MetricsCollector(road)
    ego = VehicleState(id="ego", type=ObjectType.CAR, x=0, y=0, heading=0, velocity=10, is_ego=True)
    # NPC directly ahead and overlapping -> collision.
    npc = VehicleState(id="n", type=ObjectType.CAR, x=2.0, y=0.0, heading=0, velocity=0)
    m = mc.update(1.0, 0.05, ego, [npc], [], 0.0, None, 2.0, None, False)
    assert m.collisions == 1


def test_metrics_no_collision_adjacent_lane():
    road = Road(num_lanes=2)
    mc = MetricsCollector(road)
    ego = VehicleState(id="ego", type=ObjectType.CAR, x=0, y=0, heading=0, velocity=10, is_ego=True)
    # NPC alongside in the adjacent lane (lateral 3.5 m) -> NOT a collision.
    npc = VehicleState(id="n", type=ObjectType.CAR, x=1.0, y=3.5, heading=0, velocity=10)
    m = mc.update(1.0, 0.05, ego, [npc], [], 0.0, None, 2.0, None, False)
    assert m.collisions == 0


def test_metrics_harsh_braking_counts():
    road = Road(num_lanes=1)
    mc = MetricsCollector(road)
    ego = VehicleState(id="ego", type=ObjectType.CAR, x=0, y=0, heading=0, velocity=10,
                       acceleration=-6.0, is_ego=True)
    m = mc.update(1.0, 0.05, ego, [], [], 0.0, None, 2.0, None, False)
    assert m.harsh_braking_events == 1


def test_event_logger_records_events(config, catalogue):
    _, eng = run_scenario(config, catalogue, "09_driver_ignores_takeover")
    assert eng.logger.run is not None
    categories = {e.category for e in eng.logger.run.events}
    assert "takeover" in categories
    assert "mrm" in categories


def test_json_and_csv_export(config, catalogue):
    _, eng = run_scenario(config, catalogue, "02_lead_vehicle_slowing")
    export = eng.logger.export_json()
    assert '"summary"' in export
    csv = eng.logger.export_metrics_csv()
    assert "sim_time" in csv.splitlines()[0]


# --- Integration: acceptance-criteria behaviours -------------------------

def test_acc_follows_and_no_collision(config, catalogue):
    last, _ = run_scenario(config, catalogue, "02_lead_vehicle_slowing")
    assert last.metrics.collisions == 0
    assert last.scenario_result == ScenarioResult.PASS


def test_emergency_braking_avoids_collision(config, catalogue):
    last, _ = run_scenario(config, catalogue, "14_emergency_braking")
    assert last.metrics.collisions == 0


def test_driver_ack_transfers_control(config, catalogue):
    last, eng = run_scenario(config, catalogue, "08_driver_responds_takeover")
    assert last.metrics.takeover_response_time is not None
    assert last.scenario_result == ScenarioResult.PASS


def test_ignored_takeover_triggers_mrm(config, catalogue):
    last, _ = run_scenario(config, catalogue, "09_driver_ignores_takeover")
    assert last.metrics.mrm_completed
    assert last.scenario_result == ScenarioResult.PASS


def test_l3_requires_odd(config, catalogue):
    """Injecting an ODD-breaking fault should raise a takeover request."""

    last, _ = run_scenario(config, catalogue, "05_lane_markings_lost")
    assert last.metrics.takeover_response_time is not None
