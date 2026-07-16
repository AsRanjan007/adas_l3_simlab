"""Metrics collector.

Accumulates safety and comfort KPIs over a run (section 20): collisions,
near-misses, min TTC/distance, lane departures, harsh braking/steering,
max accel/decel/jerk and the takeover-response time. These feed both the live
HMI and the exported run report / pass-fail evaluation.
"""

from __future__ import annotations

from ..core.schemas import DetectedObject, Metrics, VehicleState
from ..simulation.road import Road


class MetricsCollector:
    """Stateful metrics accumulator updated once per frame."""

    HARSH_BRAKE = 4.0  # m/s^2
    HARSH_STEER_RATE = 0.5  # rad/s

    def __init__(self, road: Road) -> None:
        self.road = road
        self.m = Metrics()
        self._prev_accel = 0.0
        self._prev_steer = 0.0
        self._collided_ids: set[str] = set()
        self._near_miss_active: set[str] = set()

    def reset(self, road: Road) -> None:
        self.road = road
        self.m = Metrics()
        self._prev_accel = 0.0
        self._prev_steer = 0.0
        self._collided_ids = set()
        self._near_miss_active = set()

    def update(
        self,
        sim_time: float,
        dt: float,
        ego: VehicleState,
        npcs: list[VehicleState],
        objects: list[DetectedObject],
        lateral_offset: float,
        min_ttc: float | None,
        near_miss_distance: float,
        takeover_response_time: float | None,
        mrm_completed: bool,
    ) -> Metrics:
        m = self.m
        m.sim_time = round(sim_time, 2)

        # Acceleration / deceleration / jerk envelope.
        accel = ego.acceleration
        m.max_acceleration = max(m.max_acceleration, accel)
        m.max_deceleration = min(m.max_deceleration, accel)
        jerk = abs(accel - self._prev_accel) / dt if dt > 0 else 0.0
        m.max_jerk = max(m.max_jerk, round(jerk, 2))
        if accel <= -self.HARSH_BRAKE and self._prev_accel > -self.HARSH_BRAKE:
            m.harsh_braking_events += 1
        self._prev_accel = accel

        steer_rate = abs(ego.steering_angle - self._prev_steer) / dt if dt > 0 else 0.0
        if steer_rate >= self.HARSH_STEER_RATE:
            m.harsh_steering_events += 1
        self._prev_steer = ego.steering_angle

        # Lane-centre error & departures.
        m.lane_center_error = round(abs(lateral_offset), 3)
        if abs(lateral_offset) > self.road.lane_width * 0.5:
            m.lane_departures += 1

        # Speed-limit violations.
        if ego.velocity > self.road.speed_limit + 1.0:
            m.speed_violations += 1

        # Min TTC.
        if min_ttc is not None:
            m.min_ttc = min_ttc if m.min_ttc is None else min(m.min_ttc, min_ttc)

        # Closest physical distance to any NPC + collision / near-miss counting.
        # Use an axis-aligned bounding-box model: a collision requires overlap
        # in BOTH the longitudinal and lateral axes. This avoids false positives
        # for vehicles travelling side-by-side in adjacent lanes (which a naive
        # centre-to-centre circular check would wrongly flag).
        for npc in npcs:
            dx = abs(npc.x - ego.x)
            dy = abs(npc.y - ego.y)
            long_gap = dx - (ego.length / 2 + npc.length / 2)
            lat_gap = dy - (ego.width / 2 + npc.width / 2)
            # The "gap" reported is the dominant separation: positive if clear
            # on either axis, else the (negative) penetration depth.
            gap = max(long_gap, lat_gap)
            if m.min_obstacle_distance is None or gap < m.min_obstacle_distance:
                m.min_obstacle_distance = round(gap, 2)
            collided = long_gap <= 0.0 and lat_gap <= 0.0
            # A near miss = came dangerously close on BOTH axes without contact.
            near = (
                not collided
                and long_gap <= near_miss_distance
                and lat_gap <= near_miss_distance * 0.5
            )
            if collided and npc.id not in self._collided_ids:
                m.collisions += 1
                self._collided_ids.add(npc.id)
            elif near:
                # Count once per approach: only on entering the near-miss band.
                if npc.id not in self._near_miss_active and npc.id not in self._collided_ids:
                    m.near_misses += 1
                    self._near_miss_active.add(npc.id)
            elif not near:
                self._near_miss_active.discard(npc.id)

        if takeover_response_time is not None:
            m.takeover_response_time = round(takeover_response_time, 2)
        m.mrm_completed = mrm_completed
        return m

    def snapshot(self) -> Metrics:
        return self.m.model_copy(deep=True)
