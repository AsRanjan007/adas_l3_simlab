// WebSocket client with auto-reconnect. Streams SimulationState frames into the
// Zustand store. A React hook wires it to the component lifecycle.

import { useEffect } from 'react'
import type { SimulationState } from '../types'
import { useStore } from '../stores/useStore'

function wsUrl(): string {
  const proto = location.protocol === 'https:' ? 'wss' : 'ws'
  return `${proto}://${location.host}/ws`
}

export function useSimulationSocket() {
  const setConnected = useStore((s) => s.setConnected)
  const ingest = useStore((s) => s.ingest)

  useEffect(() => {
    let ws: WebSocket | null = null
    let retry: ReturnType<typeof setTimeout> | null = null
    let closed = false

    const connect = () => {
      ws = new WebSocket(wsUrl())
      ws.onopen = () => setConnected(true)
      ws.onmessage = (ev) => {
        try {
          const data = JSON.parse(ev.data) as SimulationState
          ingest(data)
        } catch {
          /* ignore malformed frame */
        }
      }
      ws.onclose = () => {
        setConnected(false)
        if (!closed) retry = setTimeout(connect, 1000)
      }
      ws.onerror = () => ws?.close()
    }

    connect()
    return () => {
      closed = true
      if (retry) clearTimeout(retry)
      ws?.close()
    }
  }, [setConnected, ingest])
}
