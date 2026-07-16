// Global application store (Zustand). Holds the latest simulation state pushed
// over the WebSocket, the scenario list, a rolling event/telemetry history and
// connection status. Components subscribe to just the slices they need.

import { create } from 'zustand'
import type { SafetyAlert, ScenarioSummary, SimulationState } from '../types'

export interface TelemetryPoint {
  t: number
  speed: number
  target: number
  accel: number
  ttc: number | null
}

interface EventEntry {
  t: number
  message: string
  level: string
  category: string
}

interface AppState {
  connected: boolean
  state: SimulationState | null
  scenarios: ScenarioSummary[]
  selectedScenario: string | null
  telemetry: TelemetryPoint[]
  events: EventEntry[]
  setConnected: (v: boolean) => void
  setScenarios: (s: ScenarioSummary[]) => void
  setSelectedScenario: (id: string) => void
  ingest: (s: SimulationState) => void
  clearHistory: () => void
}

const MAX_TELEMETRY = 300
const MAX_EVENTS = 60

export const useStore = create<AppState>((set) => ({
  connected: false,
  state: null,
  scenarios: [],
  selectedScenario: null,
  telemetry: [],
  events: [],
  setConnected: (v) => set({ connected: v }),
  setScenarios: (s) => set({ scenarios: s }),
  setSelectedScenario: (id) => set({ selectedScenario: id }),
  clearHistory: () => set({ telemetry: [], events: [] }),
  ingest: (s) =>
    set((prev) => {
      // Append a telemetry sample.
      const point: TelemetryPoint = {
        t: Number(s.sim_time.toFixed(1)),
        speed: Number((s.ego.velocity * 3.6).toFixed(1)),
        target: Number((s.planner.target_speed * 3.6).toFixed(1)),
        accel: Number(s.ego.acceleration.toFixed(2)),
        ttc: s.metrics.min_ttc,
      }
      const telemetry = [...prev.telemetry, point].slice(-MAX_TELEMETRY)

      // Fold new messages/alerts into the event feed (dedup consecutive).
      const newEvents: EventEntry[] = []
      for (const m of s.messages) {
        newEvents.push({ t: s.sim_time, message: m, level: 'info', category: 'sim' })
      }
      for (const a of s.alerts as SafetyAlert[]) {
        newEvents.push({ t: s.sim_time, message: a.message, level: a.level, category: a.source })
      }
      let events = prev.events
      if (newEvents.length) {
        events = [...prev.events, ...newEvents].slice(-MAX_EVENTS)
      }

      // On reset the frame counter drops; clear history for a clean run.
      const reset = prev.state && s.frame < prev.state.frame && s.frame <= 1
      return {
        state: s,
        telemetry: reset ? [point] : telemetry,
        events: reset ? [] : events,
      }
    }),
}))
