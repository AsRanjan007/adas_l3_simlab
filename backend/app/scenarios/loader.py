"""Scenario loader / catalogue.

Loads and validates scenario YAML/JSON files from a directory and exposes a
catalogue the API can list and fetch. Also supports saving a scenario back to
YAML for the scenario editor (section 18).
"""

from __future__ import annotations

import glob
import os

import yaml

from .schema import Scenario


class ScenarioCatalogue:
    """In-memory catalogue of validated scenarios keyed by id."""

    def __init__(self, directory: str) -> None:
        self.directory = directory
        self.scenarios: dict[str, Scenario] = {}

    def load_all(self) -> None:
        """Load every ``*.yaml`` / ``*.yml`` / ``*.json`` in the directory."""

        self.scenarios.clear()
        patterns = ("*.yaml", "*.yml", "*.json")
        for pattern in patterns:
            for path in sorted(glob.glob(os.path.join(self.directory, pattern))):
                try:
                    scenario = self.load_file(path)
                    self.scenarios[scenario.id] = scenario
                except Exception as exc:  # noqa: BLE001 - report & continue
                    # A malformed scenario should not break the whole catalogue.
                    print(f"[scenario] failed to load {path}: {exc}")

    @staticmethod
    def load_file(path: str) -> Scenario:
        with open(path, "r", encoding="utf-8") as handle:
            data = yaml.safe_load(handle)
        return Scenario.model_validate(data)

    def list(self) -> list[dict]:
        return [
            {
                "id": s.id,
                "name": s.name,
                "description": s.description,
                "region": s.region,
                "road_type": s.road.type.value,
                "weather": s.environment.weather.value,
                "max_duration_s": s.max_duration_s,
            }
            for s in sorted(self.scenarios.values(), key=lambda x: x.id)
        ]

    def get(self, scenario_id: str) -> Scenario | None:
        return self.scenarios.get(scenario_id)

    def save(self, scenario: Scenario) -> str:
        """Persist a scenario to YAML and register it. Returns the file path."""

        self.scenarios[scenario.id] = scenario
        path = os.path.join(self.directory, f"{scenario.id}.yaml")
        os.makedirs(self.directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            yaml.safe_dump(
                scenario.model_dump(mode="json"), handle, sort_keys=False
            )
        return path
