"""Tests for behaviour planning, gap acceptance and the ODD manager."""

from __future__ import annotations

from app.core.config import ODDParams
from app.core.enums import (
    BehaviourState,
    Lighting,
    ObjectType,
    ODDState,
    RoadType,
    Weather,
)
from app.core.schemas import DetectedObject
from app.odd.odd_manager import ODDManager
from app.planning.behaviour import BehaviourPlanner


def _obj(track_id, lane, distance, rel_speed=0.0, ttc=None, otype=ObjectType.CAR, y=None):
    return DetectedObject(
        track_id=track_id, type=otype, x=distance, y=(0.0 if y is None else y),
        lane=lane, distance=distance, relative_speed=rel_speed, ttc=ttc,
    )


def test_keep_lane_when_clear():
    bp = BehaviourPlanner(num_lanes=3)
    d = bp.decide(current_lane=1, objects=[], takeover_active=False, mrm_active=False, emergency=False)
    assert d.state == BehaviourState.KEEP_LANE


def test_follow_vehicle_when_lead_present():
    bp = BehaviourPlanner(num_lanes=3)
    d = bp.decide(current_lane=1, objects=[_obj("L", 1, 30.0, rel_speed=2.0)],
                  takeover_active=False, mrm_active=False, emergency=False)
    assert d.state == BehaviourState.FOLLOW_VEHICLE
    assert d.lead is not None


def test_yield_to_pedestrian():
    bp = BehaviourPlanner(num_lanes=2)
    d = bp.decide(current_lane=0, objects=[_obj("P", 0, 20.0, otype=ObjectType.PEDESTRIAN)],
                  takeover_active=False, mrm_active=False, emergency=False)
    assert d.state == BehaviourState.YIELD_PEDESTRIAN


def test_lane_change_accepted_when_gap_clear():
    bp = BehaviourPlanner(num_lanes=3)
    bp.request_lane_change("left")
    d = bp.decide(current_lane=1, objects=[], takeover_active=False, mrm_active=False, emergency=False)
    assert d.state == BehaviourState.CHANGE_LANE_LEFT
    assert d.target_lane == 2


def test_lane_change_rejected_when_blocked():
    bp = BehaviourPlanner(num_lanes=3)
    bp.request_lane_change("left")
    # A vehicle occupying the target-lane gap should block the change.
    d = bp.decide(current_lane=1, objects=[_obj("B", 2, 5.0)],
                  takeover_active=False, mrm_active=False, emergency=False)
    assert d.state == BehaviourState.KEEP_LANE


def test_takeover_overrides_nominal():
    bp = BehaviourPlanner(num_lanes=2)
    d = bp.decide(current_lane=0, objects=[], takeover_active=True, mrm_active=False, emergency=False)
    assert d.state == BehaviourState.PREPARE_TAKEOVER


def test_evasive_manoeuvre_for_oncoming():
    bp = BehaviourPlanner(num_lanes=2)
    oncoming = DetectedObject(
        track_id="W", type=ObjectType.CAR, x=25.0, y=0.0, vx=-12.0,
        lane=0, distance=25.0, relative_speed=30.0, ttc=1.5,
    )
    d = bp.decide(current_lane=0, objects=[oncoming], takeover_active=False,
                  mrm_active=False, emergency=True)
    assert d.state == BehaviourState.AVOID_OBSTACLE
    assert d.target_lane == 1


def _odd(**over):
    base = dict(
        road_type=RoadType.HIGHWAY, weather=Weather.CLEAR, lighting=Lighting.DAY,
        ego_speed=25.0, traffic_density=0.3, lane_marking_quality=1.0,
        localization_confidence=1.0, sensors=[], distance_to_boundary=None,
        driver_available=True,
    )
    base.update(over)
    return ODDManager(ODDParams()).evaluate(**base)


def test_odd_available_nominal():
    assert _odd().state == ODDState.AVAILABLE


def test_odd_unavailable_on_bad_weather():
    s = _odd(weather=Weather.HEAVY_RAIN)
    assert s.state in (ODDState.DEGRADED, ODDState.UNAVAILABLE)
    assert any("weather" in r.lower() for r in s.reasons)


def test_odd_low_lane_quality_degrades():
    s = _odd(lane_marking_quality=0.1)
    assert s.state in (ODDState.DEGRADED, ODDState.UNAVAILABLE)


def test_odd_approaching_boundary():
    s = _odd(distance_to_boundary=100.0)
    assert s.state == ODDState.APPROACHING_BOUNDARY


def test_odd_provides_reasons():
    s = _odd(localization_confidence=0.1)
    assert len(s.reasons) >= 1
