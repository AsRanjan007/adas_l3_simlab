"""Road network model.

The first runnable simulator uses a straight multi-lane road oriented along
the +x axis. This keeps geometry maths trivial (lane centre = constant y) while
still exercising lane keeping, lane changes, merges and ODD boundaries. The
interface (`lane_center_y`, `lane_of`, `project`) is deliberately generic so a
curved-road or map-based implementation can replace it later.
"""

from __future__ import annotations

from dataclasses import dataclass

from ..core.enums import RoadType


@dataclass
class Road:
    """A straight road with ``num_lanes`` uniform lanes.

    Lane 0 is the rightmost lane; lane centres are laid out symmetrically so
    the road is centred on ``y = 0``. ``length`` marks the end of the modelled
    segment (used for ODD boundaries and highway exits).
    """

    num_lanes: int = 2
    lane_width: float = 3.5
    length: float = 2000.0
    speed_limit: float = 27.0  # m/s
    road_type: RoadType = RoadType.HIGHWAY
    odd_boundary_x: float | None = None  # x at which the ODD ends, if any

    def total_width(self) -> float:
        return self.num_lanes * self.lane_width

    def lane_center_y(self, lane: int) -> float:
        """Return the y coordinate of the centre-line of ``lane``."""

        lane = max(0, min(self.num_lanes - 1, lane))
        # Right edge of the road is at the most negative y.
        right_edge = -self.total_width() / 2.0
        return right_edge + (lane + 0.5) * self.lane_width

    def lane_of(self, y: float) -> int:
        """Return the lane index containing world coordinate ``y``."""

        right_edge = -self.total_width() / 2.0
        idx = int((y - right_edge) // self.lane_width)
        return max(0, min(self.num_lanes - 1, idx))

    def lateral_offset(self, y: float, lane: int) -> float:
        """Signed lateral offset of ``y`` from the centre of ``lane`` (m)."""

        return y - self.lane_center_y(lane)

    def is_on_road(self, y: float) -> bool:
        half = self.total_width() / 2.0
        return -half <= y <= half

    def left_edge_y(self) -> float:
        return self.total_width() / 2.0

    def right_edge_y(self) -> float:
        return -self.total_width() / 2.0

    def shoulder_y(self) -> float:
        """y coordinate of the safe shoulder (just outside the right edge)."""

        return self.right_edge_y() - self.lane_width * 0.5
