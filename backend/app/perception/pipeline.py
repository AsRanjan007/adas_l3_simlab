"""Perception + sensor-fusion pipeline.

Groups raw per-sensor detections by their source, applies confidence-weighted
fusion across modalities, feeds fused positions to the Kalman multi-object
tracker and produces the :class:`DetectedObject` list (with lane association,
TTC and collision risk) consumed by prediction, planning and safety.
"""

from __future__ import annotations

import math
from collections import defaultdict

from ..core.enums import ObjectType, SensorType
from ..core.schemas import DetectedObject, VehicleState
from ..fusion.kalman import MultiObjectTracker
from ..sensors.sensor_suite import RawDetection
from ..simulation.road import Road
from .ttc import collision_risk, longitudinal_ttc


class PerceptionPipeline:
    """Turns raw sensor detections into a fused, tracked object list."""

    def __init__(self, dt: float, road: Road) -> None:
        self.dt = dt
        self.road = road
        self.tracker = MultiObjectTracker(dt)
        # Stable mapping from ground-truth source id -> track id for hints.
        self._source_to_track: dict[str, str] = {}

    def reset(self, road: Road | None = None) -> None:
        if road is not None:
            self.road = road
        self.tracker.reset()
        self._source_to_track.clear()

    def _fuse_by_source(
        self, raw: list[RawDetection]
    ) -> dict[str, dict]:
        """Confidence-weighted fusion of detections sharing a source id."""

        groups: dict[str, list[RawDetection]] = defaultdict(list)
        for det in raw:
            groups[det.source_id].append(det)

        fused: dict[str, dict] = {}
        for source_id, dets in groups.items():
            total_w = sum(d.confidence for d in dets) or 1e-6
            x = sum(d.x * d.confidence for d in dets) / total_w
            y = sum(d.y * d.confidence for d in dets) / total_w
            vx = sum(d.vx * d.confidence for d in dets) / total_w
            vy = sum(d.vy * d.confidence for d in dets) / total_w
            # Object type: pick the highest-confidence camera/lidar classification.
            best = max(dets, key=lambda d: d.confidence)
            # Fused confidence rises when multiple modalities agree.
            conf = min(1.0, best.confidence * (1.0 + 0.15 * (len(dets) - 1)))
            fused[source_id] = dict(
                x=x,
                y=y,
                vx=vx,
                vy=vy,
                type=best.type,
                confidence=conf,
                length=best.length,
                width=best.width,
                sensors=sorted({d.sensor for d in dets}, key=lambda s: s.value),
            )
        return fused

    def process(
        self, ego: VehicleState, raw: list[RawDetection]
    ) -> list[DetectedObject]:
        """Run fusion + tracking and return the detected-object list."""

        fused = self._fuse_by_source(raw)

        # Feed the tracker with fused positions (hint = source id).
        detections = [(v["x"], v["y"], sid) for sid, v in fused.items()]
        # Map each source to a fused record for enrichment after tracking.
        source_order = [sid for sid, _ in fused.items()]

        # Associate fused records with tracks by nearest position.
        confirmed = self.tracker.step(detections)

        objects: list[DetectedObject] = []
        used_tracks: set[str] = set()
        for sid in source_order:
            rec = fused[sid]
            # Find nearest confirmed track to this fused record.
            best_id = None
            best_d = 3.0
            for tid, track in confirmed.items():
                if tid in used_tracks:
                    continue
                dx = track.state[0] - rec["x"]
                dy = track.state[1] - rec["y"]
                d = math.hypot(dx, dy)
                if d < best_d:
                    best_d = d
                    best_id = tid
            track_id = best_id if best_id else sid
            if best_id:
                used_tracks.add(best_id)

            obj = self._build_object(ego, track_id, rec)
            objects.append(obj)

        return objects

    def _build_object(
        self, ego: VehicleState, track_id: str, rec: dict
    ) -> DetectedObject:
        """Enrich a fused record into a full DetectedObject."""

        dx = rec["x"] - ego.x
        dy = rec["y"] - ego.y
        # Longitudinal distance in the ego frame (ahead is positive).
        along = dx * math.cos(ego.heading) + dy * math.sin(ego.heading)
        # Relative speed along ego heading (positive = closing).
        ego_vx = ego.velocity * math.cos(ego.heading)
        ego_vy = ego.velocity * math.sin(ego.heading)
        rel_vx = ego_vx - rec["vx"]
        rel_vy = ego_vy - rec["vy"]
        closing = rel_vx * math.cos(ego.heading) + rel_vy * math.sin(ego.heading)

        distance = max(0.0, along)
        ttc = longitudinal_ttc(distance, closing) if along > 0 else None
        risk = collision_risk(ttc, distance) if along > 0 else 0.0

        lane = self.road.lane_of(rec["y"])
        heading = math.atan2(rec["vy"], rec["vx"]) if (rec["vx"] or rec["vy"]) else ego.heading

        return DetectedObject(
            track_id=track_id,
            type=rec["type"],
            x=rec["x"],
            y=rec["y"],
            vx=rec["vx"],
            vy=rec["vy"],
            heading=heading,
            length=rec["length"],
            width=rec["width"],
            lane=lane,
            confidence=round(rec["confidence"], 3),
            distance=round(distance, 2),
            relative_speed=round(closing, 2),
            ttc=round(ttc, 2) if ttc is not None else None,
            collision_risk=round(risk, 3),
            detected_by=rec["sensors"],
        )
