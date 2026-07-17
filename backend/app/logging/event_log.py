"""Event logging and run recording.

Records discrete events (behaviour changes, takeover requests, faults,
collisions, near misses, scenario results) onto a timeline, and stores the
full per-frame state stream so a run can be replayed or exported. Supports JSON
run export and CSV metrics export (section 19 / 20).
"""

from __future__ import annotations

import csv
import io
import json
import time
from dataclasses import dataclass, field

from ..core.enums import SafetyLevel
from ..core.schemas import SimEvent, SimulationState


@dataclass
class RunRecord:
    """A complete recorded simulation run."""

    run_id: str
    scenario_id: str | None
    started_at: float
    events: list[SimEvent] = field(default_factory=list)
    frames: list[dict] = field(default_factory=list)  # serialised SimulationState
    result: str = "running"

    def summary(self) -> dict:
        return {
            "run_id": self.run_id,
            "scenario_id": self.scenario_id,
            "started_at": self.started_at,
            "num_events": len(self.events),
            "num_frames": len(self.frames),
            "result": self.result,
            "duration_s": self.frames[-1]["sim_time"] if self.frames else 0.0,
        }


class EventLogger:
    """Collects events and frames for the active run."""

    def __init__(self, store_frames: bool = True, frame_stride: int = 2) -> None:
        self.store_frames = store_frames
        self.frame_stride = max(1, frame_stride)  # decimate frames for storage
        self.run: RunRecord | None = None

    def start_run(self, run_id: str, scenario_id: str | None) -> None:
        self.run = RunRecord(
            run_id=run_id, scenario_id=scenario_id, started_at=time.time()
        )

    def log(
        self,
        sim_time: float,
        frame: int,
        category: str,
        message: str,
        level: SafetyLevel = SafetyLevel.INFO,
        data: dict | None = None,
    ) -> SimEvent | None:
        if self.run is None:
            return None
        event = SimEvent(
            sim_time=round(sim_time, 2),
            frame=frame,
            category=category,
            level=level,
            message=message,
            data=data or {},
        )
        self.run.events.append(event)
        return event

    def record_frame(self, state: SimulationState) -> None:
        if self.run is None or not self.store_frames:
            return
        if state.frame % self.frame_stride == 0:
            self.run.frames.append(json.loads(state.model_dump_json()))

    def finish_run(self, result: str) -> None:
        if self.run is not None:
            self.run.result = result

    def export_json(self) -> str:
        if self.run is None:
            return "{}"
        return json.dumps(
            {
                "summary": self.run.summary(),
                "events": [json.loads(e.model_dump_json()) for e in self.run.events],
                "frames": self.run.frames,
            },
            indent=2,
        )

    def export_metrics_csv(self) -> str:
        """Flatten each recorded frame's metrics into a CSV string."""

        if self.run is None or not self.run.frames:
            return ""
        buffer = io.StringIO()
        first_metrics = self.run.frames[0]["metrics"]
        fieldnames = ["frame", "sim_time"] + list(first_metrics.keys())
        writer = csv.DictWriter(buffer, fieldnames=fieldnames)
        writer.writeheader()
        for f in self.run.frames:
            row = {"frame": f["frame"], "sim_time": f["sim_time"]}
            row.update(f["metrics"])
            writer.writerow(row)
        return buffer.getvalue()
