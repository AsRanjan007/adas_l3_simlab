"""Trajectory prediction.

A lightweight constant-velocity motion predictor: given a detected object it
projects a short future trajectory and flags whether that trajectory conflicts
with the ego's lane over the horizon. This supports cut-in / crossing
anticipation without a learned motion model (which can be slotted in later).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..core.schemas import DetectedObject, Vector2


@dataclass
class Prediction:
    """Predicted future path for one object plus a lane-conflict flag."""

    track_id: str
    path: list[Vector2] = field(default_factory=list)
    conflicts_ego_lane: bool = False
    time_to_ego_lane: float | None = None  # s until it enters the ego lane


class TrajectoryPredictor:
    """Constant-velocity predictor with ego-lane conflict detection."""

    def __init__(self, horizon_s: float = 3.0, step_s: float = 0.5) -> None:
        self.horizon_s = horizon_s
        self.step_s = step_s

    def predict(
        self, obj: DetectedObject, ego_lane_center_y: float, lane_width: float
    ) -> Prediction:
        """Project ``obj`` forward and test for ego-lane incursion."""

        path: list[Vector2] = []
        conflict = False
        t_conflict: float | None = None
        half = lane_width * 0.5

        t = 0.0
        while t <= self.horizon_s + 1e-9:
            px = obj.x + obj.vx * t
            py = obj.y + obj.vy * t
            path.append(Vector2(x=round(px, 2), y=round(py, 2)))
            if abs(py - ego_lane_center_y) <= half and not conflict:
                conflict = True
                t_conflict = round(t, 2)
            t += self.step_s

        return Prediction(
            track_id=obj.track_id,
            path=path,
            conflicts_ego_lane=conflict,
            time_to_ego_lane=t_conflict,
        )

    def predict_all(
        self, objects: list[DetectedObject], ego_lane_center_y: float, lane_width: float
    ) -> list[Prediction]:
        return [self.predict(o, ego_lane_center_y, lane_width) for o in objects]
