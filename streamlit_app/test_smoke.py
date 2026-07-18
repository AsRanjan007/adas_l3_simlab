"""Smoke test for the Streamlit dashboard using Streamlit's AppTest harness.

Runs the app headlessly, asserts it renders without exceptions and that the
core controls exist, then exercises a couple of interactions (activate L3,
inject an event) to confirm the engine wiring works end-to-end.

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

AppTest = pytest.importorskip("streamlit.testing.v1").AppTest
APP = os.path.join(_HERE, "app.py")


def _run():
    at = AppTest.from_file(APP, default_timeout=60)
    at.run()
    return at


def test_app_renders_without_exception():
    at = _run()
    assert not at.exception
    labels = {b.label for b in at.button}
    assert "Activate L3" in labels
    assert "▶" in labels
    assert len(at.selectbox) == 1  # scenario selector
    assert len(at.button) >= 20    # full control surface


def test_activate_l3_and_event():
    at = _run()
    for b in at.button:
        if b.label == "Activate L3":
            b.click()
            break
    at.run()
    assert not at.exception
    for b in at.button:
        if b.label == "Cut-in":
            b.click()
            break
    at.run()
    assert not at.exception


def test_scenario_switch():
    at = _run()
    options = at.selectbox[0].options
    assert len(options) >= 20
    at.selectbox[0].select(options[1])
    at.run()
    assert not at.exception
