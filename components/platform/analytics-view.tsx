'use client'

/**
 * Historical analytics (/analytics) and station comparison. Data: GET /research/analytics and /research/compare, which
 * use the station pages' included-event frame and derived severity. Rainfall comparisons are associations only.
 */
import { useEffect, useMemo, useState } from 'react'
import { X } from 'lucide-react'
import { Analytics, Compare, research, StationItem } from '@/lib/research-api'
import { Disclaimer } from '@/components/research/research-shared'
import { PlatformShell, focusRing } from './shell'
import { SevereStack, SimpleBars } from './charts'
import { StationLevels } from './station-levels'
import { countCols, DataTable, fmt, LoadState, NA, pct, Section, TableDisclosure } from './ui'

const W_LABEL = { T1d: '1-day window', T3d: '3-day total', T7d: '7-day total', T10d: '10-day total' } as const
const TYPE_LABEL: Record<string, string> = { river: 'River', reservoir: 'Reservoir', barrage: 'Barrage / weir', unknown: 'Unconfirmed type' }
const BASIS: Record<string, string> = { station: 'own rate', national_average: 'national average applies', not_applicable: 'not applicable (reservoir)', unavailable_no_danger_level: 'not available (no danger level)' }
const days = (v: number | null) => (v === null ? 'not available' : `${v} day${v === 1 ? '' : 's'}`)
const n2 = (v: number | null, unit: string, d = 1) => (v === null ? null : `${v.toFixed(d)} ${unit}`)

