"""Tests for TTC, ACC, lane-keeping and AEB controllers."""

from __future__ import annotations

import pytest

from app.control.controllers import ACCController, AEBController, LaneKeepController
from app.core.config import ACCParams, AEBParams, LaneKeepParams
from app.core.enums import ObjectType
from app.core.schemas import DetectedObject
from app.perception.ttc import collision_risk, longitudinal_ttc


def _lead(distance, rel_speed, ttc=None):
    return DetectedObject(
        track_id="L", type=ObjectType.CAR, x=distance, y=0.0,
        distance=distance, relative_speed=rel_speed, ttc=ttc,
    )


def test_ttc_closing():
    assert longitudinal_ttc(20.0, 10.0) == pytest.approx(2.0)


def test_ttc_none_when_not_closing():
    assert longitudinal_ttc(20.0, -5.0) is None
    assert longitudinal_ttc(20.0, 0.0) is None


def test_collision_risk_bounds():
    assert 0.0 <= collision_risk(0.5, 3.0) <= 1.0
    assert collision_risk(0.5, 3.0) > collision_risk(3.5, 30.0)


def test_acc_free_flow_accelerates_to_target():
    acc = ACCController(ACCParams())
    a = acc.compute(ego_speed=20.0, target_speed=30.0, lead=None, time_gap=1.8, dt=0.05)
    assert a > 0.0


def test_acc_brakes_for_close_lead():
    acc = ACCController(ACCParams())
    # Lead very close and closing fast -> negative accel.
    a = acc.compute(
        ego_speed=25.0, target_speed=30.0,
        lead=_lead(distance=8.0, rel_speed=8.0), time_gap=1.8, dt=0.05,
    )
    assert a < 0.0


def test_lane_keep_zero_error_zero_steer():
    lk = LaneKeepController(LaneKeepParams())
    steer = lk.compute(lateral_offset=0.0, heading_error=0.0, speed=20.0)
    assert steer == pytest.approx(0.0, abs=1e-9)


def test_lane_keep_corrects_offset():
    lk = LaneKeepController(LaneKeepParams())
    # Vehicle left of centre (positive offset) -> steer right (negative).
    steer = lk.compute(lateral_offset=1.0, heading_error=0.0, speed=20.0)
    assert steer < 0.0


def test_aeb_stages():
    aeb = AEBController(AEBParams())
    assert aeb.compute(None) == (0.0, "none")
    assert aeb.compute(3.0)[1] == "none"
    assert aeb.compute(2.4)[1] == "warn"
    assert aeb.compute(1.5)[1] == "partial"
    decel, stage = aeb.compute(1.0)
    assert stage == "full" and decel > 0
