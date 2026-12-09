'use client'

/** River-level history of one station (recorded 08:00 readings) and the national coverage of river readings. */
import { useEffect, useState } from 'react'
import { CartesianGrid, Legend, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { CoverageData, levelsApi, StationLevelsData } from '@/lib/replay-api'
import { C, SimpleBars, tooltipProps } from './charts'
import { DataTable, Figure, fmt, LoadState, Section, TableDisclosure } from './ui'

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
const axis = { fontSize: 11.5, fill: 'var(--ts-ink-2)' }

export function StationLevels({ gaugeId }: { gaugeId: string }) {
  const [d, setD] = useState<StationLevelsData | null>(null)
  const [error, setError] = useState<string | null>(null)
  useEffect(() => {
    let stale = false
    setD(null); setError(null)
    levelsApi.station(gaugeId).then(r => { if (!stale) { if (r.ok) setD(r.data); else setError(r.message) } })
    return () => { stale = true }
  }, [gaugeId])
  if (!d) return <LoadState error={error} label="Loading river readings…" />
  if (!d.available) return <Section title="River levels over time" testid="station-levels"><p className="text-[13.5px] text-ink">{d.reason}</p></Section>
  const monthly = d.monthly.map(m => ({ ...m, name: MONTHS[m.month - 1] }))
  return (
    <Section title="River levels over time" testid="station-levels" sub={`${fmt(d.good_readings)} good readings, ${d.first} to ${d.last}; ${fmt(d.not_good_readings)} more failed quality checks. ${d.note}`}>
      {d.warnings.map(w => <p key={w} className="mb-2 rounded-lg border border-line-strong bg-card-2 px-3 py-2 text-[13px] text-ink">{w}</p>)}
      <div className="h-[260px] w-full">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={d.yearly} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
            <CartesianGrid stroke={C.grid} strokeDasharray="2 4" vertical={false} />
            <XAxis dataKey="year" tick={axis} tickLine={false} axisLine={{ stroke: 'var(--ts-line-strong)' }} minTickGap={24} />
            <YAxis tick={axis} tickLine={false} axisLine={false} width={56} domain={['auto', 'auto']} tickFormatter={v => Number(v).toFixed(1)} />
            <Tooltip {...tooltipProps} cursor={{ stroke: 'var(--ts-ink-3)' }} formatter={(v: any, n: any) => [v === null ? 'too few readings' : `${Number(v).toFixed(2)} m`, n]} />
            <Legend wrapperStyle={{ fontSize: 12 }} formatter={(v: any) => <span style={{ color: 'var(--ts-ink-2)' }}>{v}</span>} />
            {d.warning_level_m !== null && <ReferenceLine y={d.warning_level_m} stroke="var(--ts-ink-2)" strokeDasharray="7 4" label={{ value: 'Warning level', position: 'insideTopLeft', fontSize: 12, fill: 'var(--ts-ink)' }} />}
            <Line dataKey="highest_m" name="Highest monsoon reading" stroke="var(--ts-ink-2)" strokeWidth={2} strokeDasharray="5 3" dot={{ r: 2 }} connectNulls={false} isAnimationActive={false} />
            <Line dataKey="median_m" name="Typical monsoon reading" stroke={C.single} strokeWidth={2} dot={{ r: 2 }} connectNulls={false} isAnimationActive={false} />
          </LineChart>
        </ResponsiveContainer>
      </div>
      <h3 className="mt-4 text-[14px] font-semibold text-ink">Average rain by month (mm, 1991–2023)</h3>
      <SimpleBars rows={monthly} xKey="name" yKey="mean_rain_mm" name="Average rain" unit=" mm" height={180} />
      <TableDisclosure>
        <DataTable caption="Levels and rain by month" cols={[{ key: 'name', label: 'Month' }, { key: 'median_level_m', label: 'Typical level (m)', num: true }, { key: 'readings', label: 'Readings', num: true }, { key: 'mean_rain_mm', label: 'Average rain (mm)', num: true }]} rows={monthly} />
        <div className="mt-3"><DataTable caption="Monsoon levels by year" maxH="max-h-[20rem]" cols={[{ key: 'year', label: 'Year' }, { key: 'median_m', label: 'Typical (m)', num: true }, { key: 'highest_m', label: 'Highest (m)', num: true }, { key: 'readings', label: 'June–September readings', num: true }]} rows={d.yearly} /></div>
      </TableDisclosure>
    </Section>
  )
}

export function ReadingCoverage() {
  const [d, setD] = useState<CoverageData | null>(null)
  const [error, setError] = useState<string | null>(null)
  useEffect(() => { levelsApi.coverage().then(r => (r.ok ? setD(r.data) : setError(r.message))) }, [])
  if (!d) return <LoadState error={error} label="Loading river-reading coverage…" />
  if (!d.available) return <Section title="River readings held" testid="reading-coverage"><p className="text-[13.5px] text-ink">{d.reason}</p></Section>
  return (
    <Section title="River readings held" testid="reading-coverage" sub="Central Water Commission manual gauge readings. Rainfall (IPED) covers all 155 catchments, 1991–2023.">
      <div className="grid gap-3 sm:grid-cols-3">
        <Figure label="Stations with river readings" value={`${d.gauges_with_readings} of ${d.gauges_total}`} prov="observed" sub="The rest are in basins CWC does not publish" />
        <Figure label="Readings" value={fmt(d.readings)} prov="observed" sub={`${d.first} to ${d.last}`} />
        <Figure label="Failed quality checks" value={`${((d.suspect / d.readings) * 100).toFixed(1)}%`} prov="derived" sub="Kept and flagged, never used by the model" />
      </div>
      <h3 className="mt-4 text-[14px] font-semibold text-ink">Stations reporting each year</h3>
      <SimpleBars rows={d.gauges_reporting_by_year} xKey="year" yKey="gauges" name="Stations reporting" height={180} />
    </Section>
  )
}
