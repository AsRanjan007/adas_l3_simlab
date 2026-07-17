"""Tests for the constant-velocity trajectory predictor."""

from __future__ import annotations

from app.core.enums import ObjectType
from app.core.schemas import DetectedObject
from app.prediction.predictor import TrajectoryPredictor


def _obj(x, y, vx, vy):
    return DetectedObject(track_id="T", type=ObjectType.CAR, x=x, y=y, vx=vx, vy=vy, distance=x)


def test_straight_prediction_no_conflict():
    p = TrajectoryPredictor(horizon_s=3.0, step_s=0.5)
    # Object one lane over travelling parallel -> never enters ego lane.
    pred = p.predict(_obj(20.0, 3.5, vx=25.0, vy=0.0), ego_lane_center_y=0.0, lane_width=3.5)
    assert not pred.conflicts_ego_lane
    assert pred.time_to_ego_lane is None
    assert len(pred.path) == 7


def test_cut_in_predicted():
    p = TrajectoryPredictor(horizon_s=3.0, step_s=0.5)
    # Object in the adjacent lane moving laterally toward the ego lane.
    pred = p.predict(_obj(20.0, 3.5, vx=25.0, vy=-2.0), ego_lane_center_y=0.0, lane_width=3.5)
    assert pred.conflicts_ego_lane
    assert pred.time_to_ego_lane is not None
    assert pred.time_to_ego_lane > 0.0


def test_predict_all_returns_one_per_object():
    p = TrajectoryPredictor()
    objs = [_obj(10, 0, 20, 0), _obj(30, 3.5, 22, 0)]
    preds = p.predict_all(objs, ego_lane_center_y=0.0, lane_width=3.5)
    assert len(preds) == 2
