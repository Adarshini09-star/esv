'use client'

/**
 * Station explorer (Stage 6 research interface, extended in Stage 8 with filters, sorting, a station map and saved reports).
 * Primary output: the station's historical severe-flood rate with its numerator and denominator.
 * Secondary output: the frozen model's experimental probability for one past event, only when the backend says
 * the event is eligible. Everything on screen comes from the backend; nothing is computed or substituted here.
 * Styling is deliberately neutral (no status colours) so no value reads as a warning state.
 */
import { useCallback, useEffect, useMemo, useState } from 'react'
import { Database, Info, Search } from 'lucide-react'
import {
  research, EventDetail, ResearchMeta, StationDetail, StationItem, StationType, Valued,
} from '@/lib/research-api'
import { cx } from '@/components/ts/ui'
import { Card, Disclaimer, LIMITATIONS_HREF, ResearchSources, linkClass } from './research-shared'
import { StationLevels } from '@/components/platform/station-levels'
import { PlatformShell } from '@/components/platform/shell'
import { StationMap } from '@/components/platform/station-map'
import { SaveReport } from '@/components/platform/save-report'
import { WeatherPanel } from '@/components/platform/weather-panel'

const TYPES: Array<StationType | 'all'> = ['all', 'river', 'reservoir', 'barrage', 'unknown']
const TYPE_LABEL: Record<StationType, string> = { river: 'River', reservoir: 'Reservoir', barrage: 'Barrage / weir', unknown: 'Unconfirmed type' }
const KIND_LABEL: Record<string, string> = {
  observed: 'Observed (INDOFLOODS)', derived: 'Derived from records', model_input: 'Frozen model input', model_estimate: 'Experimental model estimate',
  metadata: 'Station metadata', unavailable: 'Not available', not_applicable: 'Not applicable',
}

const pct = (v: number | null | undefined) => (v === null || v === undefined ? null : `${(v * 100).toFixed(1)}%`)
const num = (v: number | null | undefined, d = 2, unit = '') => (v === null || v === undefined ? null : `${v.toFixed(d)}${unit ? ` ${unit}` : ''}`)

function Missing({ text = 'Not available' }: { text?: string }) {
  return <span className="italic text-ink-3" data-missing="true">{text}</span>
}

function Kind({ v }: { v: { kind: string } }) {
  return <span className="ml-2 rounded-md border border-line px-1.5 py-0.5 text-[11px] font-medium text-ink-3" data-kind={v.kind}>{KIND_LABEL[v.kind] ?? v.kind}</span>
}

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="grid grid-cols-1 gap-x-3 gap-y-0.5 border-t border-line/70 py-2 text-[13.5px] first:border-t-0 sm:grid-cols-[minmax(9rem,14rem)_1fr] sm:gap-y-3">
      <dt className="text-ink-2">{label}</dt>
      <dd className="text-ink">{children}</dd>
    </div>
  )
}

function ValueRow({ label, v, fmt }: { label: string; v: Valued<any>; fmt?: (x: any) => string | null }) {
  const shown = v.value === null ? null : fmt ? fmt(v.value) : String(v.value)
  return (
    <Row label={label}>
      {shown === null ? <Missing text={v.note ?? 'Not available'} /> : <span className="tabular-nums">{shown}</span>}
      <Kind v={v} />
    </Row>
  )
}

// ------------------------------------------------------------------ station picker

type SortKey = 'state' | 'name' | 'rate_desc' | 'rate_asc' | 'events_desc'
const SORTS: Array<[SortKey, string]> = [['state', 'State, then name'], ['name', 'Station name'], ['rate_desc', 'Historical rate, highest first'], ['rate_asc', 'Historical rate, lowest first'], ['events_desc', 'Most recorded events']]
const selectCls = 'h-9 w-full rounded-lg border border-line-strong bg-card px-2 text-[13px] text-ink focus-visible:outline focus-visible:outline-2 focus-visible:outline-ink'

