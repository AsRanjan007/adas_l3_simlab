"""Kinematic bicycle model for the ego vehicle.

The bicycle model is a good balance between realism and simplicity for ADAS
prototyping: it captures the coupling between speed, steering and heading
without needing tyre/slip parameters. Longitudinal motion is driven by a
requested acceleration that is rate limited (jerk) and clamped to the
vehicle envelope. NPCs use the same integrator with simpler control.
"""

from __future__ import annotations

import math

from ..core.config import VehicleParams
from ..core.schemas import VehicleState


class BicycleModel:
    """Rear-axle kinematic bicycle integrator with actuation limits."""

    def __init__(self, params: VehicleParams) -> None:
        self.params = params
        self._prev_accel = 0.0
        self._prev_steer = 0.0

    def reset(self) -> None:
        self._prev_accel = 0.0
        self._prev_steer = 0.0

    def step(
        self,
        state: VehicleState,
        target_accel: float,
        target_steer: float,
        dt: float,
    ) -> VehicleState:
        """Advance ``state`` by ``dt`` seconds given target accel & steering.

        Returns a new :class:`VehicleState`. Applies jerk limiting on
        acceleration and steering-rate limiting on the steering angle so the
        motion stays physically plausible and comfortable.
        """

        p = self.params

        # --- Longitudinal: jerk-limited, envelope-clamped acceleration ---
        accel = max(-p.max_braking, min(p.max_acceleration, target_accel))
        max_da = p.max_jerk * dt
        accel = max(self._prev_accel - max_da, min(self._prev_accel + max_da, accel))
        self._prev_accel = accel

        velocity = state.velocity + accel * dt
        if velocity < 0.0:  # a road vehicle does not roll backwards here
            velocity = 0.0
            accel = (velocity - state.velocity) / dt if dt > 0 else 0.0

        # --- Lateral: steering-rate-limited, envelope-clamped steering ---
        steer = max(-p.max_steer, min(p.max_steer, target_steer))
        max_ds = p.max_steer_rate * dt
        steer = max(self._prev_steer - max_ds, min(self._prev_steer + max_ds, steer))
        self._prev_steer = steer

        # Yaw rate from bicycle geometry: omega = v / L * tan(delta)
        yaw_rate = velocity / p.wheelbase * math.tan(steer)

        heading = state.heading + yaw_rate * dt
        heading = math.atan2(math.sin(heading), math.cos(heading))  # wrap

        x = state.x + velocity * math.cos(heading) * dt
        y = state.y + velocity * math.sin(heading) * dt

        return state.model_copy(
            update=dict(
                x=x,
                y=y,
                heading=heading,
                velocity=velocity,
                acceleration=accel,
                steering_angle=steer,
                yaw_rate=yaw_rate,
            )
        )


def integrate_npc(state: VehicleState, target_accel: float, dt: float) -> VehicleState:
    """Simple straight-line longitudinal integrator for NPC vehicles.

    NPCs mostly travel along their lane; lateral motion is handled by the NPC
    behaviour model (lane changes) which sets heading directly.
    """

    velocity = max(0.0, state.velocity + target_accel * dt)
    x = state.x + velocity * math.cos(state.heading) * dt
    y = state.y + velocity * math.sin(state.heading) * dt
    return state.model_copy(
        update=dict(x=x, y=y, velocity=velocity, acceleration=target_accel)
    )
