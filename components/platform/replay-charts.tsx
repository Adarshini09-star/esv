'use client'

/**
 * Charts for the flood replay. They are memoised and drawn once per event; the playback cursor is a separate overlay
 * (Cursor), so stepping through readings never redraws a chart. Both charts share the same plot margins.
 */
import { memo, useMemo } from 'react'
import { Bar, BarChart, CartesianGrid, ComposedChart, Line, ReferenceArea, ReferenceLine, ResponsiveContainer, Scatter, Tooltip, XAxis, YAxis } from 'recharts'
import { C, tooltipProps } from './charts'
import { levelTicks } from './river-scene'

const DAY = 86_400_000
const LEFT = 52
const RIGHT = 12
const axis = { fontSize: 11.5, fill: 'var(--ts-ink-2)' }
const margin = { top: 8, right: RIGHT, left: 0, bottom: 0 }
const IST = { timeZone: 'Asia/Kolkata' } as const
export const shortDay = (t: number) => new Date(t).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', ...IST })
export const timeText = (t: number) => `${new Date(t).toLocaleString('en-GB', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit', ...IST })} IST`

export interface LevelPoint { t: number; level: number | null; suspect: number | null }
type Span = { from: number; to: number }
/** One tick per day at midnight IST (`from` is a midnight IST), thinned to about 12 labels, so no date appears twice. */
const dayTicks = ({ from, to }: Span) => {
  const days = Math.round((to - from) / DAY)
  const step = Math.max(1, Math.ceil(days / 12))
  return Array.from({ length: Math.floor(days / step) + 1 }, (_, k) => from + k * step * DAY).filter(t => t < to - DAY / 2)
}
const xAxis = (s: Span) => <XAxis type="number" dataKey="t" domain={[s.from, s.to]} scale="time" ticks={dayTicks(s)} interval={0} tickFormatter={shortDay} tick={axis} tickLine={false} axisLine={{ stroke: 'var(--ts-line-strong)' }} allowDataOverflow />

/** The playback position, over a chart that fills its parent. */
export function Cursor({ t, from, to }: { t: number } & Span) {
  const f = Math.min(Math.max((t - from) / Math.max(to - from, 1), 0), 1)
  return <span aria-hidden data-testid="replay-cursor" className="pointer-events-none absolute bottom-[30px] top-2 w-0.5 bg-ink" style={{ left: `calc(${LEFT}px + ${f} * (100% - ${LEFT + RIGHT}px))` }} />
}

export const LevelChart = memo(function LevelChart({ data, from, to, lo, hi, warning, danger, gaps, dots, onSeek }:
  Span & { data: LevelPoint[]; lo: number; hi: number; warning: number | null; danger: number | null; gaps: number[]; dots: boolean; onSeek: (t: number) => void }) {
  const ticks = useMemo(() => levelTicks(lo, hi).ticks, [lo, hi])
  return (
    <ResponsiveContainer width="100%" height="100%">
      <ComposedChart data={data} margin={margin} onClick={(s: any) => { if (s?.activeLabel != null) onSeek(Number(s.activeLabel)) }}>
        <CartesianGrid stroke={C.grid} strokeDasharray="2 4" vertical={false} />
        {xAxis({ from, to })}
        <YAxis domain={[lo, hi]} ticks={ticks} tick={axis} tickLine={false} axisLine={false} width={LEFT} tickFormatter={v => Number(v).toFixed(1)} allowDataOverflow />
        <Tooltip {...tooltipProps} cursor={{ stroke: 'var(--ts-ink-3)' }} labelFormatter={(v: any) => timeText(Number(v))} formatter={(v: any, n: any) => [v === null ? 'none' : `${Number(v).toFixed(2)} m`, n]} />
        {gaps.map(g => <ReferenceArea key={g} x1={g} x2={g + DAY} fill="var(--ts-ink-3)" fillOpacity={0.14} />)}
        {warning !== null && <ReferenceLine y={warning} stroke="var(--ts-ink-2)" strokeDasharray="7 4" label={{ value: 'Warning', position: 'insideTopLeft', fontSize: 12, fill: 'var(--ts-ink)' }} />}
        {danger !== null && <ReferenceLine y={danger} stroke="var(--ts-ink)" strokeDasharray="2 3" label={{ value: 'Danger', position: 'insideTopLeft', fontSize: 12, fill: 'var(--ts-ink)' }} />}
        <Line dataKey="level" name="Recorded level" stroke={C.single} strokeWidth={2} dot={dots ? { r: 1.8, fill: C.single, strokeWidth: 0 } : false} connectNulls={false} isAnimationActive={false} type="linear" />
        <Scatter dataKey="suspect" name="Suspect reading" fill="var(--ts-card)" stroke="var(--ts-ink)" shape="diamond" isAnimationActive={false} />
      </ComposedChart>
    </ResponsiveContainer>
  )
})

export const RainChart = memo(function RainChart({ data, from, to }: Span & { data: Array<{ t: number; rain_mm: number | null }> }) {
  return (
    <ResponsiveContainer width="100%" height="100%">
      <BarChart data={data} margin={margin}>
        <CartesianGrid stroke={C.grid} strokeDasharray="2 4" vertical={false} />
        {xAxis({ from, to })}
        <YAxis tick={axis} tickLine={false} axisLine={false} width={LEFT} />
        <Tooltip {...tooltipProps} labelFormatter={(v: any) => shortDay(Number(v))} formatter={(v: any) => [v === null ? 'not available' : `${Number(v).toFixed(1)} mm`, 'Rain']} />
        <Bar dataKey="rain_mm" name="Rain" fill={C.single} radius={[4, 4, 0, 0]} barSize={16} isAnimationActive={false} />
      </BarChart>
    </ResponsiveContainer>
  )
})
