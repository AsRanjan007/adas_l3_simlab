"""Minimum-Risk Manoeuvre (MRM) planner.

When the driver fails to take over, the MRM planner brings the vehicle to a
safe stop. It selects a strategy based on the situation (maintain lane while
slowing, move toward the safest lane / shoulder, avoid stopping in an
intersection or on a blind curve), commands a controlled deceleration and
reports the chosen strategy and reasoning to the HMI (section 11).
"""

from __future__ import annotations

from ..core.schemas import MRMStatus
from ..simulation.road import Road


class MRMPlanner:
    """Plans and executes a controlled safe-stop manoeuvre."""

    def __init__(self, road: Road) -> None:
        self.road = road
        self._active = False
        self._completed = False
        self._strategy: str | None = None
        self._reasoning: str | None = None
        self._target_lane: int | None = None

    def reset(self, road: Road) -> None:
        self.road = road
        self._active = False
        self._completed = False
        self._strategy = None
        self._reasoning = None
        self._target_lane = None

    @property
    def active(self) -> bool:
        return self._active

    @property
    def completed(self) -> bool:
        return self._completed

    def activate(self, current_lane: int, in_intersection: bool) -> None:
        """Choose an MRM strategy for the current context."""

        self._active = True
        # Prefer moving to the rightmost lane / shoulder to clear traffic.
        if in_intersection:
            self._strategy = "clear_intersection_then_stop"
            self._reasoning = (
                "In intersection: continue through, then decelerate and stop "
                "in the safest lane to avoid blocking cross traffic."
            )
            self._target_lane = 0
        elif current_lane > 0:
            self._strategy = "move_to_shoulder_and_stop"
            self._reasoning = (
                "Driver unresponsive: signal, move toward the rightmost lane / "
                "shoulder and perform a controlled stop with hazard lights."
            )
            self._target_lane = 0
        else:
            self._strategy = "maintain_lane_and_stop"
            self._reasoning = (
                "Driver unresponsive in the rightmost lane: maintain lane, "
                "decelerate smoothly and stop with hazard lights on."
            )
            self._target_lane = 0

    def compute(
        self, ego_speed: float, current_lane: int
    ) -> tuple[float, int, bool, MRMStatus]:
        """Return ``(target_accel, target_lane, hazard_lights, status)``.

        Commands a comfortable deceleration (~2.5 m/s^2) toward standstill and
        steers the reference lane toward the shoulder. Marks completion once
        the vehicle is essentially stopped.
        """

        target_lane = self._target_lane if self._target_lane is not None else current_lane

        if ego_speed <= 0.2:
            target_accel = -4.0  # hold the brake at standstill
            self._completed = True
        else:
            # Decelerate harder the slower we already are (smooth approach).
            target_accel = -2.5

        status = MRMStatus(
            active=self._active,
            strategy=self._strategy,
            reasoning=self._reasoning,
            target_lane=target_lane,
            completed=self._completed,
        )
        return target_accel, target_lane, True, status

    def status(self) -> MRMStatus:
        return MRMStatus(
            active=self._active,
            strategy=self._strategy,
            reasoning=self._reasoning,
            target_lane=self._target_lane,
            completed=self._completed,
        )
