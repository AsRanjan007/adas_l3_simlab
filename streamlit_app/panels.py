"""HTML builders for the styled dashboard panels.

Each function returns an HTML string rendered via ``st.markdown(..., unsafe_
allow_html=True)`` so the panels match the dark automotive look of the banner /
React frontend rather than default Streamlit widgets.
"""

from __future__ import annotations

from theme import (
    COLORS,
    badge_html,
    driver_badge,
    driving_mode_badge,
    health_color,
    kmh,
    level_color,
    odd_badge,
)


def _card(title: str, rows_html: str, extra: str = "") -> str:
    return (
        f'<div class="adas-card"><div class="adas-title">{title}</div>'
        f'{rows_html}{extra}</div>'
    )


def _row(k: str, v: str, color: str | None = None) -> str:
    style = f'style="color:{color}"' if color else ""
    return f'<div class="adas-row"><span class="k">{k}</span><span class="v" {style}>{v}</span></div>'


def vehicle_card(s) -> str:
    rows = "".join([
        _row("Speed", f"{kmh(s.ego.velocity)} km/h"),
        _row("Target speed", f"{kmh(s.planner.target_speed)} km/h"),
        _row("ACC gap", f"{s.planner.time_gap:.1f} s"),
        _row("Lead distance", f"{s.planner.lead_distance:.0f} m" if s.planner.lead_distance is not None else "—"),
        _row("Steering", f"{s.ego.steering_angle * 57.3:.1f}°"),
        _row("Acceleration", f"{s.ego.acceleration:.2f} m/s²"),
        _row("Brake", f"{s.control.brake * 100:.0f}%", COLORS["danger"] if s.control.emergency_brake else None),
        _row("Lane", f"{s.lane.current_lane + 1} / {s.lane.num_lanes}"),
    ])
    return _card("Vehicle Status", rows)


def automation_card(s) -> str:
    color, label = driving_mode_badge(s.driving_mode.value)
    head = f'<div class="adas-row"><span class="k">Mode</span>{badge_html(color, label)}</div>'
    rows = "".join([
        _row("Level", s.automation_level.value.replace("_", " ")),
        _row("Behaviour", s.planner.behaviour.value.replace("_", " ")),
        _row("Planner cost", f"{s.planner.selected_cost:.2f}"),
        _row("Planner valid", "yes" if s.planner.valid else "no",
             COLORS["safe"] if s.planner.valid else COLORS["danger"]),
    ])
    return _card("Automation Status", head + rows)


def odd_card(s) -> str:
    color, label = odd_badge(s.odd.state.value)
    head = f'<div class="adas-row"><span class="k">State</span>{badge_html(color, label)}</div>'
    rows = "".join([
        _row("Road type", s.odd.road_type.value),
        _row("Weather", s.odd.weather.value),
        _row("Lighting", s.odd.lighting.value),
        _row("Localization", f"{s.odd.localization_confidence * 100:.0f}%"),
        _row("Marking quality", f"{s.odd.lane_marking_quality * 100:.0f}%"),
    ])
    reason = ""
    if s.odd.reasons:
        reason = f'<div style="font-size:11px;color:{COLORS["muted"]};margin-top:4px">↳ {s.odd.reasons[0]}</div>'
    return _card("ODD Status", head + rows, reason)


def driver_card(s) -> str:
    color, label = driver_badge(s.driver.state.value)
    head = f'<div class="adas-row"><span class="k">Driver</span>{badge_html(color, label)}</div>'
    rows = "".join([
        _row("Eyes on road", "yes" if s.driver.eyes_on_road else "no",
             COLORS["safe"] if s.driver.eyes_on_road else COLORS["caution"]),
        _row("Hands on wheel", "yes" if s.driver.hands_on_wheel else "no",
             COLORS["safe"] if s.driver.hands_on_wheel else COLORS["caution"]),
        _row("Availability", f"{s.driver.availability * 100:.0f}%"),
        _row("Takeover ready", f"{s.driver.takeover_readiness_s:.1f} s"),
    ])
    return _card("Driver Monitoring", head + rows)


