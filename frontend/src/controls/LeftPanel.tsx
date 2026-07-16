// Left panel: scenario selection, ACC set-points, automation activation,
// fault injection and one-click event triggers (spec sections 16 & 23).

import { useEffect } from 'react'
import { api } from '../services/api'
import { useStore } from '../stores/useStore'
import { Card } from '../components/ui'

export default function LeftPanel() {
  const scenarios = useStore((s) => s.scenarios)
  const setScenarios = useStore((s) => s.setScenarios)
  const selected = useStore((s) => s.selectedScenario)
  const setSelected = useStore((s) => s.setSelectedScenario)
  const state = useStore((s) => s.state)

  useEffect(() => {
    api.scenarios().then((list) => {
      setScenarios(list)
      if (!selected && list.length) setSelected(state?.scenario_id ?? list[0].id)
    })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const loadScenario = async (id: string) => {
    setSelected(id)
    await api.loadScenario(id)
  }

  return (
    <div className="flex flex-col gap-3 h-full overflow-y-auto pr-1">
      <Card title="Scenario & Controls">
        <select className="select" value={selected ?? ''} onChange={(e) => loadScenario(e.target.value)}>
          {scenarios.map((s) => (
            <option key={s.id} value={s.id}>{s.name}</option>
          ))}
        </select>
        <div className="mt-2 text-[11px] text-muted min-h-[28px]">
          {scenarios.find((s) => s.id === selected)?.description}
        </div>
        <div className="grid grid-cols-2 gap-2 mt-2">
          <button className="btn btn-accent" onClick={() => api.activate('l3_conditional')}>Activate L3</button>
          <button className="btn" onClick={() => api.activate('l2_supervised')}>Activate L2</button>
          <button className="btn" onClick={() => api.laneChange('left')}>Lane ◀ Left</button>
          <button className="btn" onClick={() => api.laneChange('right')}>Lane Right ▶</button>
        </div>
      </Card>

      <Card title="ACC Set-points">
        <label className="text-[11px] text-muted">Target speed: {Math.round((state?.planner.target_speed ?? 0) * 3.6)} km/h</label>
        <input type="range" min={0} max={130} defaultValue={100} className="w-full accent-accent"
          onChange={(e) => api.targetSpeed(Number(e.target.value) / 3.6)} />
        <label className="text-[11px] text-muted">Time gap: {state?.planner.time_gap ?? 1.8}s</label>
        <input type="range" min={1} max={3} step={0.1} defaultValue={1.8} className="w-full accent-accent"
          onChange={(e) => api.timeGap(Number(e.target.value))} />
      </Card>

      <Card title="Fault Injection">
        <div className="grid grid-cols-2 gap-2">
          <button className="btn" onClick={() => api.injectFault('camera', 'blocked')}>Camera Blocked</button>
          <button className="btn" onClick={() => api.injectFault('radar', 'failed')}>Radar Failure</button>
          <button className="btn" onClick={() => api.injectFault('lidar', 'degraded')}>LiDAR Degraded</button>
          <button className="btn" onClick={() => api.injectFault('gnss', 'failed')}>Localization Fail</button>
          <button className="btn col-span-2" onClick={() => api.clearFaults()}>Clear All Faults</button>
        </div>
      </Card>

      <Card title="Event Triggers">
        <div className="grid grid-cols-2 gap-2">
          <button className="btn" onClick={() => api.event('cut_in', { gap: 16, delta_v: 6 })}>Cut-in</button>
          <button className="btn" onClick={() => api.event('pedestrian_cross', { distance: 30 })}>Pedestrian</button>
          <button className="btn" onClick={() => api.event('emergency_vehicle', {})}>Ambulance</button>
          <button className="btn" onClick={() => api.event('set_weather', { weather: 'heavy_rain' })}>Heavy Rain</button>
          <button className="btn" onClick={() => api.event('set_weather', { weather: 'fog' })}>Fog</button>
          <button className="btn" onClick={() => api.event('lose_lane_markings', {})}>Lose Markings</button>
          <button className="btn" onClick={() => api.event('odd_exit', {})}>ODD Exit</button>
          <button className="btn" onClick={() => api.event('driver_ignore', {})}>Driver Ignore</button>
        </div>
      </Card>
    </div>
  )
}
