// Real-time speed / target-speed line chart (Recharts).

import { Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { useStore } from '../stores/useStore'
import { COLORS } from '../theme'

export default function TelemetryChart() {
  const telemetry = useStore((s) => s.telemetry)
  return (
    <ResponsiveContainer width="100%" height="100%">
      <LineChart data={telemetry} margin={{ top: 6, right: 8, bottom: 0, left: -24 }}>
        <XAxis dataKey="t" tick={{ fontSize: 9, fill: COLORS.muted }} stroke={COLORS.edge} />
        <YAxis tick={{ fontSize: 9, fill: COLORS.muted }} stroke={COLORS.edge} width={40} />
        <Tooltip
          contentStyle={{ background: COLORS.panel, border: `1px solid ${COLORS.edge}`, fontSize: 11 }}
          labelStyle={{ color: COLORS.muted }}
        />
        <Line type="monotone" dataKey="speed" name="Speed km/h" stroke={COLORS.accent} dot={false} strokeWidth={2} isAnimationActive={false} />
        <Line type="monotone" dataKey="target" name="Target km/h" stroke={COLORS.safe} dot={false} strokeWidth={1} strokeDasharray="4 4" isAnimationActive={false} />
      </LineChart>
    </ResponsiveContainer>
  )
}
