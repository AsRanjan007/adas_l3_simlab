// Top bar: branding, scenario name, sim status, automation level, ODD state,
// sim time and the transport controls (start / pause / step / reset / stop).

import { api } from '../services/api'
import { useStore } from '../stores/useStore'
import { drivingModeBadge, oddBadge } from '../theme'
import { Badge } from '../components/ui'

function fmtTime(t: number): string {
  const m = Math.floor(t / 60)
  const s = Math.floor(t % 60)
  return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`
}

export default function TopBar() {
  const state = useStore((s) => s.state)
  const connected = useStore((s) => s.connected)
  const status = state?.status ?? 'idle'
  const mode = drivingModeBadge(state?.driving_mode ?? 'manual')
  const odd = oddBadge(state?.odd.state ?? 'available')

  return (
    <header className="flex items-center gap-4 px-4 h-14 border-b border-edge bg-panel/70 backdrop-blur">
      <div className="flex items-center gap-2 shrink-0">
        <div className="w-8 h-8 rounded-md bg-gradient-to-br from-accent to-safe grid place-items-center text-panel font-bold">A</div>
        <div className="leading-tight">
          <div className="text-sm font-bold tracking-wide">ADAS <span className="text-accent">L3+</span> SIMULATOR</div>
          <div className="text-[10px] text-muted -mt-0.5">Simulate · Validate · Trust</div>
        </div>
      </div>

      <div className="h-6 w-px bg-edge" />

      <div className="text-sm">
        <span className="text-muted mr-1">Scenario:</span>
        <span className="font-medium">{state?.scenario_name ?? '—'}</span>
      </div>

      <div className="flex items-center gap-2 ml-auto">
        <div className="text-[11px] text-muted">Automation</div>
        <Badge {...mode} />
        <div className="text-[11px] text-muted ml-2">ODD</div>
        <Badge {...odd} />
        <div className="h-6 w-px bg-edge mx-1" />
        <div className="font-mono text-sm tabular-nums">⏱ {fmtTime(state?.sim_time ?? 0)}</div>
        <div className="flex items-center gap-1 ml-2">
          <button className="btn btn-accent" title="Start / Resume"
            onClick={() => (status === 'paused' ? api.resume() : api.start())}>▶</button>
          <button className="btn" title="Pause" onClick={() => api.pause()}>⏸</button>
          <button className="btn" title="Step one frame" onClick={() => api.step()}>⏭</button>
          <button className="btn" title="Reset" onClick={() => api.reset()}>⟲</button>
          <button className="btn btn-danger" title="Stop" onClick={() => api.stop()}>⏹</button>
        </div>
        <div className="flex items-center gap-1 ml-2 text-[11px]" title="Backend connection">
          <span className="w-2 h-2 rounded-full" style={{ background: connected ? '#39d98a' : '#ff5a5f' }} />
          {connected ? 'LIVE' : 'OFFLINE'}
        </div>
      </div>
    </header>
  )
}
