"""Shared pytest fixtures."""

from __future__ import annotations

import os

import numpy as np
import pytest

from app.core.config import load_config
from app.logging.event_log import EventLogger
from app.scenarios.loader import ScenarioCatalogue
from app.simulation.engine import SimulationEngine

SCENARIO_DIR = os.path.normpath(
    os.path.join(os.path.dirname(__file__), "..", "..", "scenarios")
)


@pytest.fixture
def config():
    return load_config()


@pytest.fixture
def rng():
    return np.random.default_rng(42)


@pytest.fixture
def catalogue():
    cat = ScenarioCatalogue(SCENARIO_DIR)
    cat.load_all()
    return cat


@pytest.fixture
def engine(config, catalogue):
    eng = SimulationEngine(config, EventLogger())
    first = next(iter(catalogue.scenarios.values()))
    eng.load_scenario(first)
    return eng


def run_scenario(config, catalogue, scenario_id, extra_steps=5):
    """Helper: run a scenario headless to completion, return final state."""

    scenario = catalogue.get(scenario_id)
    eng = SimulationEngine(config, EventLogger())
    eng.load_scenario(scenario)
    eng.start()
    steps = int(scenario.max_duration_s / config.sim.dt) + extra_steps
    last = None
    for _ in range(steps):
        last = eng.step()
        if last.status.value in ("finished", "stopped"):
            break
    return last, eng
