"""Non-player (NPC) traffic behaviour model.

Each NPC follows an Intelligent-Driver-Model (IDM) style longitudinal policy
parameterised by a configurable behaviour profile (aggressiveness, lane
discipline, reaction time, following distance, gap acceptance, cut-in
probability, wrong-way probability, indicator usage). This supports the mixed,
undisciplined traffic required for Indian-road scenarios (section 9).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from ..core.enums import ObjectType
from ..core.schemas import VehicleState
from ..vehicle.dynamics import integrate_npc
from .road import Road


@dataclass
class BehaviourProfile:
    """Configurable NPC driving-behaviour parameters (0..1 unless noted)."""

    aggressiveness: float = 0.4
    lane_discipline: float = 0.8
    reaction_time: float = 1.0  # seconds
    following_distance: float = 2.0  # desired time gap (s)
    gap_acceptance: float = 0.5
    speed_compliance: float = 0.9
    cut_in_probability: float = 0.02  # per second
    wrong_way_probability: float = 0.0
    pedestrian_risk_tolerance: float = 0.3
    indicator_usage: float = 0.7

    @classmethod
    def disciplined(cls) -> "BehaviourProfile":
        return cls()

    @classmethod
    def indian_mixed(cls) -> "BehaviourProfile":
        """Profile for dense, lane-loose Indian mixed traffic."""

        return cls(
            aggressiveness=0.7,
            lane_discipline=0.35,
            reaction_time=1.3,
            following_distance=1.2,
            gap_acceptance=0.7,
            speed_compliance=0.6,
            cut_in_probability=0.08,
            wrong_way_probability=0.0,
            pedestrian_risk_tolerance=0.6,
            indicator_usage=0.3,
        )


class NPCController:
    """Advances one NPC per tick using an IDM-like policy + lateral drift."""

    # IDM constants tuned for the simulator.
    A_MAX = 1.5  # m/s^2 max accel
    B_COMFORT = 2.0  # m/s^2 comfortable decel
    MIN_GAP = 2.0  # m standstill gap
    DELTA = 4.0

    def __init__(self, road: Road, rng: np.random.Generator) -> None:
        self.road = road
        self.rng = rng

    def _idm_accel(
        self, npc: VehicleState, lead: VehicleState | None, profile: BehaviourProfile
    ) -> float:
        """Intelligent Driver Model acceleration."""

        desired_speed = self.road.speed_limit * (0.6 + 0.5 * profile.speed_compliance)
        # Type-based speed caps (trucks/buses/autos are slower).
        caps = {
            ObjectType.TRUCK: 22.0,
            ObjectType.BUS: 20.0,
            ObjectType.AUTO_RICKSHAW: 14.0,
            ObjectType.MOTORCYCLE: 25.0,
            ObjectType.BICYCLE: 6.0,
        }
        desired_speed = min(desired_speed, caps.get(npc.type, 33.0))

        free = self.A_MAX * (1.0 - (npc.velocity / max(1.0, desired_speed)) ** self.DELTA)

        if lead is None:
            return free

        gap = math.hypot(lead.x - npc.x, lead.y - npc.y) - (npc.length / 2 + lead.length / 2)
        gap = max(0.1, gap)
        approach = npc.velocity - lead.velocity
        s_star = (
            self.MIN_GAP
            + npc.velocity * profile.following_distance
            + (npc.velocity * approach) / (2 * math.sqrt(self.A_MAX * self.B_COMFORT))
        )
        interaction = self.A_MAX * (s_star / gap) ** 2
        return free - interaction

    def _find_lead(
        self, npc: VehicleState, others: list[VehicleState]
    ) -> VehicleState | None:
        """Nearest same-lane vehicle ahead of ``npc``."""

        npc_lane = self.road.lane_of(npc.y)
        best = None
        best_d = 1e9
        for o in others:
            if o.id == npc.id:
                continue
            if self.road.lane_of(o.y) != npc_lane:
                continue
            # Ahead along the road (+x).
            d = o.x - npc.x
            if 0 < d < best_d:
                best_d = d
                best = o
        return best

    def step(
        self,
        npc: VehicleState,
        all_vehicles: list[VehicleState],
        profile: BehaviourProfile,
        dt: float,
    ) -> VehicleState:
        """Advance one NPC (longitudinal IDM + gentle lane keeping)."""

        others = [v for v in all_vehicles if v.id != npc.id]
        lead = self._find_lead(npc, others)
        accel = self._idm_accel(npc, lead, profile)
        accel = max(-self.B_COMFORT * 2, min(self.A_MAX, accel))

        new = integrate_npc(npc, accel, dt)

        # Lateral behaviour: pull gently toward the current lane centre, with
        # some drift for low-discipline traffic (partial out-of-lane driving).
        lane = self.road.lane_of(new.y)
        target_y = self.road.lane_center_y(lane)
        discipline = profile.lane_discipline
        drift = self.rng.normal(0, (1.0 - discipline) * 0.15)
        new_y = new.y + (target_y - new.y) * 0.05 * discipline + drift
        new = new.model_copy(update=dict(y=new_y, lane=lane))
        return new
