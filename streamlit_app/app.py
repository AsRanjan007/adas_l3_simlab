"""ADAS L3+ Simulator — Streamlit dashboard.

A second front-end for the simulator that reproduces the dark automotive UI/UX
of the project banner and exposes ALL simulator functionality (scenarios,
transport controls, automation, lane change, takeover, fault injection, event
triggers, ACC set-points) while driving the real backend engine in-process.

Run:  streamlit run streamlit_app/app.py
"""

from __future__ import annotations

import time

import pandas as pd
import streamlit as st

from engine_service import get_service
from panels import (
    automation_card,
    driver_card,
    event_log_html,
    odd_card,
    safety_card,
    sensor_card,
    takeover_html,
    vehicle_card,
)
from render import birdseye_figure
from theme import COLORS, GLOBAL_CSS, badge_html, driving_mode_badge, kmh, odd_badge

st.set_page_config(page_title="ADAS L3+ Simulator", page_icon="🚗", layout="wide")
st.markdown(GLOBAL_CSS, unsafe_allow_html=True)

svc = get_service()

# Persisted UI toggles.
if "playing" not in st.session_state:
    st.session_state.playing = False
if "speed" not in st.session_state:
    st.session_state.speed = 1.0


def _fmt_time(t: float) -> str:
    return f"{int(t // 60):02d}:{int(t % 60):02d}"


# ----------------------------------------------------------------- top bar
state = svc.last_state
mode_color, mode_label = driving_mode_badge(state.driving_mode.value)
odd_color, odd_label = odd_badge(state.odd.state.value)

tb = st.columns([2.2, 3.2, 2.0, 1.4, 2.2])
with tb[0]:
    st.markdown(
        '<div class="adas-brand" style="font-size:18px">ADAS <span class="l3">L3+</span> '
        'SIMULATOR</div><div style="font-size:10px;color:#7b8aa3">Simulate · Validate · Trust</div>',
        unsafe_allow_html=True,
    )
with tb[1]:
    st.markdown(
        f'<div style="font-size:12px;color:{COLORS["muted"]}">Scenario</div>'
        f'<div style="font-weight:600">{state.scenario_name or "—"}</div>',
        unsafe_allow_html=True,
    )
with tb[2]:
    st.markdown(
        f'<div style="font-size:11px;color:{COLORS["muted"]}">Automation &nbsp; ODD</div>'
        f'{badge_html(mode_color, mode_label)} &nbsp; {badge_html(odd_color, odd_label)}',
        unsafe_allow_html=True,
    )
with tb[3]:
    st.markdown(
        f'<div style="font-size:11px;color:{COLORS["muted"]}">Sim time</div>'
        f'<div class="adas-hud" style="font-size:18px">⏱ {_fmt_time(state.sim_time)}</div>',
        unsafe_allow_html=True,
    )
with tb[4]:
    c = st.columns(5)
    if c[0].button("▶", help="Start / Resume"):
        (svc.resume if svc.status == "paused" else svc.start)()
        st.session_state.playing = True
    if c[1].button("⏸", help="Pause"):
        svc.pause(); st.session_state.playing = False
    if c[2].button("⏭", help="Step one frame"):
        svc.step(1); st.session_state.playing = False
    if c[3].button("⟲", help="Reset"):
        svc.reset(); st.session_state.playing = False
    if c[4].button("⏹", help="Stop"):
        svc.stop(); st.session_state.playing = False

st.markdown(f'<hr style="border-color:{COLORS["edge"]};margin:4px 0">', unsafe_allow_html=True)

# ------------------------------------------------------- three-column body
left, center, right = st.columns([2.3, 5.4, 2.5])

# ---- LEFT: scenario, controls, faults, events ----
with left:
    st.markdown('<div class="adas-title">Scenario & Controls</div>', unsafe_allow_html=True)
    scenarios = svc.scenario_list()
    ids = [s["id"] for s in scenarios]
    names = {s["id"]: s["name"] for s in scenarios}
    current = state.scenario_id if state.scenario_id in ids else ids[0]
    chosen = st.selectbox("Select scenario", ids, index=ids.index(current),
                          format_func=lambda i: names[i], label_visibility="collapsed")
    if chosen != state.scenario_id:
        svc.load_scenario(chosen)
        st.session_state.playing = False
        st.rerun()

    ac = st.columns(2)
    if ac[0].button("Activate L3"):
        svc.set_automation("l3_conditional")
    if ac[1].button("Activate L2"):
        svc.set_automation("l2_supervised")
    lc = st.columns(2)
    if lc[0].button("◀ Lane Left"):
        svc.lane_change("left")
    if lc[1].button("Lane Right ▶"):
        svc.lane_change("right")
    if st.button("Acknowledge Takeover", key="ack"):
        svc.acknowledge()

    st.markdown('<div class="adas-title" style="margin-top:8px">ACC Set-points</div>', unsafe_allow_html=True)
    tgt = st.slider("Target speed (km/h)", 0, 130, kmh(svc.engine.target_speed))
    svc.set_target_speed(tgt / 3.6)
    gap = st.slider("Time gap (s)", 1.0, 3.0, float(svc.engine.time_gap), 0.1)
    svc.set_time_gap(gap)

    st.markdown('<div class="adas-title" style="margin-top:8px">Fault Injection</div>', unsafe_allow_html=True)
    f1 = st.columns(2)
    if f1[0].button("Camera Blocked"):
        svc.inject_fault("camera", "blocked")
    if f1[1].button("Radar Failure"):
        svc.inject_fault("radar", "failed")
    f2 = st.columns(2)
    if f2[0].button("LiDAR Degraded"):
        svc.inject_fault("lidar", "degraded")
    if f2[1].button("Localization Fail"):
        svc.inject_fault("gnss", "failed")
    if st.button("Clear All Faults"):
        svc.clear_faults()

    st.markdown('<div class="adas-title" style="margin-top:8px">Event Triggers</div>', unsafe_allow_html=True)
    e1 = st.columns(2)
    if e1[0].button("Cut-in"):
        svc.event("cut_in", {"gap": 16, "delta_v": 6})
    if e1[1].button("Pedestrian"):
        svc.event("pedestrian_cross", {"distance": 30})
    e2 = st.columns(2)
    if e2[0].button("Ambulance"):
        svc.event("emergency_vehicle", {})
    if e2[1].button("Heavy Rain"):
        svc.event("set_weather", {"weather": "heavy_rain"})
    e3 = st.columns(2)
    if e3[0].button("Fog"):
        svc.event("set_weather", {"weather": "fog"})
    if e3[1].button("Lose Markings"):
        svc.event("lose_lane_markings", {})
    e4 = st.columns(2)
    if e4[0].button("ODD Exit"):
        svc.event("odd_exit", {})
    if e4[1].button("Driver Ignore"):
        svc.event("driver_ignore", {})

