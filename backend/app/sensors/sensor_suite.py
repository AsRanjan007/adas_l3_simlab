"""Simulated sensor suite.

Each sensor turns ground-truth world state into noisy, health-degraded
measurements. The first runnable version uses ground-truth-plus-noise (as
permitted by section 5) with configurable noise, weather degradation, latency
and failure injection. Every sensor reports the mandated telemetry (timestamp,
measurement, confidence, health, latency, noise level, failure state).

The pipeline is: raw NPC states -> per-sensor detections (radar/camera/lidar/
ultrasonic) -> consumed by perception + fusion. GNSS/IMU feed localization.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from ..core.enums import (
    Lighting,
    ObjectType,
    SensorHealth,
    SensorType,
    Weather,
)
from ..core.schemas import SensorState, VehicleState


@dataclass
class RawDetection:
    """An intermediate, per-sensor detection before fusion."""

    source_id: str  # ground-truth id (used as association hint)
    type: ObjectType
    x: float
    y: float
    vx: float
    vy: float
    confidence: float
    sensor: SensorType
    length: float = 4.5
    width: float = 1.8


@dataclass
class WeatherContext:
    """Environmental context affecting sensor performance."""

    weather: Weather = Weather.CLEAR
    lighting: Lighting = Lighting.DAY


def _weather_factor(weather: Weather) -> float:
    """Multiplicative confidence factor from weather (1.0 = clear)."""

    return {
        Weather.CLEAR: 1.0,
        Weather.RAIN: 0.8,
        Weather.HEAVY_RAIN: 0.55,
        Weather.FOG: 0.5,
        Weather.DUST: 0.6,
    }[weather]


def _lighting_factor(lighting: Lighting, sensor: SensorType) -> float:
    """Lighting affects the camera far more than radar/lidar."""

    if sensor not in (SensorType.CAMERA_FRONT, SensorType.CAMERA_SURROUND):
        return 1.0
    return {
        Lighting.DAY: 1.0,
        Lighting.DUSK: 0.85,
        Lighting.NIGHT: 0.7,
        Lighting.NIGHT_GLARE: 0.5,
    }[lighting]


class BaseSensor:
    """Common behaviour: range/FOV gating, noise, health & telemetry."""

    sensor_type: SensorType = SensorType.RADAR
    max_range: float = 150.0
    fov: float = math.radians(60)  # half-angle
    base_noise: float = 0.3  # metres std-dev
    latency_ms: float = 30.0

    def __init__(self, rng: np.random.Generator) -> None:
        self.rng = rng
        self.health: SensorHealth = SensorHealth.OK
        self.failure: str | None = None

    def inject_failure(self, mode: str) -> None:
        """Force a failure/degradation mode (fault injection, section 16)."""

        self.failure = mode
        if mode in ("blocked", "blockage"):
            self.health = SensorHealth.BLOCKED
        elif mode in ("degraded", "noisy"):
            self.health = SensorHealth.DEGRADED
        elif mode in ("failed", "offline"):
            self.health = SensorHealth.FAILED
        else:
            self.health = SensorHealth.DEGRADED

    def clear_failure(self) -> None:
        self.failure = None
        self.health = SensorHealth.OK

    def _in_view(self, ego: VehicleState, tx: float, ty: float) -> bool:
        dx = tx - ego.x
        dy = ty - ego.y
        dist = math.hypot(dx, dy)
        if dist > self.max_range or dist < 0.1:
            return False
        bearing = math.atan2(dy, dx) - ego.heading
        bearing = math.atan2(math.sin(bearing), math.cos(bearing))
        return abs(bearing) <= self.fov

    def sense(
        self,
        ego: VehicleState,
        npcs: list[VehicleState],
        ctx: WeatherContext,
        sim_time: float,
    ) -> tuple[list[RawDetection], SensorState]:
        """Produce detections + telemetry for this sensor this frame."""

        detections: list[RawDetection] = []
        confidence = 1.0
        noise = self.base_noise

        weather_mult = _weather_factor(ctx.weather)
        light_mult = _lighting_factor(ctx.lighting, self.sensor_type)
        confidence *= weather_mult * light_mult

        if self.health in (SensorHealth.BLOCKED, SensorHealth.FAILED):
            confidence = 0.0
        elif self.health == SensorHealth.DEGRADED:
            confidence *= 0.5
            noise *= 3.0

        # Weather also worsens positional noise (esp. lidar in rain/fog).
        noise *= 1.0 + (1.0 - weather_mult)

        if confidence > 0.05:
            for npc in npcs:
                if not self._in_view(ego, npc.x, npc.y):
                    continue
                nx = npc.x + self.rng.normal(0, noise)
                ny = npc.y + self.rng.normal(0, noise)
                vx = npc.velocity * math.cos(npc.heading) + self.rng.normal(0, noise)
                vy = npc.velocity * math.sin(npc.heading) + self.rng.normal(0, noise)
                det_conf = min(1.0, confidence * self.rng.uniform(0.85, 1.0))
                detections.append(
                    RawDetection(
                        source_id=npc.id,
                        type=npc.type,
                        x=nx,
                        y=ny,
                        vx=vx,
                        vy=vy,
                        confidence=det_conf,
                        sensor=self.sensor_type,
                        length=npc.length,
                        width=npc.width,
                    )
                )

        state = SensorState(
            sensor_type=self.sensor_type,
            health=self.health,
            confidence=round(confidence, 3),
            latency_ms=self.latency_ms,
            noise_level=round(noise, 3),
            detections=len(detections),
            timestamp=sim_time,
            failure=self.failure,
        )
        return detections, state


class RadarSensor(BaseSensor):
    sensor_type = SensorType.RADAR
    max_range = 180.0
    fov = math.radians(30)
    base_noise = 0.4
    latency_ms = 20.0


class FrontCameraSensor(BaseSensor):
    sensor_type = SensorType.CAMERA_FRONT
    max_range = 120.0
    fov = math.radians(45)
    base_noise = 0.25
    latency_ms = 40.0


class LidarSensor(BaseSensor):
    sensor_type = SensorType.LIDAR
    max_range = 100.0
    fov = math.radians(180)
    base_noise = 0.15
    latency_ms = 50.0


class UltrasonicSensor(BaseSensor):
    sensor_type = SensorType.ULTRASONIC
    max_range = 6.0
    fov = math.radians(70)
    base_noise = 0.05
    latency_ms = 15.0


@dataclass
class GNSSIMUReading:
    """Localization sensor bundle output."""

    x: float
    y: float
    heading: float
    velocity: float
    acceleration: float
    yaw_rate: float
    confidence: float
    signal_lost: bool
    state: SensorState


class GNSSIMU:
    """GNSS + IMU with drift, temporary signal loss and a confidence score."""

    def __init__(self, rng: np.random.Generator) -> None:
        self.rng = rng
        self.drift = np.zeros(2)
        self.health = SensorHealth.OK
        self.failure: str | None = None

    def inject_failure(self, mode: str) -> None:
        self.failure = mode
        self.health = SensorHealth.FAILED if mode == "failed" else SensorHealth.DEGRADED

    def clear_failure(self) -> None:
        self.failure = None
        self.health = SensorHealth.OK
        self.drift = np.zeros(2)

    def read(self, ego: VehicleState, sim_time: float) -> GNSSIMUReading:
        signal_lost = self.health == SensorHealth.FAILED
        # Random-walk drift accumulates; larger when degraded.
        drift_scale = 0.02 if self.health == SensorHealth.OK else 0.15
        self.drift += self.rng.normal(0, drift_scale, size=2)
        # Bound the drift so it does not run away.
        self.drift = np.clip(self.drift, -3.0, 3.0)

        pos_noise = 0.1 if self.health == SensorHealth.OK else 0.6
        x = ego.x + self.drift[0] + self.rng.normal(0, pos_noise)
        y = ego.y + self.drift[1] + self.rng.normal(0, pos_noise)

        confidence = 1.0
        if self.health == SensorHealth.DEGRADED:
            confidence = 0.5
        if signal_lost:
            confidence = 0.1
        # Confidence decays with accumulated drift magnitude.
        confidence *= max(0.1, 1.0 - float(np.linalg.norm(self.drift)) / 4.0)

        state = SensorState(
            sensor_type=SensorType.GNSS,
            health=self.health,
            confidence=round(confidence, 3),
            latency_ms=100.0,
            noise_level=pos_noise,
            detections=0,
            timestamp=sim_time,
            failure=self.failure,
        )
        return GNSSIMUReading(
            x=x,
            y=y,
            heading=ego.heading + self.rng.normal(0, 0.01),
            velocity=ego.velocity + self.rng.normal(0, 0.1),
            acceleration=ego.acceleration,
            yaw_rate=ego.yaw_rate,
            confidence=round(confidence, 3),
            signal_lost=signal_lost,
            state=state,
        )


class SensorSuite:
    """Aggregates all object-detecting sensors + GNSS/IMU + telemetry.

    Provides one ``sense`` call per frame returning the raw detections (for
    fusion), the GNSS/IMU reading (for localization) and the list of
    :class:`SensorState` telemetry for the HMI sensor-health panel.
    """

    def __init__(self, rng: np.random.Generator) -> None:
        self.radar = RadarSensor(rng)
        self.camera = FrontCameraSensor(rng)
        self.lidar = LidarSensor(rng)
        self.ultrasonic = UltrasonicSensor(rng)
        self.gnss_imu = GNSSIMU(rng)
        self._by_type = {
            SensorType.RADAR: self.radar,
            SensorType.CAMERA_FRONT: self.camera,
            SensorType.LIDAR: self.lidar,
            SensorType.ULTRASONIC: self.ultrasonic,
        }

    def inject_failure(self, sensor: SensorType, mode: str) -> None:
        if sensor == SensorType.GNSS or sensor == SensorType.IMU:
            self.gnss_imu.inject_failure(mode)
        elif sensor in self._by_type:
            self._by_type[sensor].inject_failure(mode)

    def clear_failures(self) -> None:
        for sensor in self._by_type.values():
            sensor.clear_failure()
        self.gnss_imu.clear_failure()

    def sense(
        self,
        ego: VehicleState,
        npcs: list[VehicleState],
        ctx: WeatherContext,
        sim_time: float,
    ) -> tuple[list[RawDetection], GNSSIMUReading, list[SensorState]]:
        raw: list[RawDetection] = []
        states: list[SensorState] = []
        for sensor in self._by_type.values():
            dets, st = sensor.sense(ego, npcs, ctx, sim_time)
            raw.extend(dets)
            states.append(st)
        gnss = self.gnss_imu.read(ego, sim_time)
        states.append(gnss.state)
        return raw, gnss, states
