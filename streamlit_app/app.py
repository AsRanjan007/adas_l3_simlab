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

import json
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

# Available event types (label -> action + default params). Events whose effect
# persists (weather, faults, lane loss, ODD exit, driver state) support a
# duration; the replay engine auto-schedules a matching recovery action.
EVENTS: dict[str, tuple[str, dict, bool]] = {
    "Sudden cut-in": ("cut_in", {"gap": 16, "delta_v": 6}, False),
    "Pedestrian crossing": ("pedestrian_cross", {"distance": 32}, False),
    "Ambulance approaching": ("emergency_vehicle", {}, False),
    "Heavy rain": ("set_weather", {"weather": "heavy_rain"}, True),
    "Fog": ("set_weather", {"weather": "fog"}, True),
    "Lose lane markings": ("lose_lane_markings", {}, True),
    "ODD exit / boundary": ("odd_exit", {}, True),
    "Driver ignores": ("driver_ignore", {}, True),
    "Driver distracted": ("driver_distracted", {"level": 0.9, "phone": True}, True),
    "Camera blocked": ("inject_fault", {"sensor": "camera", "mode": "blocked"}, True),
    "Radar failure": ("inject_fault", {"sensor": "radar", "mode": "failed"}, True),
    "LiDAR degraded": ("inject_fault", {"sensor": "lidar", "mode": "degraded"}, True),
    "Localization failure": ("localization_failure", {}, True),
    "Lane change left": ("request_lane_change", {"direction": "left"}, False),
    "Lane change right": ("request_lane_change", {"direction": "right"}, False),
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

st.session_state.setdefault("timeline", [])
st.session_state.setdefault("result", None)
st.session_state.setdefault("run_nonce", 0)  # forces the 3D component to reload


def _run(scenario_id: str, automation: str, tgt_kmh: float, gap: float) -> None:
    scenario = catalogue.get(scenario_id)
    timeline = [
        TimelineEvent(time=e["time"], action=e["action"], params=e["params"],
                      label=e["label"], duration=e.get("duration", 0.0))
        for e in st.session_state.timeline
    ]
    st.session_state.result = run_replay(
        scenario, timeline=timeline, automation=automation,
        target_speed_kmh=tgt_kmh, time_gap=gap, decimate=2,
    )
    # A new nonce every run guarantees the embedded 3D component is a fresh
    # iframe, so playback always restarts (fixes "buttons dummy / frozen" — #4).
    st.session_state.run_nonce += 1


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
    ev_label = st.selectbox("Event", list(EVENTS.keys()), label_visibility="collapsed")
    supports_duration = EVENTS[ev_label][2]
    ec = st.columns(2)
    ev_time = ec[0].number_input("At (s)", 0.0, 120.0, 3.0, 0.5)
    ev_dur = ec[1].number_input(
        "Duration (s, 0=stays)", 0.0, 60.0, 0.0, 0.5,
        disabled=not supports_duration,
        help="After this many seconds the effect is automatically recovered "
             "(rain clears, sensor recovers, driver attentive…).",
    )
    if st.button("➕ Add event", use_container_width=True):
        action, params, _ = EVENTS[ev_label]
        st.session_state.timeline.append({
            "time": float(ev_time), "label": ev_label, "action": action,
            "params": dict(params), "duration": float(ev_dur) if supports_duration else 0.0,
        })

    if st.session_state.timeline:
        for i, e in enumerate(sorted(st.session_state.timeline, key=lambda x: x["time"])):
            row = st.columns([5, 1])
            dur = f" → +{e['duration']:.0f}s" if e.get("duration") else ""
            row[0].write(f"`{e['time']:.1f}s`{dur} — {e['label']}")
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
meta = {"scenario_name": res.scenario_name, "scenario_id": res.scenario_id, "result": res.result}
components.html(
    build_scene_html(res.frames, res.road, meta, markers=res.markers, height=640,
                     nonce=st.session_state.run_nonce),
    height=660, scrolling=False,
)

# Run summary + event log + fault log below the 3D view.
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
    tab_log, tab_fault = st.tabs(["Event log", "Fault log"])
    with tab_log:
        if res.events:
            log = "\n".join(f"{e['t']:>5.1f}  {e['msg']}" for e in res.events[-30:])
            st.code(log, language=None)
        else:
            st.caption("No events recorded.")
    with tab_fault:
        if res.fault_log:
            st.table([
                {"Code": f["code"], "Event": f["event"], "At (s)": f["t"],
                 "Recovered (s)": f["recovered_t"] if f["recovered_t"] is not None else "—",
                 "Details": f["details"]}
                for f in res.fault_log
            ])
            st.download_button(
                "⬇ Download fault report (JSON)",
                data=json.dumps({"scenario": res.scenario_id, "result": res.result,
                                 "faults": res.fault_log}, indent=2),
                file_name=f"fault_report_{res.scenario_id}.json", mime="application/json",
            )
        else:
            st.caption("No faults/events scheduled. Add events (with an optional "
                       "duration) in the sidebar to log fault codes here.")

st.caption(
    "Tip: schedule several events at the same time (e.g. *Heavy rain* + *Camera "
    "blocked* + *Driver ignores* at 4s) to simulate compound situations together, "
    "give persistent events a **duration** to auto-recover, then press **Run "
    "simulation**. In the 3D view: play/pause, **Loop**, scrub, camera "
    "(Chase / Top / Cockpit), speed, and **🔊 Sound** for event tones."
)
