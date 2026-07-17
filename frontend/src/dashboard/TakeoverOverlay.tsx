// Prominent takeover-request overlay with the countdown, reason, suggested
// action and an acknowledge button (spec sections 10 & 15). Multi-modal alert
// cues (visual pulse + audio/haptic labels) are surfaced textually too.

import { api } from '../services/api'
import { useStore } from '../stores/useStore'
import { COLORS } from '../theme'

export default function TakeoverOverlay() {
  const s = useStore((st) => st.state)
  const tk = s?.takeover
  if (!tk || !tk.active) {
    if (s?.mrm.active) return <MRMBanner />
    return null
  }

  const critical = tk.severity === 'critical'
  const color = critical ? COLORS.danger : COLORS.prepare
  const pct = Math.max(0, Math.min(1, tk.remaining_s / (tk.total_s || 10)))

  return (
    <div className="absolute top-4 left-1/2 -translate-x-1/2 z-20 w-[340px]">
      <div className="rounded-xl border p-4 shadow-2xl animate-pulse"
        style={{ borderColor: color, background: '#160d10ee', boxShadow: `0 0 40px ${color}55` }}>
        <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider" style={{ color }}>
          ⚠ Takeover {tk.state.replace(/_/g, ' ')}
        </div>
        <div className="text-lg font-bold mt-1">{tk.reason}</div>
        <div className="text-xs text-muted">{tk.suggested_action}</div>
        <div className="text-center my-2">
          <div className="text-5xl font-mono font-bold tabular-nums" style={{ color }}>
            {tk.remaining_s.toFixed(1)}
          </div>
          <div className="text-[10px] text-muted uppercase">seconds remaining</div>
        </div>
        <div className="w-full h-2 bg-edge rounded-full overflow-hidden">
          <div className="h-full rounded-full" style={{ width: `${pct * 100}%`, background: color }} />
        </div>
        <div className="flex items-center gap-2 mt-2 text-[10px] text-muted">
          {tk.visual_alert && <span>👁 visual</span>}
          {tk.audio_alert && <span>🔊 audio</span>}
          {tk.haptic_alert && <span>📳 haptic</span>}
        </div>
        <button className="btn btn-accent w-full mt-2 text-base py-2" onClick={() => api.acknowledge()}>
          Acknowledge — Take Control
        </button>
      </div>
    </div>
  )
}

function MRMBanner() {
  const s = useStore((st) => st.state)
  return (
    <div className="absolute top-4 left-1/2 -translate-x-1/2 z-20 w-[360px]">
      <div className="rounded-xl border p-3 text-center" style={{ borderColor: COLORS.prepare, background: '#160f08ee' }}>
        <div className="text-xs font-bold uppercase tracking-wider" style={{ color: COLORS.prepare }}>
          Minimum-Risk Manoeuvre {s?.mrm.completed ? '· Vehicle Stopped' : 'In Progress'}
        </div>
        <div className="text-[11px] text-muted mt-1">{s?.mrm.reasoning}</div>
      </div>
    </div>
  )
}
