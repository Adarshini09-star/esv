'use client'

/**
 * 24-hour river-level prediction (/forecast). For a gauge and a past date, the trained model's prediction for the next
 * 08:00 IST reading, beside simple baselines and the level actually recorded. A prediction appears only when the API
 * returned one from the trained, hash-checked model; otherwise the API's reason is shown and no number is invented.
 * Model status, readiness and the untrained tasks stay in the API (/forecast/meta, /forecast/readiness) and the
 * documentation (docs/forecast/); this page shows only the working model.
 */
import { useEffect, useMemo, useState } from 'react'
import { forecastApi, issueTimeFor, ForecastMeta, ForecastStation, InputKind, InputRec, Inputs, LevelPrediction, Unavailable } from '@/lib/forecast-api'
import { FloodRiskAssessment } from './flood-risk-assessment'
import { ExperimentalTag, LevelModelSummary } from './level-evaluation'
import { PlatformShell, focusRing } from './shell'
import { DataTable, LoadState, NA, Section } from './ui'

const HORIZON = 24 as const
const KIND_LABEL: Record<InputKind, string> = {
  observed_level: 'Observed river level (CWC)', historical_rainfall_iped: 'Historical rainfall (IPED)', forecast_rainfall: 'Forecast rainfall',
  manual_scenario: 'Manually entered scenario', static_catchment: 'Static catchment attribute', station_metadata: 'Station metadata', calendar: 'Calendar',
}
const STATUS_LABEL: Record<string, string> = { available: 'Available', not_installed: 'Not installed here', not_received: 'Not received', validated: 'Validated' }
const REASON: Record<string, string> = {
  observations_unavailable: 'River-level readings are not available here.', model_not_trained: 'The model is not available here.',
  no_issue_reading: 'No reading to start from.', issue_reading_not_good: 'Unreliable reading.', datum_inconsistent: 'Reference level uncertain.',
  rainfall_unavailable: 'No rainfall data.',
}
const TYPE: Record<string, string> = { river: 'River gauge', reservoir: 'Reservoir', barrage: 'Barrage', unknown: 'Type not established' }
const input = `mt-1 h-10 w-full rounded-lg border border-line-strong bg-card px-3 text-[14px] text-ink ${focusRing}`
const fmt = (v: InputRec['value']) => (v === null ? null : typeof v === 'number' ? (Number.isInteger(v) ? String(v) : v.toFixed(Math.abs(v) < 1 ? 4 : 2)) : String(v))
const m2 = (v: number | null) => (v === null ? null : `${v.toFixed(2)} m`)

type Probe = Unavailable | LevelPrediction | null | string            // string: 'loading' or a message
const isPrediction = (p: Probe): p is LevelPrediction => !!p && typeof p === 'object' && p.prediction !== null

function KindTag({ kind }: { kind: InputKind }) {
  return <span data-kind={kind} className="whitespace-nowrap rounded-md border border-line px-1.5 py-0.5 text-[11.5px] text-ink-2">{KIND_LABEL[kind]}</span>
}

function PredictionResult({ p }: { p: LevelPrediction }) {
  const rows = [{ k: 'Reading at issue time (observed)', v: p.issue_level_m }, ...p.baselines.map(b => ({ k: b.name, v: b.level_m })),
    { k: 'Model prediction', v: p.prediction.level_m }, { k: 'Level actually recorded (observed)', v: p.recorded_level_m }]
  return (
    <div data-testid="forecast-level-result">
      <p className="mt-1 font-display text-[26px] font-semibold text-ink">{m2(p.prediction.level_m)}</p>
      <p className="text-[13px] text-ink-2">Model prediction for 08:00 IST on {p.prediction.target_time.slice(0, 10)} ({p.prediction.change_m >= 0 ? '+' : ''}{p.prediction.change_m.toFixed(2)} m). One scheduled reading, not the highest level of the day.</p>
      <div className="mt-3"><DataTable caption="Prediction, baselines and the recorded level" cols={[{ key: 'k', label: 'Value' }, { key: 'v', label: 'Level', num: true, render: (r: any) => m2(r.v) ?? <NA text="not recorded" /> }]} rows={rows} /></div>
      <p className="mt-2 text-[12.5px] text-ink-2">{p.in_sample ? 'This date is inside the years the model learned from, so a close match is expected.' : p.period === 'test' ? 'This date is in the held-out test years (2016–2020), which the model never saw.' : 'This date is outside the years used for fitting and testing.'} Warning level: {m2(p.warning_level_m) ?? 'not comparable'}.</p>
      {p.warnings.length > 0 && <ul className="mt-1 list-disc pl-5 text-[12.5px] text-ink">{p.warnings.map(w => <li key={w}>{w}</li>)}</ul>}
    </div>
  )
}

