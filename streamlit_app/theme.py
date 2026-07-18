"""Theme, colours and small HTML helpers for the Streamlit ADAS dashboard.

Mirrors the automotive palette used by the React frontend (``frontend/src/
theme.ts``) so the two UIs look like the same product. Colour is never the only
signal — every badge carries a text label (accessibility, spec section 15).
"""

from __future__ import annotations

# Automotive dashboard palette (matches the project banner / React theme).
COLORS = {
    "bg": "#070d17",
    "panel": "#0d1522",
    "panel2": "#111c2e",
    "edge": "#1e2c42",
    "accent": "#2f9bff",   # active automation (blue)
    "safe": "#39d98a",     # available / safe (green)
    "caution": "#f5c451",  # caution (amber)
    "prepare": "#ff9f43",  # takeover preparation (orange)
    "danger": "#ff5a5f",   # critical / emergency (red)
    "muted": "#7b8aa3",    # unavailable (grey)
    "text": "#dbe6f5",
}


def driving_mode_badge(mode: str) -> tuple[str, str]:
    return {
        "manual": (COLORS["muted"], "MANUAL"),
        "adas_assist": (COLORS["safe"], "ADAS ASSIST"),
        "l2_supervised": (COLORS["accent"], "L2 SUPERVISED"),
        "l3_conditional": (COLORS["accent"], "L3 ACTIVE"),
        "takeover_requested": (COLORS["prepare"], "TAKEOVER REQUESTED"),
        "minimum_risk_manoeuvre": (COLORS["danger"], "MIN-RISK MANOEUVRE"),
        "emergency_intervention": (COLORS["danger"], "EMERGENCY"),
        "system_unavailable": (COLORS["muted"], "SYSTEM UNAVAILABLE"),
        "sensor_degraded": (COLORS["caution"], "SENSOR DEGRADED"),
    }.get(mode, (COLORS["muted"], mode.upper()))


def odd_badge(state: str) -> tuple[str, str]:
    return {
        "available": (COLORS["safe"], "AVAILABLE"),
        "approaching_boundary": (COLORS["caution"], "APPROACHING BOUNDARY"),
        "degraded": (COLORS["prepare"], "DEGRADED"),
        "unavailable": (COLORS["danger"], "UNAVAILABLE"),
        "exited": (COLORS["danger"], "EXITED"),
    }.get(state, (COLORS["muted"], state.upper()))


def driver_badge(state: str) -> tuple[str, str]:
    return {
        "attentive": (COLORS["safe"], "ATTENTIVE"),
        "distracted": (COLORS["caution"], "DISTRACTED"),
        "drowsy": (COLORS["prepare"], "DROWSY"),
        "hands_off": (COLORS["caution"], "HANDS OFF"),
        "unavailable": (COLORS["danger"], "UNAVAILABLE"),
    }.get(state, (COLORS["muted"], state.upper()))


def health_color(health: str) -> str:
    return {
        "ok": COLORS["safe"],
        "degraded": COLORS["caution"],
        "blocked": COLORS["prepare"],
        "failed": COLORS["danger"],
    }.get(health, COLORS["muted"])


def level_color(level: str) -> str:
    return {
        "critical": COLORS["danger"],
        "warning": COLORS["prepare"],
        "caution": COLORS["caution"],
    }.get(level, COLORS["accent"])


def object_color(otype: str) -> str:
    return {
        "pedestrian": COLORS["caution"],
        "bicycle": COLORS["caution"],
        "animal": COLORS["caution"],
        "emergency_vehicle": COLORS["danger"],
        "motorcycle": "#c792ea",
        "auto_rickshaw": "#c792ea",
        "truck": "#8fb0d9",
        "bus": "#8fb0d9",
        "static_obstacle": COLORS["prepare"],
    }.get(otype, "#5b7fb0")


def kmh(ms: float) -> int:
    return round(ms * 3.6)


def badge_html(color: str, label: str) -> str:
    return (
        f'<span style="color:{color};border:1px solid {color}66;'
        f'background:{color}1a;border-radius:999px;padding:2px 10px;'
        f'font-size:11px;font-weight:700;white-space:nowrap;">{label}</span>'
    )


# Global CSS injected once to recreate the dark automotive look inside Streamlit.
GLOBAL_CSS = f"""
<style>
:root {{ color-scheme: dark; }}
.stApp {{
  background: radial-gradient(1200px 800px at 60% -10%, #14243c 0%, #070c14 60%);
  color: {COLORS['text']};
}}
section.main > div {{ padding-top: 0.5rem; }}
#MainMenu, footer {{ visibility: hidden; }}

.adas-card {{
  background: {COLORS['panel']}cc;
  border: 1px solid {COLORS['edge']};
  border-radius: 10px;
  padding: 12px 14px;
  margin-bottom: 12px;
}}
.adas-title {{
  font-size: 11px; text-transform: uppercase; letter-spacing: 1px;
  color: {COLORS['muted']}; font-weight: 700; margin-bottom: 8px;
}}
.adas-row {{
  display:flex; justify-content:space-between; font-size:13px; padding:2px 0;
}}
.adas-row .k {{ color: {COLORS['muted']}; }}
.adas-row .v {{ font-family: ui-monospace, Menlo, monospace; color:#eaf1fb; }}
.adas-topbar {{
  display:flex; align-items:center; gap:14px;
  background:{COLORS['panel']}b3; border:1px solid {COLORS['edge']};
  border-radius:10px; padding:8px 14px; margin-bottom:10px;
}}
.adas-brand {{ font-weight:800; letter-spacing:0.5px; }}
.adas-brand .l3 {{ color: {COLORS['accent']}; }}
.adas-hud {{
  font-family: ui-monospace, Menlo, monospace; font-weight:800;
}}
.adas-log {{
  font-family: ui-monospace, Menlo, monospace; font-size:11px;
  max-height:150px; overflow-y:auto;
}}
/* Compact Streamlit widgets to fit the dense dashboard. */
div[data-testid="stMetric"] {{
  background:{COLORS['panel']}99; border:1px solid {COLORS['edge']};
  border-radius:8px; padding:6px 10px;
}}
.stButton > button {{
  background:{COLORS['panel2']}; color:{COLORS['text']};
  border:1px solid {COLORS['edge']}; border-radius:8px;
  font-size:13px; padding:4px 8px; width:100%;
}}
.stButton > button:hover {{ border-color:{COLORS['accent']}; color:{COLORS['accent']}; }}
.adas-takeover {{
  border:1px solid {COLORS['prepare']}; border-radius:12px; padding:12px;
  background:#160f08ee; text-align:center;
}}
.adas-takeover.crit {{ border-color:{COLORS['danger']}; background:#160d10ee; }}
</style>
"""
