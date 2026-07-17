// Right panel: live vehicle, automation, ODD, driver-monitoring, sensor-health,
// planner and safety-supervisor telemetry (spec section 23).

import { useStore } from '../stores/useStore'
import { Badge, Bar, Card, Dot, Row } from '../components/ui'
import {
  COLORS, driverBadge, drivingModeBadge, healthColor, kmh, oddBadge,
} from '../theme'

export default function RightPanel() {
  const s = useStore((st) => st.state)
  if (!s) return <div className="text-muted text-sm p-4">Waiting for telemetry…</div>

  const mode = drivingModeBadge(s.driving_mode)
  const odd = oddBadge(s.odd.state)
  const driver = driverBadge(s.driver.state)

  return (
    <div className="flex flex-col gap-3 h-full overflow-y-auto pl-1">
      <Card title="Vehicle Status">
        <Row k="Speed" v={`${kmh(s.ego.velocity)} km/h`} />
        <Row k="Target speed" v={`${kmh(s.planner.target_speed)} km/h`} />
        <Row k="ACC gap" v={`${s.planner.time_gap.toFixed(1)} s`} />
        <Row k="Lead distance" v={s.planner.lead_distance != null ? `${s.planner.lead_distance.toFixed(0)} m` : '—'} />
        <Row k="Steering" v={`${(s.ego.steering_angle * 57.3).toFixed(1)}°`} />
        <Row k="Acceleration" v={`${s.ego.acceleration.toFixed(2)} m/s²`} />
        <Row k="Brake" v={`${(s.control.brake * 100).toFixed(0)}%`} color={s.control.emergency_brake ? COLORS.danger : undefined} />
        <Row k="Lane" v={`${s.lane.current_lane + 1} / ${s.lane.num_lanes}`} />
      </Card>

      <Card title="Automation & Planner">
        <div className="flex items-center justify-between mb-1">
          <span className="k text-muted text-sm">Mode</span>
          <Badge {...mode} />
        </div>
        <Row k="Behaviour" v={s.planner.behaviour.replace(/_/g, ' ')} />
        <Row k="Planner cost" v={s.planner.selected_cost.toFixed(2)} />
        <Row k="Planner valid" v={s.planner.valid ? 'yes' : 'no'} color={s.planner.valid ? COLORS.safe : COLORS.danger} />
      </Card>

      <Card title="ODD Status">
        <div className="flex items-center justify-between mb-1">
          <span className="k text-muted text-sm">State</span>
          <Badge {...odd} />
        </div>
        <Row k="Road type" v={s.odd.road_type} />
        <Row k="Weather" v={s.odd.weather} />
        <Row k="Lighting" v={s.odd.lighting} />
        <Row k="Localization" v={`${(s.odd.localization_confidence * 100).toFixed(0)}%`} />
        <Row k="Marking quality" v={`${(s.odd.lane_marking_quality * 100).toFixed(0)}%`} />
        {s.odd.reasons[0] && <div className="text-[11px] text-muted mt-1 leading-snug">↳ {s.odd.reasons[0]}</div>}
      </Card>

      <Card title="Driver Monitoring">
        <div className="flex items-center justify-between mb-1">
          <span className="k text-muted text-sm">Driver</span>
          <Badge {...driver} />
        </div>
        <Row k="Eyes on road" v={s.driver.eyes_on_road ? 'yes' : 'no'} color={s.driver.eyes_on_road ? COLORS.safe : COLORS.caution} />
        <Row k="Hands on wheel" v={s.driver.hands_on_wheel ? 'yes' : 'no'} color={s.driver.hands_on_wheel ? COLORS.safe : COLORS.caution} />
        <div className="mt-1 text-[11px] text-muted">Availability</div>
        <Bar value={s.driver.availability} color={s.driver.availability > 0.5 ? COLORS.safe : COLORS.prepare} />
      </Card>

      <Card title="Sensor Health">
        {s.sensors.map((sen) => (
          <div key={sen.sensor_type} className="row">
            <span className="k"><Dot color={healthColor(sen.health)} />{sen.sensor_type.replace(/_/g, ' ')}</span>
            <span className="v" style={{ color: healthColor(sen.health) }}>
              {sen.health}{sen.detections ? ` · ${sen.detections}` : ''}
            </span>
          </div>
        ))}
      </Card>

      <Card title="Safety Supervisor">
        <Row k="Min TTC" v={s.metrics.min_ttc != null ? `${s.metrics.min_ttc.toFixed(2)} s` : '—'}
          color={s.metrics.min_ttc != null && s.metrics.min_ttc < 1.5 ? COLORS.danger : COLORS.safe} />
        <Row k="Emergency brake" v={s.control.emergency_brake ? 'ACTIVE' : 'off'}
          color={s.control.emergency_brake ? COLORS.danger : COLORS.safe} />
        <Row k="Safety override" v={s.control.overridden_by_safety ? 'yes' : 'no'}
          color={s.control.overridden_by_safety ? COLORS.caution : COLORS.safe} />
        {s.mrm.active && (
          <div className="mt-1 text-[11px]" style={{ color: COLORS.prepare }}>
            MRM: {s.mrm.strategy?.replace(/_/g, ' ')}
          </div>
        )}
      </Card>
    </div>
  )
}