function CompareTool({ stations }: { stations: StationItem[] }) {
  const [picked, setPicked] = useState<string[]>([])
  const [q, setQ] = useState('')
  const [res, setRes] = useState<{ key: string; r: Awaited<ReturnType<typeof research<Compare>>> } | null>(null)
  useEffect(() => {
    const p = new URLSearchParams(window.location.search).get('compare')
    if (p) setPicked(p.split(',').filter(x => /^\d{1,5}$/.test(x)).slice(0, 4))
  }, [])
  const key = picked.join(',')
  useEffect(() => {
    const url = new URL(window.location.href)
    if (picked.length) url.searchParams.set('compare', key); else url.searchParams.delete('compare')
    window.history.replaceState(null, '', url)
    if (picked.length < 2) return
    let c = false
    research<Compare>(`compare?stations=${key}`).then(r => { if (!c) setRes({ key, r }) })
    return () => { c = true }
  }, [key, picked.length])
  const options = useMemo(() => {
    const s = q.trim().toLowerCase()
    return s.length < 2 ? [] : stations.filter(x => !picked.includes(x.gauge_id) && `${x.station_name} ${x.river} ${x.state} ${x.gauge_id}`.toLowerCase().includes(s)).slice(0, 8)
  }, [q, stations, picked])
  const byId = useMemo(() => Object.fromEntries(stations.map(s => [s.gauge_id, s])), [stations])
  const data = res?.key === key && res.r.ok ? res.r.data.stations : null
  const rows: Array<[string, (s: Compare['stations'][number]) => React.ReactNode]> = [
    ['Station type', s => TYPE_LABEL[s.station_type]],
    ['State · basin', s => `${s.state} · ${s.basin ?? '—'}`],
    ['Historical severe-flood rate', s => (s.rate_basis === 'station' ? `${pct(s.historical_rate)} (${s.severe_events} of ${s.included_events})` : <NA text={BASIS[s.rate_basis]} />)],
    ['Recorded / included events', s => `${s.recorded_events} / ${s.included_events}`],
    ['Warning / danger level', s => `${s.warning_level_m === null ? '—' : `${s.warning_level_m.toFixed(2)} m`} / ${s.danger_level_m === null ? 'none published' : `${s.danger_level_m.toFixed(2)} m`}`],
    ['Median duration (included events)', s => n2(s.median_duration_days, 'days') ?? <NA />],
    ['Median peak minus danger level', s => n2(s.median_peak_minus_danger_m, 'm', 2) ?? <NA />],
    ['Median 3-day / 7-day rainfall', s => (s.median_T3d_mm === null ? <NA /> : `${s.median_T3d_mm.toFixed(1)} / ${s.median_T7d_mm?.toFixed(1) ?? '—'} mm`)],
    ['Past events with an experimental estimate', s => s.eligible_events],
    ['Period of included events', s => (s.period ? `${s.period[0]} to ${s.period[1]}` : <NA />)],
  ]
  return (
    <Section title="Compare stations" id="compare" testid="compare" sub="Choose 2 to 4 stations. Values come from each station's own record; a station using the national average is labelled, not ranked.">
      <div className="flex flex-wrap items-center gap-2">
        {picked.map(g => (
          <span key={g} className="inline-flex items-center gap-1 rounded-lg border border-line-strong bg-card-2 px-2 py-1 text-[12.5px] text-ink" data-compare-chip={g}>
            {byId[g]?.station_name ?? g} ({g})
            <button type="button" aria-label={`Remove ${byId[g]?.station_name ?? g}`} onClick={() => setPicked(p => p.filter(x => x !== g))} className={`text-ink-2 hover:text-ink ${focusRing}`}><X size={13} aria-hidden /></button>
          </span>
        ))}
        {picked.length < 4 && (
          <span className="relative">
            <label className="sr-only" htmlFor="compare-search">Add a station to compare</label>
            <input id="compare-search" value={q} onChange={e => setQ(e.target.value)} placeholder="Add a station (type 2+ letters)" data-testid="compare-search"
              className="h-9 w-64 rounded-lg border border-line-strong bg-card px-3 text-[13px] text-ink" autoComplete="off" />
            {options.length > 0 && (
              <ul className="absolute z-10 mt-1 w-80 rounded-xl border border-line-strong bg-card p-1 shadow" role="listbox" aria-label="Matching stations">
                {options.map(o => (
                  <li key={o.gauge_id}>
                    <button type="button" role="option" aria-selected={false} data-compare-option={o.gauge_id}
                      onClick={() => { setPicked(p => [...p, o.gauge_id]); setQ('') }}
                      className={`w-full rounded-lg px-2 py-1.5 text-left text-[13px] text-ink hover:bg-card-2 ${focusRing}`}>
                      {o.station_name} <span className="text-ink-2">· {o.state} · gauge {o.gauge_id}</span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </span>
        )}
      </div>
      {picked.length < 2 && <p className="mt-3 text-[13px] text-ink-2">Add at least two stations to see them side by side.</p>}
      {picked.length >= 2 && !data && (res?.key === key && !res.r.ok ? <p role="alert" className="mt-3 text-[13px] text-ink">{res.r.message}</p> : <p className="mt-3 text-[13px] text-ink-2" role="status">Loading comparison…</p>)}
      {data && (
        <div className="mt-3 overflow-auto rounded-xl border border-line" data-testid="compare-table">
          <table className="w-full text-left text-[13px]">
            <caption className="sr-only">Station comparison</caption>
            <thead className="bg-card-2 text-ink-2">
              <tr><th scope="col" className="px-3 py-2">Measure</th>{data.map(s => <th key={s.gauge_id} scope="col" className="px-3 py-2 text-ink"><a className={`underline underline-offset-2 ${focusRing}`} href={`/stations?station=${s.gauge_id}`}>{s.station_name}</a> <span className="font-normal text-ink-2">({s.gauge_id})</span></th>)}</tr>
            </thead>
            <tbody>
              {rows.map(([label, f]) => (
                <tr key={label} className="border-t border-line/70"><th scope="row" className="px-3 py-1.5 font-normal text-ink-2">{label}</th>{data.map(s => <td key={s.gauge_id} className="px-3 py-1.5 text-ink tabular-nums">{f(s)}</td>)}</tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Section>
  )
}

function LevelTrends({ stations }: { stations: StationItem[] }) {
  const [g, setG] = useState('739')
  return (
    <div className="space-y-3">
      <label className="block max-w-md text-[12.5px] text-ink-2">River levels at
        <select className={`mt-1 h-10 w-full rounded-lg border border-line-strong bg-card px-3 text-[14px] text-ink ${focusRing}`} value={g} onChange={e => setG(e.target.value)} data-testid="an-level-station">
          {stations.map(s => <option key={s.gauge_id} value={s.gauge_id}>{s.station_name} · {s.state}</option>)}
        </select>
      </label>
      <StationLevels gaugeId={g} />
    </div>
  )
}

export function AnalyticsView() {
  const [a, setA] = useState<Analytics | null>(null)
  const [stations, setStations] = useState<StationItem[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  useEffect(() => {
    Promise.all([research<Analytics>('analytics'), research<{ items: StationItem[] }>('stations')]).then(([x, s]) => {
      if (x.ok) setA(x.data); else setError(x.message)
      if (s.ok) setStations(s.data.items); else setError(s.message)
    })
  }, [])
  return (
    <PlatformShell current="analytics">
      <div>
        <h1 className="font-display text-[26px] font-semibold text-ink">Historical analytics</h1>
        <p className="mt-1 max-w-[80ch] text-[14px] leading-6 text-ink-2">Patterns across all included events: how long floods lasted, how far peaks went past the danger level, when they occurred, and the rainfall around them. {a?.definition}</p>
      </div>
      <Disclaimer />
      {!a ? <LoadState error={error} label="Loading analytics…" /> : (
        <>
          <div className="grid gap-5 xl:grid-cols-2">
            <Section title="Duration above the warning level" testid="an-duration"
              sub={`Median ${days(a.duration.median_days_severe)} for severe events and ${days(a.duration.median_days_not_severe)} for the others.${a.duration.events_missing ? ` ${a.duration.events_missing} events without a duration are not counted.` : ''}`}>
              <SevereStack data={a.duration.bins} xKey="bin" testid="chart-duration" />
              <TableDisclosure><DataTable cols={[{ key: 'bin', label: 'Duration' }, ...countCols]} rows={a.duration.bins} caption="Events by duration" /></TableDisclosure>
            </Section>
            <Section title="Peak level relative to the danger level" testid="an-peak" sub={a.peak_vs_danger.note}>
              <SevereStack data={a.peak_vs_danger.bins} xKey="bin" testid="chart-peak" angle={-25} height={270} />
              <TableDisclosure><DataTable cols={[{ key: 'bin', label: 'Peak minus danger level' }, ...countCols]} rows={a.peak_vs_danger.bins} caption="Events by peak relative to danger level" /></TableDisclosure>
            </Section>
          </div>

          <Section title="Rainfall around recorded events" testid="an-rainfall" sub={a.rainfall.note}>
            <DataTable testid="rainfall-table" caption="Median rainfall by window"
              cols={[{ key: 'w', label: 'Window' }, { key: 's', label: 'Median, events that reached the danger level', num: true }, { key: 'n', label: 'Median, events that did not', num: true }, { key: 'k', label: 'Events with a value', num: true }]}
              rows={(Object.keys(W_LABEL) as Array<keyof typeof W_LABEL>).map(w => ({ w: W_LABEL[w], s: n2(a.rainfall.windows[w].severe_median_mm, 'mm'), n: n2(a.rainfall.windows[w].not_severe_median_mm, 'mm'), k: fmt(a.rainfall.windows[w].events_with_value) }))} />
            <p className="mt-3 rounded-xl border border-line-strong bg-card-2 px-3 py-2 text-[13px] leading-5 text-ink" data-testid="an-timing-caveat">{a.rainfall.timing_caveat}</p>
            <p className="mt-2 text-[12.5px] text-ink-2">Source: {a.rainfall.source}. Historical, not live.</p>
          </Section>

          <div className="grid gap-5 xl:grid-cols-2">
            <Section title="Share of included events that reached the danger level, by month" testid="an-season" sub="January to May and December have few included events (17–44 each), so their shares are less certain; see the table for counts.">
              <SimpleBars rows={a.seasonality.map(r => ({ month: r.month, share: r.severe_share === null ? null : Math.round(r.severe_share * 1000) / 10 }))} xKey="month" yKey="share" name="Share severe" unit="%" testid="chart-season-share" />
              <TableDisclosure><DataTable cols={[{ key: 'month', label: 'Month' }, ...countCols]} rows={a.seasonality} caption="Share severe by month" /></TableDisclosure>
            </Section>
            <Section title="Included events per year" testid="an-years" sub="Yearly counts depend on how many gauges were reporting.">
              <SevereStack data={a.by_year} xKey="year" testid="chart-years" tickEvery={4} />
              <TableDisclosure><DataTable cols={[{ key: 'year', label: 'Year' }, ...countCols]} rows={a.by_year} caption="Included events by year" maxH="max-h-[20rem]" /></TableDisclosure>
            </Section>
          </div>

          <div className="grid gap-5 xl:grid-cols-2">
            <Section title="By basin" testid="an-basins"><DataTable cols={[{ key: 'basin', label: 'Basin' }, ...countCols]} rows={a.by_basin} caption="By basin" maxH="max-h-[24rem]" /></Section>
            <Section title="By station type" testid="an-types" sub="Reservoir levels are operating levels, so their events are counted here but reservoirs have no station rate.">
              <DataTable cols={[{ key: 'station_type', label: 'Station type', render: (r: any) => TYPE_LABEL[r.station_type] }, ...countCols]} rows={a.by_station_type} caption="By station type" />
            </Section>
          </div>
        </>
      )}
      {stations && <CompareTool stations={stations} />}
      {stations && <LevelTrends stations={stations} />}
    </PlatformShell>
  )
}