def sensor_card(s) -> str:
    rows = ""
    for sen in s.sensors:
        col = health_color(sen.health.value)
        dot = f'<span style="display:inline-block;width:8px;height:8px;border-radius:50%;background:{col};margin-right:6px"></span>'
        det = f" · {sen.detections}" if sen.detections else ""
        rows += (
            f'<div class="adas-row"><span class="k">{dot}{sen.sensor_type.value.replace("_", " ")}</span>'
            f'<span class="v" style="color:{col}">{sen.health.value}{det}</span></div>'
        )
    return _card("Sensor Health", rows)


def safety_card(s) -> str:
    ttc = f"{s.metrics.min_ttc:.2f} s" if s.metrics.min_ttc is not None else "—"
    ttc_col = COLORS["danger"] if (s.metrics.min_ttc is not None and s.metrics.min_ttc < 1.5) else COLORS["safe"]
    rows = "".join([
        _row("Min TTC", ttc, ttc_col),
        _row("Emergency brake", "ACTIVE" if s.control.emergency_brake else "off",
             COLORS["danger"] if s.control.emergency_brake else COLORS["safe"]),
        _row("Safety override", "yes" if s.control.overridden_by_safety else "no",
             COLORS["caution"] if s.control.overridden_by_safety else COLORS["safe"]),
    ])
    extra = ""
    if s.mrm.active:
        extra = f'<div style="font-size:11px;color:{COLORS["prepare"]};margin-top:4px">MRM: {(s.mrm.strategy or "").replace("_", " ")}</div>'
    return _card("Safety Supervisor", rows, extra)


def takeover_html(s) -> str:
    tk = s.takeover
    if not tk.active:
        if s.mrm.active:
            return _card("Minimum-Risk Manoeuvre",
                         f'<div style="color:{COLORS["prepare"]};font-size:12px">'
                         f'{"Vehicle stopped" if s.mrm.completed else "In progress"}: '
                         f'{(s.mrm.reasoning or "")}</div>')
        return ""
    crit = tk.severity.value == "critical"
    color = COLORS["danger"] if crit else COLORS["prepare"]
    cues = " ".join([c for c, on in
                     [("👁 visual", tk.visual_alert), ("🔊 audio", tk.audio_alert), ("📳 haptic", tk.haptic_alert)] if on])
    return (
        f'<div class="adas-takeover {"crit" if crit else ""}">'
        f'<div style="color:{color};font-weight:800;font-size:12px;text-transform:uppercase">'
        f'⚠ Takeover {tk.state.value.replace("_", " ")}</div>'
        f'<div style="font-weight:700;margin-top:2px">{tk.reason or ""}</div>'
        f'<div style="font-size:11px;color:{COLORS["muted"]}">{tk.suggested_action or ""}</div>'
        f'<div style="font-size:40px;font-weight:800;color:{color};font-family:ui-monospace">{tk.remaining_s:.1f}</div>'
        f'<div style="font-size:10px;color:{COLORS["muted"]};text-transform:uppercase">seconds remaining</div>'
        f'<div style="font-size:10px;color:{COLORS["muted"]};margin-top:4px">{cues}</div>'
        f'</div>'
    )


def event_log_html(events) -> str:
    if not events:
        rows = f'<div style="color:{COLORS["muted"]}">No events yet.</div>'
    else:
        rows = ""
        for e in reversed(events[-40:]):
            col = level_color(e["level"])
            rows += (f'<div><span style="color:{COLORS["muted"]}">{e["t"]:.1f}</span> '
                     f'<span style="color:{col}">{e["msg"]}</span></div>')
    return _card("Event Log / Timeline", f'<div class="adas-log">{rows}</div>')