export function ForecastView() {
  const [meta, setMeta] = useState<ForecastMeta | null>(null)
  const [stations, setStations] = useState<ForecastStation[] | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [q, setQ] = useState('')
  const [gauge, setGauge] = useState('')
  const [issueDate, setIssueDate] = useState('')
  const [inputs, setInputs] = useState<Inputs | null | string>(null)
  const [probe, setProbe] = useState<Probe>(null)

  useEffect(() => {
    Promise.all([forecastApi.meta(), forecastApi.stations()]).then(([m, s]) => {
      if (!m.ok) return setErr(m.message)
      if (!s.ok) return setErr(s.message)
      setMeta(m.data); setStations(s.data.stations)
    })
  }, [])

  const st = useMemo(() => stations?.find(s => s.gauge_id === gauge) ?? null, [stations, gauge])
  const shown = useMemo(() => {
    const t = q.trim().toLowerCase()
    return (stations ?? []).filter(s => s.gauge_id === gauge || !t || [s.station_name, s.river, s.state, s.gauge_id].some(v => (v ?? '').toLowerCase().includes(t)))
  }, [stations, q, gauge])

  useEffect(() => { if (st) setIssueDate(st.latest_event_1991_2020 ?? '2019-08-01') }, [st])   // default: the gauge's latest recorded flood

  useEffect(() => {
    if (!gauge || !/^\d{4}-\d{2}-\d{2}$/.test(issueDate)) return
    let stale = false                                       // a newer date or gauge replaces these answers
    setInputs(null); setProbe('loading')
    const issueTime = issueTimeFor(issueDate)                // one validated timestamp for every request
    forecastApi.inputs(gauge, issueTime).then(r => { if (!stale) setInputs(r.ok ? r.data : r.message) })
    forecastApi.probe('level', gauge, issueTime, HORIZON).then(r => {
      if (!stale) setProbe(r.ok ? r.data : r.body?.prediction === null ? (r.body as Unavailable) : r.message)
    })
    return () => { stale = true }
  }, [gauge, issueDate])

  const model = meta?.models.find(m => m.task === 'level' && m.horizon_h === HORIZON)
  const inp = typeof inputs === 'object' && inputs ? inputs : null

  return (
    <PlatformShell current="forecast">
      <div>
        <h1 className="flex flex-wrap items-center gap-3 font-display text-[26px] font-semibold text-ink">Flood Forecasting Research <ExperimentalTag /></h1>
        <p className="mt-1 max-w-[85ch] text-[14px] leading-6 text-ink-2">
          Choose a gauge and a past date. The 24-hour river-level model predicts the river level at the 08:00 IST reading the next morning, and the page shows that
          prediction beside simple baselines and the level that was actually recorded. Predictions are research results for historical dates (1991–2023).
        </p>
      </div>

      {!meta || !stations ? <LoadState error={err} label="Loading…" /> : !model?.trained ? (
        <p className="rounded-xl border border-line bg-card px-4 py-3 text-[13.5px] text-ink" data-testid="forecast-unavailable">The 24-hour river-level model is not available in this installation.</p>
      ) : (
        <>
          <Section title="Station and date" testid="forecast-controls">
            <div className="grid gap-3 md:grid-cols-[1fr_1fr_auto]">
              <label className="block text-[12px] text-ink-2">Search
                <input className={input} value={q} onChange={e => setQ(e.target.value)} placeholder="Station, river, state or gauge id" data-testid="forecast-search" />
              </label>
              <label className="block text-[12px] text-ink-2">Gauge ({shown.length} of {stations.length})
                <select className={input} value={gauge} onChange={e => setGauge(e.target.value)} data-testid="forecast-gauge">
                  <option value="">Select a gauge…</option>
                  {shown.map(s => <option key={s.gauge_id} value={s.gauge_id}>{s.station_name} · {s.state} · gauge {s.gauge_id}</option>)}
                </select>
              </label>
              <label className="block text-[12px] text-ink-2">Issue date (08:00 IST)
                <input type="date" className={input} value={issueDate} min="1991-01-02" max="2023-12-31" disabled={!gauge}
                  onChange={e => setIssueDate(e.target.value)} data-testid="forecast-date" />
              </label>
            </div>
            {st ? (
              <dl className="mt-3 grid gap-x-6 gap-y-1 text-[13px] sm:grid-cols-2 lg:grid-cols-3" data-testid="forecast-station-info">
                <div><dt className="inline text-ink-2">River: </dt><dd className="inline text-ink">{st.river ?? <NA />}</dd></div>
                <div><dt className="inline text-ink-2">Type: </dt><dd className="inline text-ink">{TYPE[st.station_type] ?? st.station_type}{st.is_regulated ? ' (regulated)' : ''}</dd></div>
                <div><dt className="inline text-ink-2">Latest recorded flood (1991–2020): </dt><dd className="inline text-ink">{st.latest_event_1991_2020 ?? 'none'}</dd></div>
                {st.datum_suspect ? <p className="rounded-lg border border-line-strong bg-card-2 px-2 py-1 text-ink sm:col-span-2 lg:col-span-3" data-testid="forecast-datum">Datum-suspect gauge: every recorded peak sits more than 2 m above the warning level, so treat results here with extra caution.</p> : null}
                {st.is_regulated ? <p className="rounded-lg border border-line-strong bg-card-2 px-2 py-1 text-ink sm:col-span-2 lg:col-span-3">Regulated station: levels follow dam or barrage releases as well as rainfall.</p> : null}
              </dl>
            ) : <p className="mt-2 text-[13px] text-ink-2">Choose a gauge to see a prediction.</p>}
          </Section>

          {st && <FloodRiskAssessment p={isPrediction(probe) ? probe : null} pending={probe === 'loading' || probe === null} issueDate={issueDate} />}

          {st && (
            <Section title="River level at the next 08:00 reading" testid="forecast-level" aside={<ExperimentalTag />}>
              <div className="rounded-xl border border-dashed border-ink-2 bg-card-2 p-4" data-testid="forecast-level-prediction">
                <p className="text-[12.5px] font-semibold text-ink-2">Prediction for the next 24 h, issued 08:00 IST on {issueDate}</p>
                {isPrediction(probe) ? <PredictionResult p={probe} /> : <p className="mt-1 font-display text-[20px] font-semibold text-ink">No prediction</p>}
                {isPrediction(probe) ? null : probe === 'loading' ? <p className="mt-1 text-[13px] text-ink-2" role="status">Asking the model…</p>
                  : typeof probe === 'string' ? <p className="mt-1 text-[13px] text-ink" role="alert">{probe}</p>
                  : probe ? (
                    <p className="mt-1 text-[13px] leading-5 text-ink-2" data-testid="forecast-level-reason" data-code={probe.code}>
                      <span className="font-semibold text-ink">{REASON[probe.code] ?? 'Not available.'}</span> {probe.detail}
                    </p>
                  ) : null}
              </div>
            </Section>
          )}

          {st && (
            <Section title={`Inputs for ${issueDate || 'the issue date'}`} testid="forecast-inputs"
              sub={inp ? <>Issue time confirmed by the API: <span className="font-semibold text-ink" data-testid="forecast-issue-time">{inp.issue_time.replace('T', ' ').replace(':00+05:30', ' IST (+05:30)')}</span>. What was known at that time, with its source. Missing values stay missing.</>
                : 'What was known at 08:00 IST on this date, with its source. Missing values stay missing.'}>
              {typeof inputs === 'string' ? <p role="alert" className="text-[13.5px] text-ink">{inputs}</p> : !inp ? <p className="text-[13px] text-ink-2" role="status">Loading inputs…</p> : (
                <>
                  {inp.warnings.length > 0 && <ul className="mb-3 list-disc space-y-0.5 pl-5 text-[13px] text-ink" data-testid="forecast-input-warnings">{inp.warnings.map(w => <li key={w}>{w}</li>)}</ul>}
                  <DataTable caption="Inputs and provenance" testid="forecast-inputs-table" maxH="max-h-[28rem]"
                    cols={[{ key: 'name', label: 'Input' }, { key: 'value', label: 'Value', num: true, render: (r: InputRec) => fmt(r.value) ?? <NA text="missing" /> },
                      { key: 'unit', label: 'Unit' }, { key: 'kind', label: 'Type', render: (r: InputRec) => <KindTag kind={r.kind} /> },
                      { key: 'observed_at', label: 'Refers to', render: (r: InputRec) => <span className="whitespace-nowrap">{r.observed_at ?? (r.kind === 'static_catchment' || r.kind === 'station_metadata' ? 'static' : '—')}</span> },
                      { key: 'warnings', label: 'Notes', render: (r: InputRec) => r.warnings.join('; ') }]}
                    rows={inp.inputs} />
                  <p className="mt-2 text-[12px] text-ink-2">Rainfall: {meta.definitions.rainfall_window}.</p>
                </>
              )}
            </Section>
          )}

          <LevelModelSummary model={model} link={false} />

          <Section title="How the prediction is defined" testid="forecast-definitions">
            <dl className="grid gap-x-6 gap-y-2 text-[13.5px] leading-6 md:grid-cols-2">
              <div><dt className="font-semibold text-ink">Issue time</dt><dd className="text-ink-2">08:00 IST on the chosen date, using only what was known at that time.</dd></div>
              <div><dt className="font-semibold text-ink">What is predicted</dt><dd className="text-ink-2" data-testid="forecast-def-level">The river level at the next scheduled 08:00 IST manual reading, 24 hours after issue, at the same gauge. One reading, not the highest level during those 24 hours.</dd></div>
              <div><dt className="font-semibold text-ink">River readings</dt><dd className="text-ink-2">Central Water Commission manual gauge readings. Telemetry readings are kept separately and never mixed in.</dd></div>
              <div><dt className="font-semibold text-ink">Gauges</dt><dd className="text-ink-2" data-testid="forecast-def-coverage">
                {meta.cwc_coverage.available ? `${meta.cwc_coverage.gauges_with_observations} of ${meta.cwc_coverage.gauges_total} gauges have river readings. The others are in basins CWC does not publish.` : 'No river readings are installed here.'}</dd></div>
            </dl>
          </Section>

          <Section title="Data sources" testid="forecast-data">
            <DataTable caption="Datasets" testid="forecast-datasets" maxH="max-h-[40rem]"
              cols={[{ key: 'name', label: 'Dataset' }, { key: 'status', label: 'Status', render: (r: any) => STATUS_LABEL[r.status] ?? r.status }, { key: 'coverage', label: 'Coverage' },
                { key: 'as_of', label: 'Latest data', render: (r: any) => <span className="whitespace-nowrap">{r.as_of ?? '—'}</span> }]}
              rows={meta.datasets.filter(d => d.status !== 'out_of_scope' && d.kind !== 'historical_event')} />
          </Section>
        </>
      )}
    </PlatformShell>
  )
}
