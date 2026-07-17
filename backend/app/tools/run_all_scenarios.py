"""Headless scenario regression runner.

Runs every scenario in the catalogue to completion and prints a pass/fail
summary. Used as a fast regression gate (``make scenarios``) and in CI. Exits
non-zero if any scenario ends with a FAIL result, so it doubles as a check.
"""

from __future__ import annotations

import os
import sys

from ..core.config import load_config
from ..core.enums import ScenarioResult, SimStatus
from ..logging.event_log import EventLogger
from ..scenarios.loader import ScenarioCatalogue
from ..simulation.engine import SimulationEngine

_HERE = os.path.dirname(os.path.abspath(__file__))
SCENARIO_DIR = os.environ.get(
    "ADAS_SCENARIO_DIR", os.path.normpath(os.path.join(_HERE, "..", "..", "..", "scenarios"))
)


def main() -> int:
    cfg = load_config()
    catalogue = ScenarioCatalogue(SCENARIO_DIR)
    catalogue.load_all()
    if not catalogue.scenarios:
        print(f"No scenarios found in {SCENARIO_DIR}")
        return 1

    print(f"Running {len(catalogue.scenarios)} scenarios from {SCENARIO_DIR}\n")
    failures = 0
    for sid, scenario in catalogue.scenarios.items():
        eng = SimulationEngine(cfg, EventLogger())
        eng.load_scenario(scenario)
        eng.start()
        steps = int(scenario.max_duration_s / cfg.sim.dt) + 5
        last = None
        for _ in range(steps):
            last = eng.step()
            if last.status in (SimStatus.FINISHED, SimStatus.STOPPED):
                break
        result = last.scenario_result if last else ScenarioResult.INCONCLUSIVE
        ok = result == ScenarioResult.PASS
        failures += 0 if ok else 1
        flag = "PASS" if ok else "FAIL"
        print(
            f"[{flag}] {sid:32s} collisions={last.metrics.collisions} "
            f"min_ttc={last.metrics.min_ttc} mrm={last.metrics.mrm_completed} "
            f"takeover_resp={last.metrics.takeover_response_time}"
        )

    print(f"\n{len(catalogue.scenarios) - failures}/{len(catalogue.scenarios)} passed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
