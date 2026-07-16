// Central mapping of domain states -> automotive colours + human labels.
// Colour is never the only signal (accessibility, spec section 15): every
// helper returns a text label alongside the colour.

export const COLORS = {
  panel: '#0d1522',
  accent: '#2f9bff',
  safe: '#39d98a',
  caution: '#f5c451',
  prepare: '#ff9f43',
  danger: '#ff5a5f',
  muted: '#7b8aa3',
  edge: '#1e2c42',
  text: '#dbe6f5',
}

export interface Badge { color: string; label: string }

export function drivingModeBadge(mode: string): Badge {
  switch (mode) {
    case 'manual': return { color: COLORS.muted, label: 'MANUAL' }
    case 'adas_assist': return { color: COLORS.safe, label: 'ADAS ASSIST' }
    case 'l2_supervised': return { color: COLORS.accent, label: 'L2 SUPERVISED' }
    case 'l3_conditional': return { color: COLORS.accent, label: 'L3 ACTIVE' }
    case 'takeover_requested': return { color: COLORS.prepare, label: 'TAKEOVER REQUESTED' }
    case 'minimum_risk_manoeuvre': return { color: COLORS.danger, label: 'MIN-RISK MANOEUVRE' }
    case 'emergency_intervention': return { color: COLORS.danger, label: 'EMERGENCY' }
    case 'system_unavailable': return { color: COLORS.muted, label: 'SYSTEM UNAVAILABLE' }
    case 'sensor_degraded': return { color: COLORS.caution, label: 'SENSOR DEGRADED' }
    default: return { color: COLORS.muted, label: mode.toUpperCase() }
  }
}

export function oddBadge(state: string): Badge {
  switch (state) {
    case 'available': return { color: COLORS.safe, label: 'AVAILABLE' }
    case 'approaching_boundary': return { color: COLORS.caution, label: 'APPROACHING BOUNDARY' }
    case 'degraded': return { color: COLORS.prepare, label: 'DEGRADED' }
    case 'unavailable': return { color: COLORS.danger, label: 'UNAVAILABLE' }
    case 'exited': return { color: COLORS.danger, label: 'EXITED' }
    default: return { color: COLORS.muted, label: state.toUpperCase() }
  }
}

export function driverBadge(state: string): Badge {
  switch (state) {
    case 'attentive': return { color: COLORS.safe, label: 'ATTENTIVE' }
    case 'distracted': return { color: COLORS.caution, label: 'DISTRACTED' }
    case 'drowsy': return { color: COLORS.prepare, label: 'DROWSY' }
    case 'hands_off': return { color: COLORS.caution, label: 'HANDS OFF' }
    case 'unavailable': return { color: COLORS.danger, label: 'UNAVAILABLE' }
    default: return { color: COLORS.muted, label: state.toUpperCase() }
  }
}

export function healthColor(health: string): string {
  switch (health) {
    case 'ok': return COLORS.safe
    case 'degraded': return COLORS.caution
    case 'blocked': return COLORS.prepare
    case 'failed': return COLORS.danger
    default: return COLORS.muted
  }
}

export function levelColor(level: string): string {
  switch (level) {
    case 'critical': return COLORS.danger
    case 'warning': return COLORS.prepare
    case 'caution': return COLORS.caution
    default: return COLORS.accent
  }
}

export function objectColor(type: string): string {
  switch (type) {
    case 'pedestrian': case 'bicycle': case 'animal': return COLORS.caution
    case 'emergency_vehicle': return COLORS.danger
    case 'motorcycle': case 'auto_rickshaw': return '#c792ea'
    case 'truck': case 'bus': return '#8fb0d9'
    case 'static_obstacle': return COLORS.prepare
    default: return '#5b7fb0'
  }
}

export const kmh = (ms: number) => Math.round(ms * 3.6)