function rateLine(i: StationItem) {
  if (i.rate_basis === 'station') return `${pct(i.historical_rate)} severe (${i.severe_events} of ${i.included_events})`
  if (i.rate_basis === 'national_average') return 'Fewer than 3 included events: national average applies'
  if (i.rate_basis === 'not_applicable') return 'Reservoir: rate not applicable'
  return 'No danger level published: rate not available'
}

function StationPicker({ items, selected, onSelect }: { items: StationItem[]; selected: string | null; onSelect: (id: string) => void }) {
  const [q, setQ] = useState('')
  const [t, setT] = useState<StationType | 'all'>('all')
  const [state, setState] = useState('all')
  const [basin, setBasin] = useState('all')
  const [withModel, setWithModel] = useState(false)
  const [sort, setSort] = useState<SortKey>('state')
  const states = useMemo(() => Array.from(new Set(items.map(i => i.state).filter(Boolean))).sort(), [items])
  const basins = useMemo(() => Array.from(new Set(items.map(i => i.basin).filter((x): x is string => !!x))).sort(), [items])
  const shown = useMemo(() => {
    const s = q.trim().toLowerCase()
    const f = items.filter(i => (t === 'all' || i.station_type === t) && (state === 'all' || i.state === state) && (basin === 'all' || i.basin === basin) &&
      (!withModel || i.eligible_events > 0) && (!s || `${i.station_name} ${i.river} ${i.state} ${i.basin ?? ''} ${i.gauge_id}`.toLowerCase().includes(s)))
    const own = (i: StationItem) => (i.rate_basis === 'station' ? i.historical_rate : null)
    const byRate = (dir: 1 | -1) => (a: StationItem, b: StationItem) => {
      const x = own(a), y = own(b)
      if (x === null && y === null) return a.station_name.localeCompare(b.station_name)
      if (x === null) return 1
      if (y === null) return -1            // stations without their own rate always sort last, never as 0
      return dir * (x - y)
    }
    const cmp: Record<SortKey, (a: StationItem, b: StationItem) => number> = {
      state: () => 0, name: (a, b) => a.station_name.localeCompare(b.station_name),
      rate_desc: byRate(-1), rate_asc: byRate(1), events_desc: (a, b) => b.recorded_events - a.recorded_events,
    }
    return sort === 'state' ? f : [...f].sort(cmp[sort])
  }, [items, q, t, state, basin, withModel, sort])
  return (
    <div className="flex min-h-0 flex-1 flex-col gap-3" data-testid="station-picker">
      <label className="relative block">
        <span className="sr-only">Search stations</span>
        <Search size={15} className="absolute left-3 top-3 text-ink-2" aria-hidden />
        <input value={q} onChange={e => setQ(e.target.value)} placeholder="Search station, river, state, basin or gauge id"
          className="h-10 w-full rounded-xl border border-line-strong bg-card pl-9 pr-3 text-[13.5px] text-ink outline-none focus:border-ink-2" data-testid="station-search" />
      </label>
      <div className="flex flex-wrap gap-1.5" role="group" aria-label="Filter by station type">
        {TYPES.map(x => (
          <button key={x} onClick={() => setT(x)} aria-pressed={t === x}
            className={cx('rounded-lg border px-2.5 py-1 text-[12px] font-semibold', t === x ? 'border-ink bg-ink text-card' : 'border-line-strong bg-card text-ink-2 hover:text-ink')}>
            {x === 'all' ? 'All types' : TYPE_LABEL[x]}
          </button>
        ))}
      </div>
      <div className="grid grid-cols-2 gap-2">
        <label className="text-[12px] text-ink-2">State
          <select value={state} onChange={e => setState(e.target.value)} className={selectCls} data-testid="filter-state">
            <option value="all">All states</option>{states.map(x => <option key={x} value={x}>{x}</option>)}
          </select>
        </label>
        <label className="text-[12px] text-ink-2">Basin
          <select value={basin} onChange={e => setBasin(e.target.value)} className={selectCls} data-testid="filter-basin">
            <option value="all">All basins</option>{basins.map(x => <option key={x} value={x}>{x}</option>)}
          </select>
        </label>
        <label className="col-span-2 text-[12px] text-ink-2">Sort
          <select value={sort} onChange={e => setSort(e.target.value as SortKey)} className={selectCls} data-testid="sort-stations">
            {SORTS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
          </select>
        </label>
        <label className="col-span-2 flex items-center gap-2 text-[12.5px] text-ink">
          <input type="checkbox" checked={withModel} onChange={e => setWithModel(e.target.checked)} className="h-4 w-4 accent-[var(--ts-forest)]" data-testid="filter-model" />
          Only stations with experimental estimates
        </label>
      </div>
      <p className="text-[12px] text-ink-2" aria-live="polite" data-testid="station-count">{shown.length} of {items.length} stations</p>
      <ul className="min-h-0 max-h-[40vh] flex-1 space-y-1 overflow-y-auto pr-1 lg:max-h-none" aria-label="Stations" data-testid="station-list">
        {shown.map(i => (
          <li key={i.gauge_id}>
            <button onClick={() => onSelect(i.gauge_id)} aria-current={selected === i.gauge_id ? 'true' : undefined} data-station={i.gauge_id}
              className={cx('w-full rounded-xl border px-3 py-2 text-left', selected === i.gauge_id ? 'border-ink bg-card-2' : 'border-transparent hover:border-line hover:bg-card-2')}>
              <span className="block text-[13.5px] font-semibold text-ink">{i.station_name}</span>
              <span className="block text-[12px] text-ink-2">{i.river} · {i.state} · gauge {i.gauge_id}</span>
              <span className="mt-0.5 block text-[11.5px] text-ink-2">{TYPE_LABEL[i.station_type]} · {i.recorded_events} recorded event{i.recorded_events === 1 ? '' : 's'}</span>
              <span className="block text-[11.5px] text-ink-2" data-testid="station-rate-line">{rateLine(i)}</span>
            </button>
          </li>
        ))}
        {shown.length === 0 && <li className="px-3 py-2 text-[13px] text-ink-2">No stations match these filters.</li>}
      </ul>
    </div>
  )
}

// ------------------------------------------------------------------ station panels

function Classification({ d, label }: { d: StationDetail; label: string }) {
  const c = d.classification
  return (
    <Card title={label} testid="station-classification" aside={<span className="text-[12.5px] font-semibold text-ink-2" data-testid="station-type">{TYPE_LABEL[c.station_type]}</span>}>
      <p className="text-[13.5px] leading-6 text-ink">{c.type_text}</p>
      <dl className="mt-3">
        <Row label="Basis">{c.basis}</Row>
        <Row label="Evidence">{c.justification}</Row>
        <Row label="Confidence">{c.confidence}</Row>
        <Row label="Metadata version">station metadata v2{c.previous_type !== c.station_type ? ` (changed from ${TYPE_LABEL[c.previous_type as StationType] ?? c.previous_type})` : ''}</Row>
        {c.sources.length > 0 && (
          <Row label="Sources">
            <ul className="space-y-0.5">{c.sources.map(s => <li key={s} className="break-all">{s.startsWith('http') ? <a className="underline" href={s} target="_blank" rel="noreferrer">{s}</a> : s}</li>)}</ul>
          </Row>
        )}
      </dl>
    </Card>
  )
}

function HistoryRate({ d, meta }: { d: StationDetail; meta: ResearchMeta }) {
  const h = d.history; const L = meta.config.labels
  const big = pct(h.rate.value)
  return (
    <Card title={L.historical_rate} testid="historical-rate" aside={<span className="text-[12px] text-ink-2">Primary output · historical observation</span>}>
      <div className="flex flex-wrap items-end gap-x-6 gap-y-2">
        <p className="font-display text-[44px] font-semibold leading-none text-ink tabular-nums" data-testid="rate-value">
          {big ?? <Missing text={h.basis === 'not_applicable' ? 'Not applicable' : 'Not available'} />}
        </p>
        <div className="text-[13.5px] text-ink-2">
          {h.basis === 'station' && <p data-testid="rate-basis">Station record: <b className="text-ink">{h.severe_events} of {h.included_events}</b> included events reached the danger level</p>}
          {h.basis === 'national_average' && <p data-testid="rate-basis"><b className="text-ink">National average</b> ({meta.national_prior.severe_events} of {meta.national_prior.events} events at {meta.national_prior.stations} stations). This is not this station's own rate.</p>}
          {h.period && <p>Period {h.period[0]} to {h.period[1]}</p>}
        </div>
      </div>
      {h.rate.note && h.basis !== 'station' && <p className="mt-3 text-[13px] text-ink-2" data-testid="rate-note">{h.rate.note}</p>}
      <p className="mt-2 text-[12.5px] text-ink-3">{meta.config.definitions.historical_rate} {meta.config.definitions.recorded_event}</p>
      <h3 className="mb-1 mt-3 text-[13px] font-semibold text-ink">{L.earlier_events}</h3>
      <dl data-testid="earlier-events">
        <Row label="Recorded at this gauge">{h.recorded_events}{h.shares_record_with && ` (shares a record with gauge ${h.shares_record_with}, same physical station)`}</Row>
        <Row label="Included in the rate">{h.included_events}</Row>
        <Row label="Without a danger level">{h.events_without_danger_level}</Row>
        <Row label="Excluded by data-quality review">
          {h.excluded_events === 0 ? '0' : (
            <ul>{Object.entries(h.excluded_by_reason).map(([k, v]) => <li key={k}>{v} · {k}</li>)}</ul>
          )}
        </Row>
      </dl>
    </Card>
  )
}

function Availability({ d, label }: { d: StationDetail; label: string }) {
  const s = d.station
  return (
    <Card title={label} testid="data-availability">
      <dl>
        <ValueRow label="Warning level" v={s.warning_level_m} fmt={(x: number) => num(x, 2, 'm')} />
        <ValueRow label="Danger level" v={s.danger_level_m} fmt={(x: number) => num(x, 2, 'm')} />
        <Row label="Level record (inventory)">{s.record_start || '—'} to {s.record_end || '—'}</Row>
        <Row label="Experimental probabilities">
          {d.experimental_model.shown_for_station_type
            ? `${d.experimental_model.events_with_probability} of ${d.events.length} recorded events meet every eligibility condition`
            : <span data-testid="no-model-for-type">{d.experimental_model.note}</span>}
        </Row>
        <Row label="Live data">None. All values are historical records or estimates for past events.</Row>
      </dl>
    </Card>
  )
}

function EventsTable({ d, selected, onSelect }: { d: StationDetail; selected: string | null; onSelect: (id: string) => void }) {
  const [order, setOrder] = useState<'start_asc' | 'start_desc' | 'peak_desc'>('start_asc')
  const rows = useMemo(() => {
    const r = [...d.events]
    if (order === 'start_desc') r.reverse()
    if (order === 'peak_desc') r.sort((a, b) => (b.peak_level_m ?? -Infinity) - (a.peak_level_m ?? -Infinity))   // missing peaks last, not 0
    return r
  }, [d.events, order])
  if (d.events.length === 0) return <Card title="Recorded events"><p className="text-[13.5px] text-ink-2">No events are recorded for this station.</p></Card>
  return (
    <Card title="Recorded events" testid="events-table" aside={
      <label className="flex items-center gap-2 text-[12px] text-ink-2">Order
        <select value={order} onChange={e => setOrder(e.target.value as typeof order)} className="h-8 rounded-lg border border-line-strong bg-card px-2 text-[12.5px] text-ink" data-testid="events-order">
          <option value="start_asc">Oldest first</option><option value="start_desc">Newest first</option><option value="peak_desc">Highest peak level</option>
        </select>
      </label>}>
      <div className="max-h-[22rem] overflow-auto rounded-xl border border-line">
        <table className="w-full text-left text-[13px]">
          <thead className="sticky top-0 bg-card-2 text-ink-2">
            <tr><th className="px-3 py-2">Event</th><th className="px-3 py-2">Start</th><th className="px-3 py-2">Peak level</th><th className="px-3 py-2">Reached danger level</th><th className="px-3 py-2">Data quality</th><th className="px-3 py-2">Experimental probability</th></tr>
          </thead>
          <tbody>
            {rows.map(e => (
              <tr key={e.event_id} onClick={() => onSelect(e.event_id)} data-event={e.event_id}
                className={cx('cursor-pointer border-t border-line/70', selected === e.event_id ? 'bg-card-2' : 'hover:bg-card-2/60')}>
                <td className="px-3 py-1.5"><button className="underline-offset-2 hover:underline" onClick={() => onSelect(e.event_id)}>{e.event_id}</button></td>
                <td className="px-3 py-1.5 tabular-nums">{e.start_date}</td>
                <td className="px-3 py-1.5 tabular-nums">{e.peak_level_m === null ? <Missing /> : `${e.peak_level_m.toFixed(2)} m`}</td>
                <td className="px-3 py-1.5">{e.severe === null ? <Missing text="Undetermined" /> : e.severe ? 'Yes' : 'No'}</td>
                <td className="px-3 py-1.5">{e.excluded ? 'Excluded' : 'Included'}</td>
                <td className="px-3 py-1.5">{e.probability_available ? 'Available' : <span className="text-ink-2">Not shown</span>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  )
}

// ------------------------------------------------------------------ event panels

function Explanation({ m }: { m: EventDetail['experimental_model'] }) {
  if (!m.explanation) return null
  const max = Math.max(0.5, ...m.explanation.map(x => Math.abs(x.logodds_shift)))
  return (
    <div className="mt-4" data-testid="explanation">
      <p className="text-[13px] font-semibold text-ink">What moved this estimate (statistical association, not cause)</p>
      <ul className="mt-2 space-y-1.5">
        {m.explanation.map(x => {
          const w = `${(Math.abs(x.logodds_shift) / max) * 50}%`
          return (
            <li key={x.group} className="grid grid-cols-[1fr_5.5rem] items-center gap-x-3 gap-y-1 text-[13px] sm:grid-cols-[minmax(10rem,16rem)_1fr_5.5rem]">
              <span className="col-span-2 text-ink-2 sm:col-span-1">{x.label}</span>
              <span className="relative h-3 rounded bg-card-2" aria-hidden>
                <span className="absolute left-1/2 top-0 h-3 w-px bg-ink-3" />
                <span className="absolute top-0 h-3 rounded bg-ink-2/70" style={x.logodds_shift >= 0 ? { left: '50%', width: w } : { right: '50%', width: w }} />
              </span>
              <span className="tabular-nums text-ink">{x.logodds_shift >= 0 ? 'raised' : 'lowered'} {Math.abs(x.logodds_shift).toFixed(2)}</span>
            </li>
          )
        })}
      </ul>
      <p className="mt-2 text-[12px] text-ink-3">{m.explanation_note}</p>
    </div>
  )
}

function AboutEstimate() {
  return (
    <details className="group mt-3 text-[13px]" data-testid="about-estimate">
      <summary className="inline-flex cursor-pointer list-none items-center gap-1.5 font-semibold text-ink-2 underline underline-offset-2 hover:text-ink focus-visible:rounded focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink [&::-webkit-details-marker]:hidden"
        data-testid="about-estimate-toggle">
        <Info size={14} aria-hidden />About this estimate
      </summary>
      <div className="mt-2 rounded-xl border border-line bg-card-2 px-4 py-3 leading-6 text-ink" data-testid="about-estimate-body">
        <ul className="list-disc space-y-1 pl-5">
          <li>It comes from a frozen logistic-regression research model, not retrained or adjusted.</li>
          <li>It reflects statistical associations in previously recorded flood events, not causes.</li>
          <li>It is conditional on the warning level already having been reached.</li>
          <li>It does not predict whether or when a future flood will occur.</li>
          <li>It uses historical data, not live rainfall or live gauge observations.</li>
          <li>Events from before 2016 were used to fit the model, so their estimates are in-sample; the label at the top of this card says which applies here.</li>
        </ul>
        <p className="mt-2 text-ink-2"><a href={LIMITATIONS_HREF} className={linkClass} data-testid="about-estimate-more">Model methodology &amp; limitations</a></p>
      </div>
    </details>
  )
}

function EventPanel({ e, meta }: { e: EventDetail; meta: ResearchMeta }) {
  const o = e.observed; const m = e.experimental_model; const L = meta.config.labels
  return (
    <div className="space-y-4" data-testid="event-panel">
      <Card title={`Event ${e.event_id} · ${e.station_name}`} testid="event-observed" aside={
        <span className="flex flex-wrap items-center gap-3"><span className="text-[12px] text-ink-2">{e.model_period.text}</span><SaveReport kind="event" targetId={e.event_id} /></span>}>
        <dl>
          <ValueRow label="Start (warning level crossed)" v={o.start_date} />
          <ValueRow label="End" v={o.end_date} />
          <ValueRow label="Duration" v={o.duration_days} fmt={(x: number) => `${x} days`} />
          <ValueRow label="Peak level" v={o.peak_level_m} fmt={(x: number) => num(x, 2, 'm')} />
          <ValueRow label="Peak date" v={o.peak_date} />
          <ValueRow label="Warning / danger level" v={o.warning_level_m} fmt={(x: number) => `${x.toFixed(2)} m / ${o.danger_level_m.value === null ? 'none published' : `${o.danger_level_m.value.toFixed(2)} m`}`} />
          <ValueRow label="Reached danger level" v={o.reached_danger_level} fmt={(x: boolean) => (x ? 'Yes' : 'No')} />
          <ValueRow label="Peak discharge" v={o.peak_discharge_cumec} fmt={(x: number) => `${x.toFixed(0)} m³/s`} />
          <ValueRow label="Flood type published by INDOFLOODS" v={o.published_flood_type} />
          <Row label="Data-quality review">{e.data_quality.text} ({e.data_quality.version}{e.data_quality.excluded ? ', excluded from statistics' : ''})</Row>
        </dl>
      </Card>

      <Card title={L.rainfall} testid="rainfall-context" aside={<span className="text-[12px] font-semibold text-ink-2" data-testid="rain-not-live">Historical, not live</span>}>
        <dl>
          {(['T1d', 'T3d', 'T7d', 'T10d'] as const).map(k => (
            <ValueRow key={k} label={{ T1d: '1-day window', T3d: '3-day total', T7d: '7-day total', T10d: '10-day total' }[k]} v={e.rainfall.values[k]} fmt={(x: number) => `${x.toFixed(1)} mm`} />
          ))}
          <Row label="Source">{e.rainfall.source} — {e.rainfall.availability}</Row>
          <Row label="Accumulation window">{e.rainfall.windows}</Row>
        </dl>
        <p className="mt-3 rounded-xl border border-line-strong bg-card-2 px-3 py-2 text-[13px] leading-5 text-ink" data-testid="timing-caveat">{e.rainfall.timing_caveat}</p>
      </Card>

      <Card title={L.model_probability} testid="model-probability" aside={<span className="text-[12px] text-ink-2">Secondary output · experimental</span>}>
        <p className="mb-4 rounded-xl border-2 border-ink/70 bg-card-2 px-4 py-2.5 text-[14.5px] font-semibold leading-6 text-ink"
          data-testid="period-statement" data-sample={e.model_period.sample}>{e.model_period.statement}</p>
        {m.eligible && m.probability && m.shown_alongside ? (
          <>
            <div className="grid gap-4 sm:grid-cols-2">
              <div className="rounded-xl border border-line p-3" data-testid="history-at-event">
                <p className="text-[12.5px] text-ink-2">{L.historical_rate} when this event began</p>
                <p className="font-display text-[28px] font-semibold text-ink tabular-nums">{pct(m.shown_alongside.historical_rate_at_event)}</p>
                <p className="text-[12.5px] text-ink-3">from {m.shown_alongside.earlier_events} earlier completed events at this station · historical observation</p>
              </div>
              <div className="rounded-xl border border-dashed border-ink-3 p-3" data-testid="probability">
                <p className="text-[12.5px] text-ink-2">Experimental model estimate for this past event</p>
                <p className="font-display text-[28px] font-semibold text-ink tabular-nums" data-testid="probability-value">{pct(m.probability.value)}</p>
                <p className="text-[12.5px] text-ink-3">{m.probability.note}</p>
              </div>
            </div>
            <Explanation m={m} />
          </>
        ) : (
          <div data-testid="no-probability">
            <p className="text-[13.5px] text-ink">No experimental probability is shown for this event.</p>
            <ul className="mt-2 list-disc space-y-1 pl-5 text-[13px] text-ink-2" data-testid="ineligible-reasons">{m.reasons.map(r => <li key={r}>{r}</li>)}</ul>
          </div>
        )}
        <dl className="mt-4 border-t border-line pt-3">
          <Row label="Conditional on the warning level"><span data-testid="conditional-note">{meta.config.model_text.conditional}</span></Row>
          <Row label="Association, not causation"><span data-testid="association-note">{meta.config.model_text.association}</span></Row>
        </dl>
        <AboutEstimate />
      </Card>
    </div>
  )
}

// ------------------------------------------------------------------ page

function readParam(k: string) {
  if (typeof window === 'undefined') return null
  return new URLSearchParams(window.location.search).get(k)
}

export function ResearchView() {
  const [meta, setMeta] = useState<ResearchMeta | null>(null)
  const [stations, setStations] = useState<StationItem[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [sid, setSid] = useState<string | null>(null)
  const [eid, setEid] = useState<string | null>(null)
  const [detail, setDetail] = useState<{ id: string; r: Awaited<ReturnType<typeof research<StationDetail>>> } | null>(null)
  const [event, setEvent] = useState<{ id: string; r: Awaited<ReturnType<typeof research<EventDetail>>> } | null>(null)

  useEffect(() => {
    setSid(readParam('station')); setEid(readParam('event'))
    Promise.all([research<ResearchMeta>('meta'), research<{ items: StationItem[] }>('stations')]).then(([m, s]) => {
      if (m.ok) setMeta(m.data); else setError(m.message)
      if (s.ok) setStations(s.data.items); else setError(s.message)
    })
  }, [])

  const push = useCallback((station: string | null, ev: string | null) => {
    const url = new URL(window.location.href)
    if (station) url.searchParams.set('station', station); else url.searchParams.delete('station')
    if (ev) url.searchParams.set('event', ev); else url.searchParams.delete('event')
    window.history.replaceState(null, '', url)
  }, [])

  const selectStation = (id: string) => { setSid(id); setEid(null); push(id, null) }
  const selectEvent = (id: string) => { setEid(id); push(sid, id) }

  useEffect(() => {
    if (!sid) return
    let c = false
    research<StationDetail>(`stations/${encodeURIComponent(sid)}`).then(r => { if (!c) setDetail({ id: sid, r }) })
    return () => { c = true }
  }, [sid])
  useEffect(() => {
    if (!eid) { setEvent(null); return }
    let c = false
    research<EventDetail>(`events/${encodeURIComponent(eid)}`).then(r => { if (!c) setEvent({ id: eid, r }) })
    return () => { c = true }
  }, [eid])

  return (
    <PlatformShell current="stations">
      <Disclaimer />
      {error && <p role="alert" className="rounded-xl border border-ink/60 bg-card px-4 py-3 text-[13.5px] text-ink" data-testid="load-error">Research data could not be loaded: {error}. No values are shown.</p>}

      <div className="grid gap-5 lg:grid-cols-[22rem_1fr]">
        <aside className="flex flex-col rounded-2xl border border-line bg-card p-4 lg:sticky lg:top-4 lg:h-[calc(100vh-2rem)]" aria-label="Station explorer">
          <h2 className="mb-3 flex items-center gap-2 font-display text-[16px] font-semibold text-ink"><Database size={16} aria-hidden />Stations</h2>
          {stations ? <StationPicker items={stations} selected={sid} onSelect={selectStation} /> : <p className="text-[13px] text-ink-2">{error ? 'Unavailable' : 'Loading stations...'}</p>}
        </aside>

        <div className="min-w-0 space-y-5">
          {!sid && meta && (
            <section className="rounded-2xl border border-line bg-card p-6" data-testid="intro">
              <h1 className="font-display text-[24px] font-semibold text-ink">Station explorer</h1>
              <p className="mt-2 max-w-[70ch] text-[14px] leading-6 text-ink-2">
                Choose a station from the list or the map to see its historical severe-flood rate: how many of its recorded floods that crossed the warning level went on to reach the danger level.
                For eligible river stations you can open a past event to compare that rate with an experimental model estimate.
              </p>
              <p className="mt-3 text-[13px] text-ink-2">
                {meta.events_recorded} recorded events at {stations?.length} stations; {meta.events_excluded} excluded by the data-quality review.
                National average: {pct(meta.national_prior.rate)} ({meta.national_prior.severe_events} of {meta.national_prior.events} events).
              </p>
              {stations && <div className="mt-4 max-w-[720px]"><StationMap stations={stations} onSelect={selectStation} /></div>}
            </section>
          )}
          {sid && detail?.id === sid && !detail.r.ok && (
            <p role="alert" className="rounded-xl border border-ink/60 bg-card px-4 py-3 text-[13.5px] text-ink" data-testid="station-error">{detail.r.message}</p>
          )}
          {sid && meta && detail?.id === sid && detail.r.ok && (
            <>
              <div className="flex flex-wrap items-end justify-between gap-3">
                <div>
                  <h1 className="font-display text-[26px] font-semibold text-ink" data-testid="station-name">{detail.r.data.station.station_name}</h1>
                  <p className="text-[13.5px] text-ink-2">{detail.r.data.station.river} · {detail.r.data.station.basin} · {detail.r.data.station.state} · gauge {detail.r.data.station.gauge_id}</p>
                </div>
                <SaveReport kind="station" targetId={detail.r.data.station.gauge_id} />
              </div>
              <HistoryRate d={detail.r.data} meta={meta} />
              <div className="grid gap-5 xl:grid-cols-2">
                <Classification d={detail.r.data} label={meta.config.labels.station_classification} />
                <Availability d={detail.r.data} label={meta.config.labels.data_availability} />
              </div>
              <WeatherPanel gaugeId={detail.r.data.station.gauge_id} context="station" />
              <StationLevels gaugeId={detail.r.data.station.gauge_id} />
              <EventsTable d={detail.r.data} selected={eid} onSelect={selectEvent} />
              {eid && <p className="text-[13.5px]"><a className="font-semibold text-ink underline underline-offset-2" href={`/replay?event=${eid}`} data-testid="replay-link">Replay this flood reading by reading</a></p>}
              {eid && event?.id === eid && (event.r.ok ? <EventPanel e={event.r.data} meta={meta} /> :
                <p role="alert" className="rounded-xl border border-ink/60 bg-card px-4 py-3 text-[13.5px] text-ink">{event.r.message}</p>)}
            </>
          )}
          <ResearchSources meta={meta} />
        </div>
      </div>
    </PlatformShell>
  )
}
