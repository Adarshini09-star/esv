'use client'

/**
 * Platform charts (recharts). One measure per axis, no dual axes, tooltips on every chart, colours from theme tokens so
 * light and dark modes both work. No red/amber/"status" colours: severe vs not-severe uses two tones of the brand green,
 * and experimental estimates are drawn in neutral ink tones. Every chart has a text alternative (caption or table).
 */
import {
  Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis, ZAxis,
} from 'recharts'

export const C = {
  severe: 'var(--ts-chart-severe)',
  notSevere: 'var(--ts-chart-other)',
  single: 'var(--ts-forest)',
  muted: 'var(--ts-ink-3)',
  heldOut: 'var(--ts-ink)',
  grid: 'var(--ts-line)',
}
const axis = { fontSize: 11.5, fill: 'var(--ts-ink-2)' }
export const tooltipProps = {
  contentStyle: { background: 'var(--ts-card)', border: '1px solid var(--ts-line-strong)', borderRadius: 12, fontSize: 12.5, color: 'var(--ts-ink)' },
  labelStyle: { color: 'var(--ts-ink-2)', marginBottom: 2 },
  itemStyle: { color: 'var(--ts-ink)' },
  cursor: { fill: 'var(--ts-card-2)' },
}
const legendStyle = { fontSize: 12, color: 'var(--ts-ink-2)' }
// legend text in ink (not the series colour, which can be too light to read)
const legendText = (v: any) => <span style={{ color: 'var(--ts-ink-2)' }}>{v}</span>

export type CountRow = { included_events: number; severe_events: number; severe_share: number | null }
const pctFmt = (v: number | null) => (v === null ? 'not available' : `${(v * 100).toFixed(1)}%`)

/** Included events split into "reached the danger level" (severe) and "did not", stacked. */
export function SevereStack<T extends CountRow>({ data, xKey, height = 240, testid, angle = 0, tickEvery = 0 }: { data: T[]; xKey: keyof T & string; height?: number; testid?: string; angle?: number; tickEvery?: number }) {
  const rows = data.map(d => ({ ...d, x: String(d[xKey]), not_severe: d.included_events - d.severe_events }))
  return (
    <div style={{ height }} className="w-full" data-testid={testid}>
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={rows} margin={{ top: 8, right: 8, left: angle ? 28 : 0, bottom: angle ? 40 : 0 }}>
          <CartesianGrid stroke={C.grid} strokeDasharray="2 4" vertical={false} />
          <XAxis dataKey="x" tick={{ ...axis, ...(angle ? { angle, textAnchor: 'end' } : {}) }} interval={tickEvery} tickLine={false} axisLine={{ stroke: 'var(--ts-line-strong)' }} height={angle ? 60 : 30} />
          <YAxis tick={axis} tickLine={false} axisLine={false} width={44} allowDecimals={false} />
          <Tooltip {...tooltipProps} formatter={(v: any, name: any) => [v, name]}
            labelFormatter={(l: any, p: any) => { const r = p?.[0]?.payload; return r ? `${l}: ${r.included_events} included events, ${pctFmt(r.severe_share)} reached the danger level` : l }} />
          <Legend wrapperStyle={legendStyle} formatter={legendText} />
          <Bar dataKey="severe_events" name="Reached the danger level (severe)" stackId="a" fill={C.severe} />
          <Bar dataKey="not_severe" name="Did not reach the danger level" stackId="a" fill={C.notSevere} radius={[4, 4, 0, 0]} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}

/** Count of stations per historical-rate band (stations with their own rate only). */
export function RateHistogram({ bins, height = 220 }: { bins: Array<{ from: number; to: number; stations: number }>; height?: number }) {
  const rows = bins.map(b => ({ x: `${Math.round(b.from * 100)}–${Math.round(b.to * 100)}%`, stations: b.stations }))
  return (
    <div style={{ height }} className="w-full" data-testid="rate-histogram">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={rows} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
          <CartesianGrid stroke={C.grid} strokeDasharray="2 4" vertical={false} />
          <XAxis dataKey="x" tick={axis} tickLine={false} axisLine={{ stroke: 'var(--ts-line-strong)' }} interval={0} />
          <YAxis tick={axis} tickLine={false} axisLine={false} width={36} allowDecimals={false} />
          <Tooltip {...tooltipProps} formatter={(v: any) => [`${v} stations`, 'Historical severe-flood rate in this band']} />
          <Bar dataKey="stations" name="Stations" fill={C.single} radius={[4, 4, 0, 0]} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}

export function SimpleBars({ rows, xKey, yKey, name, height = 220, unit = '', testid }: { rows: any[]; xKey: string; yKey: string; name: string; height?: number; unit?: string; testid?: string }) {
  return (
    <div style={{ height }} className="w-full" data-testid={testid}>
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={rows} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
          <CartesianGrid stroke={C.grid} strokeDasharray="2 4" vertical={false} />
          <XAxis dataKey={xKey} tick={axis} tickLine={false} axisLine={{ stroke: 'var(--ts-line-strong)' }} />
          <YAxis tick={axis} tickLine={false} axisLine={false} width={44} />
          <Tooltip {...tooltipProps} formatter={(v: any) => [v === null ? 'not available' : `${v}${unit}`, name]} />
          <Bar dataKey={yKey} name={name} fill={C.single} radius={[4, 4, 0, 0]} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}

/** Experimental estimate (y) against the station's historical rate at the event (x), in-sample vs held-out. */
export function CohortScatter({ inSample, heldOut, height = 340 }: { inSample: Array<{ x: number; y: number; id: string }>; heldOut: Array<{ x: number; y: number; id: string }>; height?: number }) {
  const tick = (v: number) => `${Math.round(v * 100)}%`
  return (
    <div style={{ height }} className="w-full" data-testid="cohort-scatter">
      <ResponsiveContainer width="100%" height="100%">
        <ScatterChart margin={{ top: 8, right: 16, left: 4, bottom: 24 }}>
          <CartesianGrid stroke={C.grid} strokeDasharray="2 4" />
          <XAxis type="number" dataKey="x" domain={[0, 1]} tickFormatter={tick} tick={axis} name="Historical rate at event"
            label={{ value: 'Station historical rate when the event began (observed)', position: 'insideBottom', offset: -14, fill: 'var(--ts-ink-2)', fontSize: 12 }} />
          <YAxis type="number" dataKey="y" domain={[0, 1]} tickFormatter={tick} tick={axis} width={48} name="Experimental estimate"
            label={{ value: 'Experimental estimate', angle: -90, position: 'insideLeft', fill: 'var(--ts-ink-2)', fontSize: 12, dy: 50 }} />
          <ZAxis range={[10, 10]} />
          <Tooltip {...tooltipProps} cursor={{ strokeDasharray: '3 3' }}
            formatter={(v: any, n: any) => [`${(Number(v) * 100).toFixed(1)}%`, n]} labelFormatter={() => ''} />
          <Legend wrapperStyle={legendStyle} verticalAlign="top" formatter={legendText} />
          <Scatter name={`In-sample events (${inSample.length}, used to fit the model)`} data={inSample} fill={C.muted} fillOpacity={0.22} shape="circle" />
          <Scatter name={`Held-out events 2016–2020 (${heldOut.length})`} data={heldOut} fill={C.heldOut} fillOpacity={0.75} shape="diamond" />
        </ScatterChart>
      </ResponsiveContainer>
    </div>
  )
}
