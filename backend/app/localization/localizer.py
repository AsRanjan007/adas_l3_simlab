"""Localization: fuses GNSS/IMU with lane geometry (map matching).

Produces the ego's global position, lane-relative position, heading and a
localization-confidence score with an uncertainty estimate. A light
complementary filter blends the noisy GNSS position with the dead-reckoned
prediction from the vehicle model, then snaps laterally to the road (map
matching) to recover the lane-relative pose.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from ..core.schemas import LaneInfo, VehicleState
from ..sensors.sensor_suite import GNSSIMUReading
from ..simulation.road import Road


@dataclass
class LocalizationResult:
    """Localization output surfaced to ODD, planning and the HMI."""

    x: float
    y: float
    heading: float
    confidence: float
    uncertainty: float  # metres (1-sigma position uncertainty)
    lane: int
    lateral_offset: float
    heading_error: float
    distance_to_boundary: float | None


class Localizer:
    """Complementary GNSS/IMU + map-matching localizer."""

    def __init__(self, road: Road) -> None:
        self.road = road
        self._x = 0.0
        self._y = 0.0
        self._initialised = False

    def reset(self, road: Road) -> None:
        self.road = road
        self._initialised = False

    def update(
        self, gnss: GNSSIMUReading, ego: VehicleState, dt: float
    ) -> tuple[LocalizationResult, LaneInfo]:
        """Fuse GNSS with dead reckoning and map-match to the road."""

        if not self._initialised:
            self._x, self._y = gnss.x, gnss.y
            self._initialised = True

        # Dead-reckon the previous estimate forward with IMU velocity/heading.
        dr_x = self._x + gnss.velocity * math.cos(gnss.heading) * dt
        dr_y = self._y + gnss.velocity * math.sin(gnss.heading) * dt

        # Complementary blend: trust GNSS more when its confidence is high.
        alpha = 0.15 + 0.5 * gnss.confidence  # GNSS weight
        self._x = alpha * gnss.x + (1 - alpha) * dr_x
        self._y = alpha * gnss.y + (1 - alpha) * dr_y

        # Map matching: identify lane and lateral offset.
        lane = self.road.lane_of(self._y)
        lateral_offset = self.road.lateral_offset(self._y, lane)
        heading_error = math.atan2(math.sin(gnss.heading), math.cos(gnss.heading))

        uncertainty = max(0.1, (1.0 - gnss.confidence) * 3.0)
        confidence = gnss.confidence

        boundary = None
        if self.road.odd_boundary_x is not None:
            boundary = max(0.0, self.road.odd_boundary_x - self._x)

        result = LocalizationResult(
            x=self._x,
            y=self._y,
            heading=gnss.heading,
            confidence=round(confidence, 3),
            uncertainty=round(uncertainty, 2),
            lane=lane,
            lateral_offset=round(lateral_offset, 3),
            heading_error=round(heading_error, 4),
            distance_to_boundary=round(boundary, 1) if boundary is not None else None,
        )

        lane_info = LaneInfo(
            current_lane=lane,
            num_lanes=self.road.num_lanes,
            lane_width=self.road.lane_width,
            lane_center_y=self.road.lane_center_y(lane),
            lateral_offset=round(lateral_offset, 3),
            heading_error=round(heading_error, 4),
            speed_limit=self.road.speed_limit,
        )
        return result, lane_info
