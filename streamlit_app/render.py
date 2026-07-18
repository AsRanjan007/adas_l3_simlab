"""Matplotlib renderers for the Streamlit dashboard.

Draws the bird's-eye simulation view (road, lanes, ego, other road users,
sensor cones, detected-object boxes, planned path and driving corridor) in the
same dark automotive style as the React canvas, plus the speed/target chart.
"""

from __future__ import annotations

import math

import matplotlib

matplotlib.use("Agg")
import matplotlib.patches as mpatches  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyBboxPatch, Wedge  # noqa: E402

from theme import COLORS, object_color  # noqa: E402


def _healthy(state, sensor: str) -> bool:
    for s in state.sensors:
        if s.sensor_type.value == sensor:
            return s.health.value not in ("blocked", "failed")
    return True


# The view is much wider (metres ahead) than it is tall (road width), so 1 m in
# x occupies far fewer pixels than 1 m in y. To keep vehicles reading as cars
# rather than thin slivers, their drawn length is multiplied by this factor
# (applied consistently to vehicles AND their detection boxes so they align).
LENGTH_STRETCH = 2.4


def birdseye_figure(state, view_len: float = 130.0):
    """Return a matplotlib Figure of the current simulation frame."""

    fig, ax = plt.subplots(figsize=(8.4, 4.7), dpi=100)
    fig.patch.set_facecolor(COLORS["bg"])
    ax.set_facecolor(COLORS["bg"])

    ego = state.ego
    num_lanes = state.lane.num_lanes
    lane_w = state.lane.lane_width
    half_road = num_lanes * lane_w / 2.0

    # Camera follows the ego; ego sits ~30% from the left.
    x0 = ego.x - view_len * 0.3
    x1 = ego.x + view_len * 0.7
    ax.set_xlim(x0, x1)
    # A little vertical padding beyond the road edges (shoulder / margin).
    ax.set_ylim(-half_road - 2.5, half_road + 2.5)
    ax.set_aspect("auto")
    ax.axis("off")

    # Road surface.
    ax.add_patch(mpatches.Rectangle((x0, -half_road), x1 - x0, 2 * half_road,
                                    facecolor="#10192a", edgecolor="none", zorder=0))
    # Road edges.
    for y in (-half_road, half_road):
        ax.plot([x0, x1], [y, y], color="#ffffff", alpha=0.18, lw=2, zorder=1)
    # Lane separators (dashed; amber when markings degraded).
    faded = state.odd.lane_marking_quality < 0.4
    for i in range(1, num_lanes):
        y = -half_road + i * lane_w
        ax.plot([x0, x1], [y, y], color=(COLORS["caution"] if faded else "#ffffff"),
                alpha=0.28, lw=1.4, ls=(0, (14, 12)), zorder=1)

    # Sensor cones (ego-centric).
    cones = [
        (180, 15, COLORS["accent"], _healthy(state, "radar")),
        (120, 45, COLORS["safe"], _healthy(state, "camera_front")),
        (100, 90, "#c792ea", _healthy(state, "lidar")),
    ]
    for rng, half, color, on in cones:
        if not on:
            continue
        heading_deg = math.degrees(ego.heading)
        ax.add_patch(Wedge((ego.x, ego.y), rng * 0.5, heading_deg - half,
                           heading_deg + half, facecolor=color, alpha=0.06,
                           edgecolor="none", zorder=2))

    # Planned path + corridor.
    if len(state.planner.reference_path) > 1:
        xs = [p.x for p in state.planner.reference_path]
        ys = [p.y for p in state.planner.reference_path]
        ax.plot(xs, ys, color=COLORS["accent"], alpha=0.6, lw=2, zorder=3)
        L, R = state.planner.corridor_left, state.planner.corridor_right
        if len(L) > 1 and len(R) > 1:
            cx = [p.x for p in L] + [p.x for p in reversed(R)]
            cy = [p.y for p in L] + [p.y for p in reversed(R)]
            ax.fill(cx, cy, color=COLORS["accent"], alpha=0.06, zorder=2)

    # Detected-object boxes (stretched to match the vehicle rendering).
    for o in state.objects:
        col = COLORS["danger"] if o.collision_risk > 0.5 else COLORS["safe"]
        dl = o.length * LENGTH_STRETCH
        ax.add_patch(mpatches.Rectangle(
            (o.x - dl / 2, o.y - o.width / 2), dl, o.width,
            fill=False, edgecolor=col, alpha=0.6, lw=1.2, zorder=4))
        if o.ttc is not None and o.ttc < 5:
            ax.text(o.x, o.y + o.width, f"{o.ttc:.1f}s", color=COLORS["caution"],
                    fontsize=7, ha="center", zorder=6)

    # Other road users.
    for n in state.npcs:
        _draw_vehicle(ax, n, object_color(n.type.value))
    # Ego.
    _draw_vehicle(ax, ego, COLORS["accent"], ego=True)

    fig.subplots_adjust(left=0, right=1, top=1, bottom=0)
    return fig


def _draw_vehicle(ax, v, color: str, ego: bool = False) -> None:
    t = v.type.value if hasattr(v.type, "value") else str(v.type)
    if t in ("pedestrian", "animal"):
        ax.add_patch(mpatches.Circle((v.x, v.y), max(0.6, v.width), color=color, zorder=5))
        return
    dl = v.length * LENGTH_STRETCH  # visually stretched length (see note above)
    box = FancyBboxPatch(
        (v.x - dl / 2, v.y - v.width / 2), dl, v.width,
        boxstyle="round,pad=0.02,rounding_size=0.4",
        facecolor=color, edgecolor="white" if ego else "none",
        linewidth=1.2 if ego else 0, alpha=1.0 if ego else 0.85, zorder=5)
    ax.add_patch(box)
    # Heading wedge (front of the vehicle).
    fx = v.x + math.cos(v.heading) * dl / 2
    fy = v.y + math.sin(v.heading) * v.width  # small forward tick in y
    ax.plot([v.x, fx], [v.y, fy], color="white", alpha=0.5, lw=1, zorder=6)
    if ego:
        ax.add_patch(mpatches.Rectangle(
            (v.x - dl / 2 - 0.6, v.y - v.width / 2 - 0.5),
            dl + 1.2, v.width + 1.0, fill=False,
            edgecolor=COLORS["accent"], alpha=0.7, lw=1.3, zorder=6))
