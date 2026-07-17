// Small shared presentational components used across the dashboard panels.

import type { ReactNode } from 'react'

export function Card({ title, children, className = '' }: { title?: string; children: ReactNode; className?: string }) {
  return (
    <div className={`card ${className}`}>
      {title && <div className="card-title">{title}</div>}
      {children}
    </div>
  )
}

export function Row({ k, v, color }: { k: string; v: ReactNode; color?: string }) {
  return (
    <div className="row">
      <span className="k">{k}</span>
      <span className="v" style={color ? { color } : undefined}>{v}</span>
    </div>
  )
}

export function Badge({ color, label }: { color: string; label: string }) {
  return (
    <span className="chip" style={{ color, borderColor: color + '66', background: color + '1a' }}>
      {label}
    </span>
  )
}

export function Bar({ value, color, height = 6 }: { value: number; color: string; height?: number }) {
  return (
    <div className="w-full bg-edge rounded-full overflow-hidden" style={{ height }}>
      <div className="h-full rounded-full transition-all" style={{ width: `${Math.max(0, Math.min(100, value * 100))}%`, background: color }} />
    </div>
  )
}

export function Dot({ color }: { color: string }) {
  return <span className="inline-block w-2 h-2 rounded-full mr-1.5" style={{ background: color }} />
}
