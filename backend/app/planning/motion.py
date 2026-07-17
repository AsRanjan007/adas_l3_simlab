"""Motion planner.

Given the behaviour decision, generates a reference path (lane centre-line),
a drivable corridor, a set of candidate speed profiles and selects the one
minimising a weighted cost (collision risk, comfort/jerk, progress, lane
alignment). Produces the target speed/acceleration handed to the controllers.
This is a deliberately simplified but fully implemented trajectory selection
(section 13).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from ..core.enums import BehaviourState
from ..core.schemas import DetectedObject, PlannerState, Vector2
from ..simulation.road import Road
from .behaviour import BehaviourDecision


@dataclass
class _Candidate:
    """A candidate speed profile and its evaluated cost breakdown."""

    target_speed: float
    collision_cost: float
    comfort_cost: float
    progress_cost: float
    total: float


class MotionPlanner:
    """Generates reference paths and selects a target speed by cost."""

    def __init__(self, road: Road) -> None:
        self.road = road

    def reset(self, road: Road) -> None:
        self.road = road

    def _reference_path(
        self, ego_x: float, target_lane: int, length: float = 60.0, step: float = 6.0
    ) -> list[Vector2]:
        """Lane centre-line ahead of the ego for the target lane."""

        y = self.road.lane_center_y(target_lane)
        pts = []
        n = int(length / step)
        for i in range(n + 1):
            pts.append(Vector2(x=ego_x + i * step, y=y))
        return pts

    def _corridor(
        self, ego_x: float, target_lane: int, length: float = 60.0, step: float = 6.0
    ) -> tuple[list[Vector2], list[Vector2]]:
        """Left/right drivable corridor bounds around the reference path."""

        yc = self.road.lane_center_y(target_lane)
        half = self.road.lane_width * 0.5
        left, right = [], []
        n = int(length / step)
        for i in range(n + 1):
            x = ego_x + i * step
            left.append(Vector2(x=x, y=yc + half))
            right.append(Vector2(x=x, y=yc - half))
        return left, right

    def _evaluate(
        self,
        candidate_speed: float,
        ego_speed: float,
        lead: DetectedObject | None,
        speed_limit: float,
    ) -> _Candidate:
        """Cost of a candidate target speed (lower is better)."""

        # Collision cost: short TTC to a lead makes higher speeds expensive.
        collision = 0.0
        if lead is not None and lead.ttc is not None:
            ttc_penalty = max(0.0, 4.0 - lead.ttc) * 2.0
            # Faster candidates are penalised more when the gap is closing.
            speed_factor = 1.0 + 0.1 * max(0.0, candidate_speed - ego_speed)
            collision = ttc_penalty * speed_factor

        # Comfort cost: penalise large speed change (proxy for accel/jerk).
        comfort = abs(candidate_speed - ego_speed) * 0.5

        # Progress cost: reward being close to the (legal) desired speed.
        progress = abs(speed_limit - candidate_speed) * 0.6

        total = 2.0 * collision + comfort + progress
        return _Candidate(candidate_speed, collision, comfort, progress, total)

    def plan(
        self,
        ego_x: float,
        ego_speed: float,
        decision: BehaviourDecision,
        target_speed_setpoint: float,
        speed_limit: float,
    ) -> PlannerState:
        """Produce the planner state (path, corridor, target speed, cost)."""

        target_lane = decision.target_lane
        lead = decision.lead

        # Behaviour-driven speed ceiling.
        if decision.state in (
            BehaviourState.EMERGENCY_STOP,
            BehaviourState.MINIMUM_RISK_MANOEUVRE,
            BehaviourState.STOP,
        ):
            desired = 0.0
        elif decision.state == BehaviourState.YIELD_PEDESTRIAN:
            desired = min(target_speed_setpoint, 3.0)
        elif decision.state == BehaviourState.PREPARE_TAKEOVER:
            desired = min(target_speed_setpoint, speed_limit * 0.7)
        else:
            desired = min(target_speed_setpoint, speed_limit)

        # Candidate speed profiles bracketing the desired speed.
        candidates_speeds = sorted(
            {
                max(0.0, desired),
                max(0.0, desired - 3.0),
                max(0.0, desired - 6.0),
                min(speed_limit, desired + 2.0),
                ego_speed,
            }
        )
        candidates = [
            self._evaluate(s, ego_speed, lead, speed_limit) for s in candidates_speeds
        ]
        best = min(candidates, key=lambda c: c.total)

        target_accel = self._speed_to_accel(ego_speed, best.target_speed)

        path = self._reference_path(ego_x, target_lane)
        left, right = self._corridor(ego_x, target_lane)

        return PlannerState(
            behaviour=decision.state,
            target_speed=round(best.target_speed, 2),
            target_acceleration=round(target_accel, 2),
            lead_distance=round(lead.distance, 2) if lead else None,
            lead_id=lead.track_id if lead else None,
            time_gap=1.8,
            reference_path=path,
            corridor_left=left,
            corridor_right=right,
            selected_cost=round(best.total, 3),
            valid=True,
        )

    @staticmethod
    def _speed_to_accel(current: float, target: float) -> float:
        """Convert a target speed into a bounded acceleration request."""

        return max(-6.0, min(3.0, (target - current) * 0.8))
