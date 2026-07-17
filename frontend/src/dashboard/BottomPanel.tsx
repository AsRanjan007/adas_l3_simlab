// Bottom panel: event log / timeline, live metrics and the telemetry chart.

import { useStore } from '../stores/useStore'
import { Card } from '../components/ui'
import { COLORS, levelColor } from '../theme'
import TelemetryChart from '../charts/TelemetryChart'

export default function BottomPanel() {
  const s = useStore((st) => st.state)
  const events = useStore((st) => st.events)
  const m = s?.metrics

  return (
    <div className="grid grid-cols-1 lg:grid-cols-3 gap-3 h-full">
      <Card title="Event Log / Timeline" className="overflow-hidden flex flex-col">
        <div className="flex-1 overflow-y-auto text-[11px] font-mono space-y-0.5">
          {events.slice().reverse().map((e, i) => (
            <div key={i} className="flex gap-2">
              <span className="text-muted tabular-nums">{e.t.toFixed(1)}</span>
              <span style={{ color: levelColor(e.level) }}>{e.message}</span>
            </div>
          ))}
          {!events.length && <div className="text-muted">No events yet.</div>}
        </div>
      </Card>

      <Card title="Metrics" className="overflow-y-auto">
        <div className="grid grid-cols-2 gap-x-4 text-sm">
          <Metric k="Collisions" v={m?.collisions ?? 0} danger={(m?.collisions ?? 0) > 0} />
          <Metric k="Near misses" v={m?.near_misses ?? 0} />
          <Metric k="Min TTC" v={m?.min_ttc != null ? `${m.min_ttc.toFixed(2)} s` : '—'} />
          <Metric k="Min gap" v={m?.min_obstacle_distance != null ? `${m.min_obstacle_distance.toFixed(1)} m` : '—'} />
          <Metric k="Lane departures" v={m?.lane_departures ?? 0} />
          <Metric k="Lane err" v={`${(m?.lane_center_error ?? 0).toFixed(2)} m`} />
          <Metric k="Harsh brake" v={m?.harsh_braking_events ?? 0} />
          <Metric k="Harsh steer" v={m?.harsh_steering_events ?? 0} />
          <Metric k="Max decel" v={`${(m?.max_deceleration ?? 0).toFixed(1)}`} />
          <Metric k="Max jerk" v={`${(m?.max_jerk ?? 0).toFixed(1)}`} />
          <Metric k="Takeover resp" v={m?.takeover_response_time != null ? `${m.takeover_response_time.toFixed(1)} s` : '—'} />
          <Metric k="MRM done" v={m?.mrm_completed ? 'yes' : 'no'} />
        </div>
        <div className="mt-2 text-[11px]">
          Result:{' '}
          <span style={{ color: s?.scenario_result === 'pass' ? COLORS.safe : s?.scenario_result === 'fail' ? COLORS.danger : COLORS.muted }}>
            {(s?.scenario_result ?? 'running').toUpperCase()}
          </span>
        </div>
      </Card>

      <Card title="Speed vs Target (km/h)" className="overflow-hidden">
        <div className="h-[120px]"><TelemetryChart /></div>
      </Card>
    </div>
  )
}

function Metric({ k, v, danger }: { k: string; v: string | number; danger?: boolean }) {
  return (
    <div className="flex items-center justify-between py-0.5">
      <span className="text-muted text-[12px]">{k}</span>
      <span className="font-mono" style={danger ? { color: COLORS.danger } : undefined}>{v}</span>
    </div>
  )
}
