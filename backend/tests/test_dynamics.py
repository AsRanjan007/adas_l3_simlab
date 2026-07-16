"""Tests for vehicle dynamics (kinematic bicycle model)."""

from __future__ import annotations

import math

import pytest

from app.core.config import VehicleParams
from app.core.enums import ObjectType
from app.core.schemas import VehicleState
from app.vehicle.dynamics import BicycleModel, integrate_npc


def _ego(v=10.0):
    return VehicleState(
        id="ego", type=ObjectType.CAR, x=0.0, y=0.0, heading=0.0, velocity=v, is_ego=True
    )


def test_straight_line_motion():
    model = BicycleModel(VehicleParams())
    s = _ego(10.0)
    s = model.step(s, target_accel=0.0, target_steer=0.0, dt=0.1)
    assert s.x == pytest.approx(1.0, abs=1e-6)
    assert s.y == pytest.approx(0.0, abs=1e-9)
    assert s.heading == pytest.approx(0.0, abs=1e-9)


def test_acceleration_limits_and_jerk():
    p = VehicleParams(max_acceleration=3.0, max_jerk=5.0)
    model = BicycleModel(p)
    s = _ego(0.0)
    # Request a huge acceleration; jerk limiting caps the first-step change.
    s = model.step(s, target_accel=100.0, target_steer=0.0, dt=0.1)
    assert s.acceleration <= p.max_jerk * 0.1 + 1e-6


def test_velocity_never_negative():
    model = BicycleModel(VehicleParams())
    s = _ego(1.0)
    for _ in range(20):
        s = model.step(s, target_accel=-8.0, target_steer=0.0, dt=0.1)
    assert s.velocity >= 0.0


def test_steering_turns_vehicle():
    model = BicycleModel(VehicleParams())
    s = _ego(10.0)
    for _ in range(10):
        s = model.step(s, target_accel=0.0, target_steer=0.3, dt=0.1)
    # A positive steering angle should yaw the vehicle (heading changes).
    assert s.heading > 0.0
    assert s.y > 0.0


def test_yaw_rate_matches_geometry():
    p = VehicleParams(wheelbase=2.7, max_steer_rate=100.0)
    model = BicycleModel(p)
    s = _ego(10.0)
    s = model.step(s, target_accel=0.0, target_steer=0.1, dt=0.1)
    expected = 10.0 / 2.7 * math.tan(s.steering_angle)
    assert s.yaw_rate == pytest.approx(expected, rel=1e-3)


def test_integrate_npc_advances_position():
    s = VehicleState(id="n", type=ObjectType.CAR, x=0.0, y=0.0, heading=0.0, velocity=5.0)
    s = integrate_npc(s, target_accel=0.0, dt=0.2)
    assert s.x == pytest.approx(1.0, abs=1e-6)
