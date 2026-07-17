// Bird's-eye simulation view rendered on an HTML canvas.
// Draws the road, lane markings, ego vehicle, other road users, sensor cones,
// radar/LiDAR range rings, detected-object boxes, the planned path / driving
// corridor and collision-risk highlights. The camera follows the ego along x.

import { useEffect, useRef } from 'react'
import { useStore } from '../stores/useStore'
import { COLORS, objectColor } from '../theme'
import type { SimulationState } from '../types'

const PX_PER_M = 6 // horizontal scale
const PY_PER_M = 10 // vertical (lateral) scale — exaggerated for clarity

export default function BirdsEyeView() {
  const canvasRef = useRef<HTMLCanvasElement>(null)
  const state = useStore((s) => s.state)
  const stateRef = useRef<SimulationState | null>(null)
  stateRef.current = state

  useEffect(() => {
    const canvas = canvasRef.current
    if (!canvas) return
    const ctx = canvas.getContext('2d')!
    let raf = 0

    const resize = () => {
      const rect = canvas.getBoundingClientRect()
      canvas.width = rect.width * devicePixelRatio
      canvas.height = rect.height * devicePixelRatio
      ctx.setTransform(devicePixelRatio, 0, 0, devicePixelRatio, 0, 0)
    }
    resize()
    window.addEventListener('resize', resize)

    const draw = () => {
      const s = stateRef.current
      const w = canvas.clientWidth
      const h = canvas.clientHeight
      ctx.clearRect(0, 0, w, h)
      ctx.fillStyle = '#070d17'
      ctx.fillRect(0, 0, w, h)
      if (s) render(ctx, s, w, h)
      raf = requestAnimationFrame(draw)
    }
    draw()
    return () => {
      cancelAnimationFrame(raf)
      window.removeEventListener('resize', resize)
    }
  }, [])

  return <canvas ref={canvasRef} className="w-full h-full block rounded-lg" />
}

function render(ctx: CanvasRenderingContext2D, s: SimulationState, w: number, h: number) {
  const cx = w * 0.28 // ego drawn 28% from the left, road scrolls past it
  const cy = h * 0.5
  const egoX = s.ego.x
  const egoY = s.ego.y

  // World -> screen. World +y (left of road) maps to screen up.
  const sx = (x: number) => cx + (x - egoX) * PX_PER_M
  const sy = (y: number) => cy - (y - egoY) * PY_PER_M

  const numLanes = s.lane.num_lanes
  const laneW = s.lane.lane_width
  const halfRoad = (numLanes * laneW) / 2

  // --- Road surface ---
  ctx.fillStyle = '#10192a'
  ctx.fillRect(0, sy(halfRoad), w, (halfRoad * 2) * PY_PER_M)

  // --- Lane markings ---
  ctx.strokeStyle = 'rgba(255,255,255,0.14)'
  ctx.lineWidth = 3
  ctx.beginPath()
  ctx.moveTo(0, sy(halfRoad)); ctx.lineTo(w, sy(halfRoad))
  ctx.moveTo(0, sy(-halfRoad)); ctx.lineTo(w, sy(-halfRoad))
  ctx.stroke()
  const markingsFaded = s.odd.lane_marking_quality < 0.4
  ctx.strokeStyle = markingsFaded ? 'rgba(245,196,81,0.25)' : 'rgba(255,255,255,0.28)'
  ctx.setLineDash([18, 16])
  ctx.lineWidth = 2
  for (let i = 1; i < numLanes; i++) {
    const y = -halfRoad + i * laneW
    ctx.beginPath(); ctx.moveTo(0, sy(y)); ctx.lineTo(w, sy(y)); ctx.stroke()
  }
  ctx.setLineDash([])

  // --- Sensor coverage cones + radar/LiDAR range rings (ego-centric) ---
  drawSensorCones(ctx, s, sx(egoX), sy(egoY))

  // --- Planned path + driving corridor ---
  if (s.planner.reference_path.length > 1) {
    ctx.strokeStyle = 'rgba(47,155,255,0.55)'
    ctx.lineWidth = 2
    ctx.beginPath()
    s.planner.reference_path.forEach((p, i) => {
      const X = sx(p.x), Y = sy(p.y)
      i === 0 ? ctx.moveTo(X, Y) : ctx.lineTo(X, Y)
    })
    ctx.stroke()
    drawCorridor(ctx, s, sx, sy)
  }

  // --- Detected-object bounding boxes (perception overlay) ---
  for (const o of s.objects) {
    ctx.strokeStyle = o.collision_risk > 0.5 ? COLORS.danger : 'rgba(57,217,138,0.5)'
    ctx.lineWidth = 1.5
    const bw = Math.max(8, o.length * PX_PER_M)
    const bh = Math.max(8, o.width * PY_PER_M)
    ctx.strokeRect(sx(o.x) - bw / 2, sy(o.y) - bh / 2, bw, bh)
    if (o.ttc != null && o.ttc < 5) {
      ctx.fillStyle = COLORS.caution
      ctx.font = '10px ui-monospace'
      ctx.fillText(`${o.ttc.toFixed(1)}s`, sx(o.x) - bw / 2, sy(o.y) - bh / 2 - 3)
    }
  }

  // --- Other road users ---
  for (const n of s.npcs) drawVehicle(ctx, sx(n.x), sy(n.y), n.heading, n.length, n.width, objectColor(n.type), n.type)

  // --- Ego vehicle ---
  drawVehicle(ctx, sx(egoX), sy(egoY), s.ego.heading, s.ego.length, s.ego.width, COLORS.accent, 'ego', true)

  // --- Emergency / MRM overlay tint ---
  if (s.driving_mode === 'emergency_intervention' || s.control.emergency_brake) {
    ctx.fillStyle = 'rgba(255,90,95,0.10)'
    ctx.fillRect(0, 0, w, h)
  } else if (s.driving_mode === 'minimum_risk_manoeuvre') {
    ctx.fillStyle = 'rgba(255,159,67,0.10)'
    ctx.fillRect(0, 0, w, h)
  }
}

