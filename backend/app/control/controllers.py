"""Vehicle controllers: ACC (longitudinal) and lane keeping (lateral).

These convert the motion-planner targets into a low-level target acceleration
and steering angle. The safety supervisor sits downstream and may override
either command, keeping nominal control and safety logic independent
(coding standard 26 / functional-safety design).
"""

from __future__ import annotations

import math
from typing import Optional

from ..core.config import ACCParams, AEBParams, LaneKeepParams
from ..core.schemas import DetectedObject


class ACCController:
    """Adaptive Cruise Control: speed regulation + constant-time-gap following.

    Blends two PID-like terms and takes the more conservative (min) demand:
      * free-flow term drives ``velocity`` toward ``target_speed``
      * following term maintains ``time_gap`` seconds to the lead vehicle
    Supports stop-and-go (holds at ``min_gap`` when the lead is stopped).
    """

    def __init__(self, params: ACCParams) -> None:
        self.p = params
        self._prev_gap_error = 0.0

    def reset(self) -> None:
        self._prev_gap_error = 0.0

    def compute(
        self,
        ego_speed: float,
        target_speed: float,
        lead: Optional[DetectedObject],
        time_gap: float,
        dt: float,
    ) -> float:
        """Return a target longitudinal acceleration (m/s^2)."""

        # Free-flow: proportional to speed error.
        free_accel = self.p.kp_speed * (target_speed - ego_speed)

        if lead is None:
            return free_accel

        # Desired following distance = standstill gap + time-gap * speed.
        desired_gap = self.p.min_gap + time_gap * ego_speed
        gap_error = lead.distance - desired_gap
        d_gap = (gap_error - self._prev_gap_error) / dt if dt > 0 else 0.0
        self._prev_gap_error = gap_error

        # Closing speed term (lead.relative_speed > 0 means approaching).
        follow_accel = (
            self.p.kp_gap * gap_error
            + self.p.kd_gap * (-lead.relative_speed)
        )

        # Take the more conservative demand between free-flow and following.
        accel = min(free_accel, follow_accel)

        # Stop-and-go: if lead is basically stopped and we are at the gap, hold.
        if lead.distance <= self.p.min_gap and ego_speed < 0.5:
            accel = min(accel, 0.0)
        return accel


class LaneKeepController:
    """Stanley-style lateral controller for lane centring.

    Steering = heading error + atan2(k * crosstrack, k_soft + v). The soft
    term keeps the controller stable at very low speed. Returns a target
    steering angle (rad).
    """

    def __init__(self, params: LaneKeepParams) -> None:
        self.p = params

    def compute(
        self, lateral_offset: float, heading_error: float, speed: float
    ) -> float:
        """Compute target steering angle from lateral & heading error.

        ``lateral_offset`` is the signed distance from the lane centre (m,
        positive = vehicle is left of centre). ``heading_error`` is the
        vehicle heading minus the lane heading (rad).
        """

        crosstrack_term = math.atan2(
            -self.p.k_crosstrack * lateral_offset, self.p.k_soft + speed
        )
        return -self.p.k_heading * heading_error + crosstrack_term


class AEBController:
    """Automatic Emergency Braking staged intervention.

    Given the minimum TTC among relevant objects, returns a requested
    deceleration (0 if no intervention) and the stage name for logging/HMI.
    """

    def __init__(self, params: AEBParams) -> None:
        self.p = params

    def compute(self, min_ttc: Optional[float]) -> tuple[float, str]:
        """Return ``(decel, stage)`` where decel is a positive m/s^2 value."""

        if min_ttc is None:
            return 0.0, "none"
        if min_ttc <= self.p.full_ttc:
            return self.p.full_decel, "full"
        if min_ttc <= self.p.partial_ttc:
            return self.p.partial_decel, "partial"
        if min_ttc <= self.p.warn_ttc:
            return 0.0, "warn"
        return 0.0, "none"
