'use client'

/**
 * Charts. One measure per chart (no dual axes). Thresholds are drawn as labelled reference lines.
 * Series colours come from tokens; text stays in ink colours. Every chart has a tooltip.
 */
import {
  ResponsiveContainer, LineChart, Line, BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ReferenceLine,
} from 'recharts'

const axis = { fontSize: 11.5, fill: 'var(--ts-ink-3)' }
const tooltipStyle = {
  contentStyle: { background: 'var(--ts-card)', border: '1px solid var(--ts-line-strong)', borderRadius: 12, fontSize: 12.5, color: 'var(--ts-ink)', boxShadow: '0 6px 18px -10px rgba(52,72,59,.45)' },
  labelStyle: { color: 'var(--ts-ink-2)', marginBottom: 2 },
  itemStyle: { color: 'var(--ts-ink)' },
  cursor: { stroke: 'var(--ts-line-strong)', strokeWidth: 1 },
}

type Point = { timestamp: string; river_gauge_m: number; rainfall_mm: number; soil_saturation_pct: number }

export function StageChart({ points, warning, danger, height = 260 }: { points: Point[]; warning: number | null; danger: number | null; height?: number }) {
  const values = points.map(p => p.river_gauge_m)
  const hi = Math.max(...values, danger ?? -Infinity, warning ?? -Infinity)
  const lo = Math.min(...values, warning ?? Infinity)
  const domain: [number, number] = [Math.max(0, Math.floor((lo - 0.5) * 2) / 2), Math.ceil((hi + 0.4) * 2) / 2]
  const ticks: number[] = []
  for (let t = domain[0]; t <= domain[1] + 1e-9; t += 0.5) ticks.push(Math.round(t * 10) / 10)
  return (
    <div style={{ height }} className="w-full" data-testid="stage-chart">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={points} margin={{ top: 12, right: 92, left: 0, bottom: 0 }}>
          <CartesianGrid stroke="var(--ts-line)" strokeDasharray="2 4" vertical={false} />
          <XAxis dataKey="timestamp" tick={axis} tickLine={false} axisLine={{ stroke: 'var(--ts-line-strong)' }} />
          <YAxis domain={domain} ticks={ticks} interval={0} tick={axis} tickLine={false} axisLine={false} width={52} tickFormatter={v => `${Number(v).toFixed(1)} m`} />
          <Tooltip {...tooltipStyle} formatter={(v) => [`${v} m`, 'River stage']} />
          {danger !== null && (
            <ReferenceLine y={danger} stroke="var(--ts-st-danger)" strokeWidth={1.5} strokeDasharray="6 4"
              label={{ value: `Danger ${danger} m`, position: 'right', fill: 'var(--ts-st-danger-ink)', fontSize: 11.5, fontWeight: 600 }} />
          )}
          {warning !== null && (
            <ReferenceLine y={warning} stroke="var(--ts-st-warning)" strokeWidth={1.5} strokeDasharray="6 4"
              label={{ value: `Warning ${warning} m`, position: 'right', fill: 'var(--ts-st-warning-ink)', fontSize: 11.5, fontWeight: 600 }} />
          )}
          <Line type="monotone" dataKey="river_gauge_m" name="River stage" stroke="var(--ts-water)" strokeWidth={2.25}
            dot={false} activeDot={{ r: 4.5, stroke: 'var(--ts-card)', strokeWidth: 2 }} isAnimationActive={false} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  )
}

export function RainChart({ points, height = 150 }: { points: Point[]; height?: number }) {
  return (
    <div style={{ height }} className="w-full" data-testid="rain-chart">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={points} margin={{ top: 6, right: 4, left: 0, bottom: 0 }} barCategoryGap="22%">
          <CartesianGrid stroke="var(--ts-line)" strokeDasharray="2 4" vertical={false} />
          <XAxis dataKey="timestamp" tick={axis} tickLine={false} axisLine={{ stroke: 'var(--ts-line-strong)' }} />
          <YAxis tick={axis} tickLine={false} axisLine={false} width={52} tickFormatter={v => `${v} mm`} />
          <Tooltip {...tooltipStyle} cursor={{ fill: 'var(--ts-card-2)' }} formatter={(v) => [`${v} mm`, 'Rainfall']} />
          <Bar dataKey="rainfall_mm" name="Rainfall" fill="var(--ts-rain)" radius={[4, 4, 0, 0]} isAnimationActive={false} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}

export function SoilChart({ points, height = 150 }: { points: Point[]; height?: number }) {
  return (
    <div style={{ height }} className="w-full" data-testid="soil-chart">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={points} margin={{ top: 6, right: 4, left: 0, bottom: 0 }}>
          <CartesianGrid stroke="var(--ts-line)" strokeDasharray="2 4" vertical={false} />
          <XAxis dataKey="timestamp" tick={axis} tickLine={false} axisLine={{ stroke: 'var(--ts-line-strong)' }} />
          <YAxis domain={[0, 100]} tick={axis} tickLine={false} axisLine={false} width={52} tickFormatter={v => `${v}%`} />
          <Tooltip {...tooltipStyle} formatter={(v) => [`${v}%`, 'Soil saturation']} />
          <Line type="monotone" dataKey="soil_saturation_pct" name="Soil saturation" stroke="var(--ts-forest)" strokeWidth={2}
            dot={false} activeDot={{ r: 4, stroke: 'var(--ts-card)', strokeWidth: 2 }} isAnimationActive={false} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  )
}

/** Horizontal bars for global feature importance (one measure, sorted). */
export function ImportanceBars({ items }: { items: Array<{ feature: string; importance: number }> }) {
  const max = Math.max(...items.map(i => i.importance), 0.0001)
  return (
    <ul className="space-y-2" aria-label="Global feature importance">
      {items.map(i => (
        <li key={i.feature} className="grid grid-cols-[10.5rem_1fr_3rem] items-center gap-3 text-[13px]">
          <span className="truncate text-ink-2" title={i.feature}>{FEATURE_LABELS[i.feature] ?? i.feature}</span>
          <span className="h-2.5 rounded-full bg-card-2" aria-hidden>
            <span className="block h-full rounded-full bg-sage" style={{ width: `${(i.importance / max) * 100}%` }} />
          </span>
          <span className="text-right tabular-nums text-ink">{(i.importance * 100).toFixed(1)}%</span>
        </li>
      ))}
    </ul>
  )
}

export const FEATURE_LABELS: Record<string, string> = {
  rainfall_24h_mm: 'Rainfall, 24 h (mm)',
  rainfall_72h_mm: 'Rainfall, 72 h (mm)',
  river_gauge_m: 'River stage (m)',
  soil_saturation_pct: 'Soil saturation (%)',
  elevation_m: 'Elevation (m)',
  slope_degrees: 'Slope (°)',
  impervious_surface_pct: 'Impervious surface (%)',
  drainage_capacity_m3s: 'Drainage capacity (m³/s)',
}