function drawSensorCones(ctx: CanvasRenderingContext2D, s: SimulationState, ex: number, ey: number) {
  const cones = [
    { range: 180, half: 15, color: 'rgba(47,155,255,0.06)', on: hasHealthy(s, 'radar') },
    { range: 120, half: 45, color: 'rgba(57,217,138,0.05)', on: hasHealthy(s, 'camera_front') },
    { range: 100, half: 90, color: 'rgba(199,146,234,0.04)', on: hasHealthy(s, 'lidar') },
  ]
  for (const c of cones) {
    if (!c.on) continue
    const a = (c.half * Math.PI) / 180
    ctx.fillStyle = c.color
    ctx.beginPath()
    ctx.moveTo(ex, ey)
    ctx.arc(ex, ey, c.range * PX_PER_M * 0.5, -a, a)
    ctx.closePath()
    ctx.fill()
  }
  // Radar range rings.
  ctx.strokeStyle = 'rgba(47,155,255,0.10)'
  ctx.lineWidth = 1
  for (const r of [40, 80, 120]) {
    ctx.beginPath(); ctx.ellipse(ex, ey, r * PX_PER_M * 0.5, r * PY_PER_M * 0.4, 0, 0, Math.PI * 2); ctx.stroke()
  }
}

function hasHealthy(s: SimulationState, sensor: string): boolean {
  const st = s.sensors.find((x) => x.sensor_type === sensor)
  return !st || (st.health !== 'blocked' && st.health !== 'failed')
}

function drawCorridor(
  ctx: CanvasRenderingContext2D, s: SimulationState,
  sx: (x: number) => number, sy: (y: number) => number,
) {
  const L = s.planner.corridor_left, R = s.planner.corridor_right
  if (L.length < 2 || R.length < 2) return
  ctx.fillStyle = 'rgba(47,155,255,0.06)'
  ctx.beginPath()
  ctx.moveTo(sx(L[0].x), sy(L[0].y))
  for (const p of L) ctx.lineTo(sx(p.x), sy(p.y))
  for (let i = R.length - 1; i >= 0; i--) ctx.lineTo(sx(R[i].x), sy(R[i].y))
  ctx.closePath()
  ctx.fill()
}

function drawVehicle(
  ctx: CanvasRenderingContext2D, x: number, y: number, heading: number,
  length: number, width: number, color: string, type: string, ego = false,
) {
  const L = Math.max(10, length * PX_PER_M)
  const W = Math.max(6, width * PY_PER_M)
  ctx.save()
  ctx.translate(x, y)
  ctx.rotate(-heading)
  if (type === 'pedestrian' || type === 'animal') {
    ctx.fillStyle = color
    ctx.beginPath(); ctx.arc(0, 0, Math.max(4, W / 2), 0, Math.PI * 2); ctx.fill()
  } else {
    ctx.fillStyle = color
    ctx.globalAlpha = ego ? 1 : 0.85
    roundRect(ctx, -L / 2, -W / 2, L, W, 3)
    ctx.fill()
    // Direction wedge (front of vehicle).
    ctx.fillStyle = 'rgba(255,255,255,0.5)'
    ctx.beginPath(); ctx.moveTo(L / 2, 0); ctx.lineTo(L / 2 - 5, -W / 3); ctx.lineTo(L / 2 - 5, W / 3); ctx.closePath(); ctx.fill()
  }
  ctx.restore()
  if (ego) {
    ctx.strokeStyle = 'rgba(47,155,255,0.6)'
    ctx.lineWidth = 1.5
    ctx.strokeRect(x - L / 2 - 3, y - W / 2 - 3, L + 6, W + 6)
  }
}

function roundRect(ctx: CanvasRenderingContext2D, x: number, y: number, w: number, h: number, r: number) {
  ctx.beginPath()
  ctx.moveTo(x + r, y)
  ctx.arcTo(x + w, y, x + w, y + h, r)
  ctx.arcTo(x + w, y + h, x, y + h, r)
  ctx.arcTo(x, y + h, x, y, r)
  ctx.arcTo(x, y, x + w, y, r)
  ctx.closePath()
}
