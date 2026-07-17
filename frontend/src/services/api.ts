// Thin REST client for the backend API. All calls are same-origin (dev proxy
// forwards /api and /health to the FastAPI backend).

import type { ScenarioSummary } from '../types'

async function post(path: string, body?: unknown) {
  const res = await fetch(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: body ? JSON.stringify(body) : undefined,
  })
  if (!res.ok) throw new Error(`${path} -> ${res.status}`)
  return res.json()
}

export const api = {
  async health() {
    const r = await fetch('/health')
    return r.json()
  },
  async scenarios(): Promise<ScenarioSummary[]> {
    const r = await fetch('/api/scenarios')
    return r.json()
  },
  loadScenario: (id: string) => post(`/api/scenarios/${id}/load`),
  start: () => post('/api/simulation/start'),
  pause: () => post('/api/simulation/pause'),
  resume: () => post('/api/simulation/resume'),
  reset: () => post('/api/simulation/reset'),
  stop: () => post('/api/simulation/stop'),
  step: () => post('/api/simulation/step'),
  speed: (value: number) => post('/api/simulation/speed', { value }),
  event: (event: string, params: Record<string, unknown> = {}) =>
    post('/api/simulation/event', { event, params }),
  activate: (level: string) => post('/api/automation/activate', { level }),
  deactivate: () => post('/api/automation/deactivate'),
  laneChange: (direction: string) =>
    post('/api/automation/lane_change', { direction }),
  acknowledge: () => post('/api/takeover/acknowledge'),
  injectFault: (sensor: string, mode = 'blocked') =>
    post('/api/faults/inject', { sensor, mode }),
  clearFaults: () => post('/api/faults/clear'),
  targetSpeed: (value: number) => post('/api/acc/target_speed', { value }),
  timeGap: (value: number) => post('/api/acc/time_gap', { value }),
}