# ---- CENTER: bird's-eye view + HUD + speed control ----
with center:
    hud = st.columns([1, 2, 1])
    with hud[1]:
        st.markdown(
            f'<div style="text-align:center"><span class="adas-hud" style="font-size:34px">'
            f'{kmh(state.ego.velocity)}</span> <span style="color:{COLORS["muted"]}">km/h</span></div>',
            unsafe_allow_html=True,
        )
    st.pyplot(birdseye_figure(state), clear_figure=True, use_container_width=True)

    sp = st.columns([1, 3, 2])
    with sp[0]:
        st.markdown(f'<div style="font-size:11px;color:{COLORS["muted"]};padding-top:8px">Sim speed</div>',
                    unsafe_allow_html=True)
    with sp[1]:
        st.session_state.speed = st.select_slider(
            "Sim speed", options=[0.25, 0.5, 1.0, 2.0, 4.0],
            value=st.session_state.speed, label_visibility="collapsed")
    with sp[2]:
        st.markdown(
            f'<div style="font-size:11px;color:{COLORS["muted"]};padding-top:6px">'
            f'Status: <b style="color:{mode_color}">{svc.status.upper()}</b> · '
            f'Result: {state.scenario_result.value.upper()}</div>',
            unsafe_allow_html=True,
        )

    # Bottom row: metrics + speed chart.
    bcols = st.columns([2, 3])
    with bcols[0]:
        m = state.metrics
        st.markdown('<div class="adas-title">Metrics</div>', unsafe_allow_html=True)
        mc = st.columns(3)
        mc[0].metric("Collisions", m.collisions)
        mc[1].metric("Near miss", m.near_misses)
        mc[2].metric("Min TTC", f"{m.min_ttc:.2f}" if m.min_ttc is not None else "—")
        mc2 = st.columns(3)
        mc2[0].metric("Lane dep.", m.lane_departures)
        mc2[1].metric("Harsh brake", m.harsh_braking_events)
        mc2[2].metric("Max jerk", f"{m.max_jerk:.1f}")
    with bcols[1]:
        st.markdown('<div class="adas-title">Speed vs Target (km/h)</div>', unsafe_allow_html=True)
        hist = st.session_state.setdefault("hist", [])
        hist.append({"t": round(state.sim_time, 1),
                     "Speed": kmh(state.ego.velocity),
                     "Target": kmh(state.planner.target_speed)})
        st.session_state.hist = hist[-200:]
        df = pd.DataFrame(st.session_state.hist).set_index("t")
        st.line_chart(df, height=170, color=[COLORS["safe"], COLORS["accent"]])

# ---- RIGHT: telemetry stack + takeover ----
with right:
    tk = takeover_html(state)
    if tk:
        st.markdown(tk, unsafe_allow_html=True)
    st.markdown(vehicle_card(state), unsafe_allow_html=True)
    st.markdown(automation_card(state), unsafe_allow_html=True)
    st.markdown(odd_card(state), unsafe_allow_html=True)
    st.markdown(driver_card(state), unsafe_allow_html=True)
    st.markdown(sensor_card(state), unsafe_allow_html=True)
    st.markdown(safety_card(state), unsafe_allow_html=True)

# ---- Bottom: event log across full width ----
st.markdown(event_log_html(svc.events), unsafe_allow_html=True)
st.caption("Software simulation — not for controlling a real vehicle. No certification claimed.")

# ------------------------------------------------------- animation loop
# When playing, advance a few frames then rerun. The number of frames per rerun
# scales with the chosen sim speed so faster factors cover more sim time.
if st.session_state.playing and svc.running:
    frames = max(1, int(round(st.session_state.speed * 2)))
    svc.step(frames)
    time.sleep(0.08)
    st.rerun()
elif st.session_state.playing and not svc.running:
    # Engine finished/stopped on its own.
    st.session_state.playing = False
