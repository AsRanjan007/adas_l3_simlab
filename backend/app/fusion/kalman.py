"""Kalman-filter based multi-object tracking.

A constant-velocity Kalman filter tracks each object in the 2D world frame with
state [x, y, vx, vy]. Sensor detections (noisy positions) are the measurements.
Tracks are associated to detections by nearest-neighbour gating, created for
unmatched detections and pruned after a few missed updates. This provides the
"Kalman-filter-based multi-object tracking example" required by section 5.
"""

from __future__ import annotations

from typing import Optional

import numpy as np


class KalmanTrack:
    """A single constant-velocity Kalman filter track."""

    def __init__(self, track_id: str, x: float, y: float, dt: float) -> None:
        self.id = track_id
        self.dt = dt
        # State vector: [x, y, vx, vy]
        self.state = np.array([x, y, 0.0, 0.0], dtype=float)
        # Covariance: start uncertain on velocity.
        self.P = np.diag([1.0, 1.0, 10.0, 10.0])
        # Process & measurement noise.
        self.Q = np.diag([0.05, 0.05, 0.5, 0.5])
        self.R = np.diag([0.6, 0.6])
        self.misses = 0
        self.hits = 1
        self.age = 0

    def _F(self) -> np.ndarray:
        dt = self.dt
        return np.array(
            [
                [1, 0, dt, 0],
                [0, 1, 0, dt],
                [0, 0, 1, 0],
                [0, 0, 0, 1],
            ],
            dtype=float,
        )

    def predict(self) -> None:
        F = self._F()
        self.state = F @ self.state
        self.P = F @ self.P @ F.T + self.Q
        self.age += 1

    def update(self, z: np.ndarray) -> None:
        """Correct the state with a position measurement ``z = [x, y]``."""

        H = np.array([[1, 0, 0, 0], [0, 1, 0, 0]], dtype=float)
        y = z - H @ self.state
        S = H @ self.P @ H.T + self.R
        K = self.P @ H.T @ np.linalg.inv(S)
        self.state = self.state + K @ y
        self.P = (np.eye(4) - K @ H) @ self.P
        self.misses = 0
        self.hits += 1

    @property
    def position(self) -> tuple[float, float]:
        return float(self.state[0]), float(self.state[1])

    @property
    def velocity(self) -> tuple[float, float]:
        return float(self.state[2]), float(self.state[3])


class MultiObjectTracker:
    """Manages a set of Kalman tracks with nearest-neighbour association."""

    def __init__(self, dt: float, gate: float = 4.0, max_misses: int = 5) -> None:
        self.dt = dt
        self.gate = gate  # association distance gate (m)
        self.max_misses = max_misses
        self.tracks: list[KalmanTrack] = []
        self._next_id = 0

    def reset(self) -> None:
        self.tracks = []
        self._next_id = 0

    def _new_id(self) -> str:
        self._next_id += 1
        return f"T{self._next_id:03d}"

    def step(
        self, detections: list[tuple[float, float, Optional[str]]]
    ) -> dict[str, KalmanTrack]:
        """Advance all tracks and fuse ``detections`` = list of (x, y, hint).

        Returns a mapping of track id -> track for tracks confirmed this step.
        The optional ``hint`` (e.g. a ground-truth id) helps stable association
        in the simplified simulator but is not required.
        """

        for track in self.tracks:
            track.predict()
            track.misses += 1

        unmatched = list(range(len(detections)))

        # Greedy nearest-neighbour association within the gate.
        for track in self.tracks:
            best_j = -1
            best_d = self.gate
            for j in unmatched:
                dx = detections[j][0] - track.state[0]
                dy = detections[j][1] - track.state[1]
                dist = (dx * dx + dy * dy) ** 0.5
                if dist < best_d:
                    best_d = dist
                    best_j = j
            if best_j >= 0:
                z = np.array(detections[best_j][:2], dtype=float)
                track.update(z)
                unmatched.remove(best_j)

        # Spawn new tracks for unmatched detections.
        for j in unmatched:
            x, y, _ = detections[j]
            self.tracks.append(KalmanTrack(self._new_id(), x, y, self.dt))

        # Prune stale tracks.
        self.tracks = [t for t in self.tracks if t.misses <= self.max_misses]

        return {t.id: t for t in self.tracks if t.misses == 0}
