"""Time-to-collision and collision-risk utilities.

TTC is the primary trigger for AEB and the safety supervisor. We compute a
longitudinal TTC (constant-velocity approximation) for objects that are ahead
of and in the ego's path, and derive a bounded 0..1 collision-risk score.
"""

from __future__ import annotations

from typing import Optional


def longitudinal_ttc(distance: float, relative_speed: float) -> Optional[float]:
    """Return TTC in seconds, or ``None`` if not closing.

    ``distance`` is the gap between vehicle rears/fronts (m). ``relative_speed``
    is the closing speed (m/s, positive = approaching). If we are not closing
    (relative_speed <= 0) there is no finite time to collision.
    """

    if relative_speed <= 1e-3:
        return None
    ttc = distance / relative_speed
    return max(0.0, ttc)


def collision_risk(ttc: Optional[float], distance: float) -> float:
    """Map TTC and distance to a bounded 0..1 collision-risk score.

    Risk grows sharply as TTC drops below a few seconds and as absolute
    distance shrinks. The two contributions are combined and clamped.
    """

    if ttc is None:
        # Not closing: risk only from being very close (e.g. tailing static).
        return max(0.0, min(1.0, (5.0 - distance) / 5.0)) * 0.3

    ttc_risk = max(0.0, min(1.0, (4.0 - ttc) / 4.0))
    dist_risk = max(0.0, min(1.0, (10.0 - distance) / 10.0))
    return max(0.0, min(1.0, 0.75 * ttc_risk + 0.25 * dist_risk))
