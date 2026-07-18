"""ADAS L3+ Simulator — Streamlit 3D dashboard.

A second front-end for the simulator with a real 3D perspective visualisation
(Three.js: real road geometry + 3D vehicle meshes + chase camera + full HUD).

Design: *precompute-and-replay*. Python runs the whole scenario deterministically
(with a user-defined timeline of events/faults that can overlap), then the
browser plays the run smoothly in 3D — no Streamlit rerun stutter, and multiple
events can be scheduled to fire together. All controls live in the sidebar so the
3D view fills the screen and the layout stays usable on mobile.

Run:  streamlit run streamlit_app/app.py
"""

from __future__ import annotations

import os
import sys

import streamlit as st
import streamlit.components.v1 as components

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _HERE)
sys.path.insert(0, os.path.normpath(os.path.join(_HERE, "..", "backend")))

from app.scenarios.loader import ScenarioCatalogue  # noqa: E402
from replay import TimelineEvent, run_replay  # noqa: E402
from scene3d import build_scene_html  # noqa: E402

st.set_page_config(page_title="ADAS L3+ Simulator (3D)", page_icon="🚗", layout="wide")

SCENARIO_DIR = os.environ.get(
    "ADAS_SCENARIO_DIR", os.path.normpath(os.path.join(_HERE, "..", "scenarios"))
)

# Catalogue and available event types (label -> action + default params).
EVENTS: dict[str, tuple[str, dict]] = {
    "Sudden cut-in": ("cut_in", {"gap": 16, "delta_v": 6}),
    "Pedestrian crossing": ("pedestrian_cross", {"distance": 32}),
    "Ambulance approaching": ("emergency_vehicle", {}),
    "Heavy rain": ("set_weather", {"weather": "heavy_rain"}),
    "Fog": ("set_weather", {"weather": "fog"}),
    "Lose lane markings": ("lose_lane_markings", {}),
    "ODD exit / boundary": ("odd_exit", {}),
    "Driver ignores": ("driver_ignore", {}),
    "Driver distracted": ("driver_distracted", {"level": 0.9, "phone": True}),
    "Camera blocked": ("inject_fault", {"sensor": "camera", "mode": "blocked"}),
    "Radar failure": ("inject_fault", {"sensor": "radar", "mode": "failed"}),
    "LiDAR degraded": ("inject_fault", {"sensor": "lidar", "mode": "degraded"}),
    "Localization failure": ("localization_failure", {}),
    "Lane change left": ("request_lane_change", {"direction": "left"}),
    "Lane change right": ("request_lane_change", {"direction": "right"}),
}


@st.cache_resource
def get_catalogue() -> ScenarioCatalogue:
    cat = ScenarioCatalogue(SCENARIO_DIR)
    cat.load_all()
    return cat


catalogue = get_catalogue()
scenarios = catalogue.list()
ids = [s["id"] for s in scenarios]
names = {s["id"]: s["name"] for s in scenarios}

if "timeline" not in st.session_state:
    st.session_state.timeline = []  # list[dict(time, label, action, params)]
if "result" not in st.session_state:
    st.session_state.result = None


def _run(scenario_id: str, automation: str, tgt_kmh: float, gap: float) -> None:
    scenario = catalogue.get(scenario_id)
    timeline = [
        TimelineEvent(time=e["time"], action=e["action"], params=e["params"], label=e["label"])
        for e in st.session_state.timeline
    ]
    res = run_replay(
        scenario, timeline=timeline, automation=automation,
        target_speed_kmh=tgt_kmh, time_gap=gap, decimate=2,
    )
    st.session_state.result = res


# ------------------------------------------------------------------ sidebar
with st.sidebar:
    st.markdown("### 🚗 ADAS L3+ Simulator")
    st.caption("3D simulation · configure, then run & replay")

    scenario_id = st.selectbox("Scenario", ids, format_func=lambda i: names[i])
    st.caption(next((s["description"] for s in scenarios if s["id"] == scenario_id), ""))

    automation = st.radio(
        "Start automation", ["l3_conditional", "l2_supervised", "manual"],
        format_func=lambda x: {"l3_conditional": "Level 3", "l2_supervised": "Level 2", "manual": "Manual"}[x],
        horizontal=True,
    )
    tgt_kmh = st.slider("Target speed (km/h)", 0, 130, 100)
    gap = st.slider("ACC time gap (s)", 1.0, 3.0, 1.8, 0.1)

    st.divider()
    st.markdown("**Event timeline** — schedule any number of events (they can overlap)")
    ec = st.columns([3, 2])
    ev_label = ec[0].selectbox("Event", list(EVENTS.keys()), label_visibility="collapsed")
    ev_time = ec[1].number_input("At (s)", 0.0, 120.0, 3.0, 0.5, label_visibility="collapsed")
    if st.button("➕ Add event", use_container_width=True):
        action, params = EVENTS[ev_label]
        st.session_state.timeline.append(
            {"time": float(ev_time), "label": ev_label, "action": action, "params": dict(params)}
        )

    if st.session_state.timeline:
        for i, e in enumerate(sorted(st.session_state.timeline, key=lambda x: x["time"])):
            row = st.columns([5, 1])
            row[0].write(f"`{e['time']:.1f}s` — {e['label']}")
            if row[1].button("✕", key=f"del{i}"):
                st.session_state.timeline.remove(e)
                st.rerun()
        if st.button("Clear timeline", use_container_width=True):
            st.session_state.timeline = []
            st.rerun()
    else:
        st.caption("No events scheduled — add some, or just run the scenario.")

    st.divider()
    run_clicked = st.button("▶ Run simulation", type="primary", use_container_width=True)

# -------------------------------------------------------------- run + render
if run_clicked or st.session_state.result is None:
    with st.spinner("Simulating…"):
        _run(scenario_id, automation, tgt_kmh, gap)

res = st.session_state.result
meta = {
    "scenario_name": res.scenario_name,
    "scenario_id": res.scenario_id,
    "result": res.result,
}
components.html(build_scene_html(res.frames, res.road, meta, height=640), height=660, scrolling=False)

# Run summary + event log below the 3D view.
c1, c2 = st.columns([1, 2])
with c1:
    st.markdown("#### Result")
    color = {"pass": "🟢", "fail": "🔴"}.get(res.result, "⚪")
    st.markdown(f"{color} **{res.result.upper()}** · {len(res.frames)} frames · "
                f"{res.frames[-1]['t']:.0f}s")
    m = res.metrics
    mc = st.columns(3)
    mc[0].metric("Collisions", m["col"])
    mc[1].metric("Near miss", m["nm"])
    mc[2].metric("Min TTC", f"{m['mttc']:.2f}" if m["mttc"] is not None else "—")
    st.caption("Software simulation — not for controlling a real vehicle.")
with c2:
    st.markdown("#### Event log")
    if res.events:
        log = "\n".join(f"{e['t']:>5.1f}  {e['msg']}" for e in res.events[-30:])
        st.code(log, language=None)
    else:
        st.caption("No events recorded.")

st.caption(
    "Tip: schedule several events at the same time (e.g. *Heavy rain* + *Camera "
    "blocked* + *Driver ignores* at 4s) to simulate compound situations together, "
    "then press **Run simulation**. Use the in-view controls to play/pause, "
    "scrub, change camera (Chase / Top / Cockpit) and playback speed."
)
