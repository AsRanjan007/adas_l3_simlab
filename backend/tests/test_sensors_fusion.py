"""Tests for sensor simulation, Kalman filter and multi-object tracking."""

from __future__ import annotations

import numpy as np

from app.core.enums import ObjectType, SensorHealth, SensorType
from app.core.schemas import VehicleState
from app.fusion.kalman import KalmanTrack, MultiObjectTracker
from app.sensors.sensor_suite import RadarSensor, SensorSuite, WeatherContext


def _ego():
    return VehicleState(id="ego", type=ObjectType.CAR, x=0, y=0, heading=0, velocity=20, is_ego=True)


def _npc(x, y=0.0, v=18.0):
    return VehicleState(id="n1", type=ObjectType.CAR, x=x, y=y, heading=0, velocity=v)


def test_radar_detects_in_range():
    rng = np.random.default_rng(1)
    radar = RadarSensor(rng)
    dets, state = radar.sense(_ego(), [_npc(50.0)], WeatherContext(), 0.0)
    assert len(dets) == 1
    assert state.sensor_type == SensorType.RADAR
    assert state.health == SensorHealth.OK
    assert dets[0].confidence > 0.0


def test_radar_ignores_out_of_range():
    rng = np.random.default_rng(1)
    radar = RadarSensor(rng)
    dets, _ = radar.sense(_ego(), [_npc(500.0)], WeatherContext(), 0.0)
    assert len(dets) == 0


def test_blocked_sensor_reports_no_confidence():
    rng = np.random.default_rng(1)
    radar = RadarSensor(rng)
    radar.inject_failure("blocked")
    dets, state = radar.sense(_ego(), [_npc(40.0)], WeatherContext(), 0.0)
    assert state.health == SensorHealth.BLOCKED
    assert state.confidence == 0.0
    assert len(dets) == 0


def test_sensor_noise_is_deterministic_with_seed():
    a = SensorSuite(np.random.default_rng(7))
    b = SensorSuite(np.random.default_rng(7))
    da, *_ = a.sense(_ego(), [_npc(45.0)], WeatherContext(), 0.0)
    db, *_ = b.sense(_ego(), [_npc(45.0)], WeatherContext(), 0.0)
    assert da[0].x == db[0].x  # same seed -> identical noise


def test_kalman_track_converges():
    track = KalmanTrack("T1", 0.0, 0.0, dt=0.1)
    # Feed a target moving at +1 m/s in x.
    for i in range(1, 40):
        track.predict()
        track.update(np.array([i * 0.1, 0.0]))
    vx, vy = track.velocity
    assert abs(vx - 1.0) < 0.2
    assert abs(vy) < 0.2


def test_tracker_creates_and_prunes_tracks():
    tracker = MultiObjectTracker(dt=0.1, max_misses=3)
    confirmed = tracker.step([(10.0, 0.0, "a"), (20.0, 3.5, "b")])
    assert len(confirmed) == 2
    # Stop feeding detections; tracks should be pruned after max_misses.
    for _ in range(5):
        tracker.step([])
    assert len(tracker.tracks) == 0


def test_gnss_confidence_drops_when_failed():
    suite = SensorSuite(np.random.default_rng(3))
    suite.inject_failure(SensorType.GNSS, "failed")
    reading = suite.gnss_imu.read(_ego(), 0.0)
    assert reading.signal_lost is True
    assert reading.confidence < 0.5
