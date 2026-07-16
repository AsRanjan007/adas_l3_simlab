"""Behaviour planner (finite-state machine).

Selects a high-level behaviour from the perceived scene, ODD/takeover status
and any pending lane-change request. Includes gap-acceptance logic for lane
changes (blind-spot + rear-vehicle-speed check). The chosen behaviour drives
the motion planner's target speed and reference lane.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from ..core.enums import BehaviourState, ObjectType
from ..core.schemas import DetectedObject


@dataclass
class BehaviourDecision:
    """Output of the behaviour planner for one tick."""

    state: BehaviourState
    target_lane: int
    lead: Optional[DetectedObject]
    reason: str


class BehaviourPlanner:
    """Rule-based hierarchical FSM behaviour planner."""

    def __init__(self, num_lanes: int) -> None:
        self.num_lanes = num_lanes
        self._pending_lane_change: Optional[int] = None  # +1 left, -1 right

    def reset(self, num_lanes: int) -> None:
        self.num_lanes = num_lanes
        self._pending_lane_change = None

    def request_lane_change(self, direction: str) -> None:
        """Queue a driver/system requested lane change ('left' or 'right')."""

        self._pending_lane_change = 1 if direction == "left" else -1

    def _find_lead(
        self, current_lane: int, objects: list[DetectedObject]
    ) -> Optional[DetectedObject]:
        """Nearest in-lane object ahead of the ego."""

        candidates = [
            o
            for o in objects
            if o.lane == current_lane and o.distance > 0 and o.relative_speed is not None
        ]
        if not candidates:
            return None
        return min(candidates, key=lambda o: o.distance)

    def _gap_acceptable(
        self, target_lane: int, objects: list[DetectedObject]
    ) -> bool:
        """Blind-spot + gap-acceptance check for a lane change.

        Requires a clear longitudinal gap ahead and behind in the target lane
        and no fast-approaching rear vehicle (rear-vehicle-speed analysis).
        """

        for o in objects:
            if o.lane != target_lane:
                continue
            # Ahead gap.
            if 0 <= o.distance <= 15:
                return False
            # Behind gap (distance < 0 means behind); rear approaching fast?
            if -12 <= o.distance < 0:
                return False
            if o.distance < 0 and o.relative_speed < -3.0:
                # Rear vehicle closing quickly -> unsafe.
                return False
        return True

    def _evasive_lane(
        self, current_lane: int, objects: list[DetectedObject]
    ) -> Optional[int]:
        """Return an adjacent lane to evade into, or ``None`` if braking only.

        Triggers when an object in the current lane is close and either
        near-stationary or oncoming (a head-on / wrong-way threat), and an
        adjacent lane passes the gap-acceptance check.
        """

        # Vulnerable road users are never swerved around — we brake/yield for
        # them (an evasive swerve could move into their crossing path).
        vru = {ObjectType.PEDESTRIAN, ObjectType.BICYCLE, ObjectType.ANIMAL}
        blocking = None
        for o in objects:
            if o.lane != current_lane or o.distance <= 0 or o.distance > 60:
                continue
            if o.type in vru:
                continue
            # Only evade for a genuinely imminent closing threat (short TTC);
            # a lead we are merely following has no/large TTC and is handled by
            # ACC, not by swerving.
            if o.ttc is None or o.ttc > 2.5:
                continue
            near_stationary = abs(o.vx) + abs(o.vy) < 2.0
            # Oncoming: its velocity opposes the +x travel direction.
            oncoming = o.vx < -1.0
            if not (near_stationary or oncoming):
                continue
            if blocking is None or o.distance < blocking.distance:
                blocking = o
        if blocking is None:
            return None

        # Prefer the left adjacent lane, then the right, if the gap is clear.
        for target in (current_lane + 1, current_lane - 1):
            if 0 <= target < self.num_lanes and self._gap_acceptable(target, objects):
                return target
        return None

    def decide(
        self,
        current_lane: int,
        objects: list[DetectedObject],
        takeover_active: bool,
        mrm_active: bool,
        emergency: bool,
    ) -> BehaviourDecision:
        """Select the behaviour state for this tick."""

        # Evasive Steering Assist (section 8): when an in-lane object is on a
        # short-TTC collision course (stationary or oncoming/wrong-way) and
        # braking alone will not clear it, steer into a clear adjacent lane.
        # Evaluated before the hard-emergency gate so there is time to act.
        if not (mrm_active or takeover_active):
            evade_lane = self._evasive_lane(current_lane, objects)
            if evade_lane is not None:
                return BehaviourDecision(
                    BehaviourState.AVOID_OBSTACLE,
                    evade_lane,
                    None,
                    f"Evasive manoeuvre to lane {evade_lane}",
                )

        # Highest priority: emergency / MRM / takeover override nominal driving.
        if emergency:
            return BehaviourDecision(
                BehaviourState.EMERGENCY_STOP, current_lane, None, "Critical TTC"
            )
        if mrm_active:
            return BehaviourDecision(
                BehaviourState.MINIMUM_RISK_MANOEUVRE,
                0,
                None,
                "Minimum-risk manoeuvre in progress",
            )
        if takeover_active:
            return BehaviourDecision(
                BehaviourState.PREPARE_TAKEOVER,
                current_lane,
                self._find_lead(current_lane, objects),
                "Takeover requested",
            )

        # Yield to pedestrians/cyclists crossing ahead in our lane.
        for o in objects:
            if o.type in (ObjectType.PEDESTRIAN, ObjectType.BICYCLE, ObjectType.ANIMAL):
                if o.lane == current_lane and 0 < o.distance < 40:
                    return BehaviourDecision(
                        BehaviourState.YIELD_PEDESTRIAN,
                        current_lane,
                        o,
                        f"Yielding to {o.type.value} ahead",
                    )

        # Yield to emergency vehicles.
        for o in objects:
            if o.type == ObjectType.EMERGENCY_VEHICLE and o.distance < 80:
                return BehaviourDecision(
                    BehaviourState.YIELD_EMERGENCY_VEHICLE,
                    max(0, current_lane - 1),
                    None,
                    "Yielding to emergency vehicle",
                )

        # Handle a pending lane change if the gap is acceptable.
        if self._pending_lane_change is not None:
            target = current_lane + self._pending_lane_change
            if 0 <= target < self.num_lanes and self._gap_acceptable(target, objects):
                direction = (
                    BehaviourState.CHANGE_LANE_LEFT
                    if self._pending_lane_change > 0
                    else BehaviourState.CHANGE_LANE_RIGHT
                )
                self._pending_lane_change = None
                return BehaviourDecision(
                    direction, target, None, f"Lane change to lane {target}"
                )
            # If unsafe or out of range, cancel and return to lane.
            self._pending_lane_change = None
            return BehaviourDecision(
                BehaviourState.KEEP_LANE,
                current_lane,
                self._find_lead(current_lane, objects),
                "Lane change cancelled — gap not acceptable",
            )

        lead = self._find_lead(current_lane, objects)
        if lead is not None and lead.distance < 90:
            return BehaviourDecision(
                BehaviourState.FOLLOW_VEHICLE,
                current_lane,
                lead,
                f"Following {lead.type.value} at {lead.distance:.0f} m",
            )

        return BehaviourDecision(
            BehaviourState.KEEP_LANE, current_lane, None, "Lane clear"
        )
