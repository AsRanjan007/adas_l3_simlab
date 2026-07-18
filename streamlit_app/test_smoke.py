"""Smoke tests for the Streamlit 3D dashboard.

Validates the replay engine (deterministic frame generation, multiple
simultaneous events) and that the Streamlit app renders without exceptions via
the AppTest harness.

Run:  cd streamlit_app && python -m pytest test_smoke.py
"""

from __future__ import annotations

import os
import sys

import pytest

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.normpath(os.path.join(_HERE, ".."))
sys.path.insert(0, _HERE)
sys.path.insert(0, os.path.join(_ROOT, "backend"))

from app.scenarios.loader import ScenarioCatalogue  # noqa: E402
import replay  # noqa: E402
import scene3d  # noqa: E402

SCENARIO_DIR = os.path.join(_ROOT, "scenarios")


def _cat():
    c = ScenarioCatalogue(SCENARIO_DIR)
    c.load_all()
    return c


def test_replay_generates_frames():
    cat = _cat()
    res = replay.run_replay(cat.get("01_highway_l3_cruise"), automation="l3_conditional")
    assert len(res.frames) > 10
    assert res.result in ("pass", "fail", "running", "inconclusive")
    f = res.frames[len(res.frames) // 2]
    assert {"t", "ego", "npcs", "objs", "mode"} <= set(f.keys())


def test_multiple_events_together():
    cat = _cat()
    tl = [
        replay.TimelineEvent(4.0, "set_weather", {"weather": "heavy_rain"}),
        replay.TimelineEvent(4.0, "inject_fault", {"sensor": "camera", "mode": "blocked"}),
        replay.TimelineEvent(4.0, "driver_ignore", {}),
    ]
    res = replay.run_replay(cat.get("01_highway_l3_cruise"), timeline=tl, automation="l3_conditional")
    # Compound fault + unavailable driver should force a minimum-risk manoeuvre.
    assert any(f["mrm"]["on"] for f in res.frames)


def test_replay_deterministic():
    cat = _cat()
    a = replay.run_replay(cat.get("02_lead_vehicle_slowing"), automation="l3_conditional")
    b = replay.run_replay(cat.get("02_lead_vehicle_slowing"), automation="l3_conditional")
    assert [f["ego"]["x"] for f in a.frames] == [f["ego"]["x"] for f in b.frames]


def test_scene_html_builds():
    cat = _cat()
    res = replay.run_replay(cat.get("03_sudden_cut_in"), automation="l3_conditional")
    html = scene3d.build_scene_html(res.frames, res.road, {"scenario_name": res.scenario_name})
    assert "THREE" in html and "__PAYLOAD__" not in html
    assert "WebGLRenderer" in html


def test_app_renders_without_exception():
    AppTest = pytest.importorskip("streamlit.testing.v1").AppTest
    at = AppTest.from_file(os.path.join(_HERE, "app.py"), default_timeout=90)
    at.run()
    assert not at.exception
    assert len(at.selectbox) >= 1
    labels = {b.label for b in at.button}
    assert any("Run simulation" in x for x in labels)
