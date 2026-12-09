'use client'

/**
 * Exceedance estimator (/predict): the V2 regression model, Exceedance (m) = Peak Flood Level - Warning Level.
 * Two input sources only, both labelled: a recorded INDOFLOODS event (historical replay) or a manually entered scenario.
 * Neither is live data. Open-Meteo weather for the chosen gauge is shown in a separate panel and is never passed to the model.
 * The model card's own numbers (including the constant baseline that beats the model on
 * physically plausible events) are shown beside every estimate.
 */
import { useEffect, useMemo, useState } from 'react'
import { Gauge, PlayCircle } from 'lucide-react'
import { v2, V2Event, V2Meta, V2Prediction, V2Station } from '@/lib/v2-api'
import { PlatformShell, focusRing } from './shell'
import { DataTable, Figure, LoadState, NA, Section } from './ui'
import { WeatherPanel } from './weather-panel'

const T = ['T1d', 'T2d', 'T3d', 'T4d', 'T5d', 'T6d', 'T7d', 'T8d', 'T9d', 'T10d'] as const
const TYPE: Record<string, string> = { river: 'River', reservoir: 'Reservoir', barrage: 'Barrage / weir', unknown: 'Unconfirmed type' }
const btn = `inline-flex h-9 items-center gap-1.5 rounded-lg border border-line-strong px-3 text-[13px] font-semibold text-ink hover:bg-card-2 disabled:opacity-60 ${focusRing}`
const input = 'h-9 w-full rounded-lg border border-line-strong bg-card px-2 text-[13px] text-ink focus-visible:outline focus-visible:outline-2 focus-visible:outline-ink'
const m2 = (v: number | null | undefined, d = 2) => (v === null || v === undefined ? null : `${v.toFixed(d)} m`)

function ModelCard({ meta }: { meta: V2Meta }) {
  const r = meta.recomputed
  return (
    <Section title="How reliable is this model?" testid="v2-model-card" sub={`${meta.model}. Target: ${meta.target}.`}>
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <Figure label="Test events 2016-2020 (all)" value={`R² ${r.temporal_test_all.r2?.toFixed(2)}`} prov="derived" testid="v2-r2-all"
          sub={`MAE ${r.temporal_test_all.mae_m.toFixed(2)} m on ${r.temporal_test_all.n} events, as reported by the handover`} />
        <Figure label="Test events without datum problems" value={`R² ${r.temporal_test_datum_consistent.r2?.toFixed(2)}`} prov="derived" testid="v2-r2-consistent"
          sub={`${r.temporal_test_datum_consistent.n} events. The positive overall R² comes from ${r.datum_suspect_events} datum-suspect events (about 4%).`} />
        <Figure label="Validation MAE: model vs constant" value={`${r.temporal_val_datum_consistent.mae_m.toFixed(2)} vs ${r.constant_baseline_val_datum_consistent.mae_m.toFixed(2)} m`} prov="derived" testid="v2-baseline"
          sub={`A constant ${meta.baseline.constant_median_exceedance_m.toFixed(2)} m (${meta.baseline.definition}) is more accurate on plausible events.`} />
        <Figure label="Gauges never seen in training" value={`R² ${Number(meta.reported_metrics.unseen_gauge_holdout?.R2).toFixed(2)}`} prov="derived" testid="v2-r2-unseen"
          sub="So estimates are offered only for the 155 INDOFLOODS gauges." />
      </div>
      <details className="mt-3 text-[13px]">
        <summary className={`cursor-pointer font-semibold text-ink-2 underline underline-offset-2 hover:text-ink ${focusRing}`}>Limitations and inputs</summary>
        <ul className="mt-2 list-disc space-y-1 pl-5 leading-6 text-ink" data-testid="v2-limitations">{meta.limitations.map(l => <li key={l}>{l}</li>)}</ul>
        <p className="mt-2 text-ink-2">{meta.inputs.count} inputs ({meta.inputs.numeric} numeric, {meta.inputs.one_hot} one-hot encoded): station catchment, climate and socio-economic attributes, the event date, and ten cumulative rainfall windows ({meta.inputs.rainfall_windows.join(', ')}). Not inputs: {meta.inputs.not_inputs.join(', ')}.</p>
      </details>
    </Section>
  )
}

function Result({ r }: { r: V2Prediction }) {
  const p = r.prediction
  return (
    <Section title={r.mode === 'historical_event' ? `Estimate for recorded event ${r.event_id}` : 'Estimate for the entered scenario'} testid="v2-result"
      sub={<span data-testid="v2-input-source">Inputs: {r.inputs.source}. Event start {r.inputs.start_date}.</span>}>
      <div className="grid gap-3 md:grid-cols-3">
        <Figure label="Estimated exceedance above the warning level" prov="experimental" testid="v2-estimate"
          value={<span data-testid="v2-estimate-value">{p.exceedance_m.toFixed(2)} m</span>}
          sub={p.range_m ? `Range ${p.range_m[0].toFixed(2)} to ${p.range_m[1].toFixed(2)} m (one input cannot be known in advance for this gauge)` : 'Experimental model estimate for a flood event that has crossed the warning level'} />
        {r.observed ? (
          <Figure label="Observed exceedance (INDOFLOODS)" prov="observed" testid="v2-observed" value={`${r.observed.exceedance_m.toFixed(2)} m`}
            sub={`Estimate minus observed: ${r.observed.error_m >= 0 ? '+' : ''}${r.observed.error_m.toFixed(2)} m. ${r.observed.split_label}.`} />
        ) : (
          <Figure label="Implied peak level" prov="derived" testid="v2-implied-peak" value={m2(p.implied_peak_level_m) ?? <NA />}
            sub={`Warning level ${m2(r.station.warning_level_m) ?? 'not published'} plus the estimate. The warning level is context only; it is not a model input.`} />
        )}
        <Figure label="Constant baseline" prov="derived" testid="v2-result-baseline" value={`${r.baseline.constant_median_exceedance_m.toFixed(2)} m`}
          sub="The same value for every event; on plausible events it has been more accurate than the model." />
      </div>
      {r.warnings.length > 0 && (
        <ul className="mt-3 space-y-1.5 rounded-xl border border-line-strong bg-card-2 px-4 py-3 text-[13px] leading-5 text-ink" data-testid="v2-warnings" aria-label="Cautions">
          {r.warnings.map(w => <li key={w}>{w}</li>)}
        </ul>
      )}
      <div className="mt-3">
        <DataTable caption="Rainfall inputs" testid="v2-input-table" cols={[{ key: 'w', label: 'Window' }, { key: 'v', label: 'Cumulative rainfall (mm)', num: true }]}
          rows={T.map(t => ({ w: t, v: r.inputs.rainfall_mm[t]?.toFixed(1) }))} />
      </div>
      <p className="mt-2 text-[12.5px] text-ink-2">Not live data. Not a forecast or a flood warning; it does not say whether a flood will happen.</p>
    </Section>
  )
}

export function PredictView() {
  const [meta, setMeta] = useState<V2Meta | null>(null)
  const [stations, setStations] = useState<V2Station[] | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [q, setQ] = useState('')
  const [gauge, setGauge] = useState('')
  const [mode, setMode] = useState<'historical_event' | 'scenario'>('historical_event')
  const [events, setEvents] = useState<V2Event[] | null>(null)
  const [eventId, setEventId] = useState('')
  const [date, setDate] = useState('2005-08-10')
  const [rain, setRain] = useState<Record<string, string>>(Object.fromEntries(T.map(t => [t, ''])))
  const [busy, setBusy] = useState(false)
  const [result, setResult] = useState<V2Prediction | null>(null)
  const [runErr, setRunErr] = useState<string | null>(null)

  useEffect(() => {
    Promise.all([v2.meta(), v2.stations()]).then(([m, s]) => {
      if (m.ok) setMeta(m.data); else setErr(m.message)
      if (s.ok) setStations(s.data.stations); else setErr(s.message)
    })
  }, [])
  useEffect(() => {
    setEvents(null); setEventId(''); setResult(null); setRunErr(null)
    if (!gauge) return
    v2.events(gauge).then(r => { if (r.ok) setEvents(r.data.events); else setRunErr(r.message) })
  }, [gauge])

  const shown = useMemo(() => {
    const s = q.trim().toLowerCase()
    return (stations ?? []).filter(x => !s || `${x.station_name} ${x.river} ${x.state} ${x.gauge_id}`.toLowerCase().includes(s))
  }, [stations, q])
  const st = stations?.find(s => s.gauge_id === gauge) ?? null

  // client-side checks mirror the backend (which remains authoritative); nothing is filled in
  const rainErrors = useMemo(() => {
    const e: string[] = []
    const v = T.map(t => rain[t].trim())
    if (v.some(x => x === '')) e.push('Enter all ten rainfall windows (missing values are not filled in).')
    const n = v.map(Number)
    if (v.some((x, i) => x !== '' && (!Number.isFinite(n[i]) || n[i] < 0))) e.push('Rainfall must be a number of millimetres, zero or more.')
    if (v.every(x => x !== '') && n.some((x, i) => i > 0 && x < n[i - 1] - 0.01)) e.push('Windows are cumulative, so each value must be at least the previous one.')
    if (!/^\d{4}-\d{2}-\d{2}$/.test(date)) e.push('Enter the event start date as YYYY-MM-DD.')
    return e
  }, [rain, date])

  async function run() {
    setBusy(true); setRunErr(null); setResult(null)
    const r = mode === 'historical_event' ? await v2.predictEvent(eventId)
      : await v2.predictScenario(gauge, date, Object.fromEntries(T.map(t => [t, Number(rain[t])])))
    setBusy(false)
    if (r.ok) setResult(r.data); else setRunErr(r.message)
  }

  return (
    <PlatformShell current="predict">
      <div>
        <h1 className="font-display text-[26px] font-semibold text-ink">Historical event estimator (V2) <span className="text-[16px] font-normal text-ink-2">(experimental exceedance estimates)</span></h1>
        <p className="mt-1 max-w-[85ch] text-[14px] leading-6 text-ink-2">
          For a flood event that has already crossed a gauge&apos;s warning level, the V2 regression model estimates how far the peak rises above that level, in metres,
          from the station&apos;s catchment attributes, the event date and the antecedent rainfall. It was trained on recorded INDOFLOODS events, so it describes that
          historical context. It does not use live data, does not forecast, and does not predict whether a flood will occur.
        </p>
      </div>
      {!meta || !stations ? <LoadState error={err} label="Loading the V2 model…" /> : (
        <>
          <ModelCard meta={meta} />
          <div className="grid gap-5 lg:grid-cols-[22rem_1fr]">
            <Section title="1. Choose a gauge" testid="v2-station-picker">
              <label className="block text-[12px] text-ink-2">Search
                <input className={input} value={q} onChange={e => setQ(e.target.value)} placeholder="Station, river, state or gauge id" data-testid="v2-search" />
              </label>
              <label className="mt-2 block text-[12px] text-ink-2">Gauge ({shown.length} of {stations.length})
                <select className={input} value={gauge} onChange={e => setGauge(e.target.value)} data-testid="v2-gauge" size={1}>
                  <option value="">Select a gauge…</option>
                  {shown.map(s => <option key={s.gauge_id} value={s.gauge_id}>{s.station_name} · {s.state} · gauge {s.gauge_id}{s.datum_caution ? ' (datum caution)' : ''}</option>)}
                </select>
              </label>
              {st && (
                <dl className="mt-3 space-y-1 text-[13px]" data-testid="v2-station-info">
                  <div><dt className="inline text-ink-2">River: </dt><dd className="inline text-ink">{st.river ?? <NA />}</dd></div>
                  <div><dt className="inline text-ink-2">Type: </dt><dd className="inline text-ink">{TYPE[st.station_type] ?? st.station_type}</dd></div>
                  <div><dt className="inline text-ink-2">Warning / danger level: </dt><dd className="inline text-ink">{m2(st.warning_level_m) ?? 'not published'} / {m2(st.danger_level_m) ?? 'not published'}</dd></div>
                  <div><dt className="inline text-ink-2">Recorded events: </dt><dd className="inline text-ink">{st.recorded_events}</dd></div>
                  {st.datum_caution && <p className="rounded-lg border border-line-strong bg-card-2 px-2 py-1 text-ink">Datum caution: estimates here are not physically meaningful.</p>}
                </dl>
              )}
            </Section>

            <Section title="2. Choose the inputs" testid="v2-inputs">
              <div role="tablist" aria-label="Input source" className="mb-3 flex flex-wrap gap-1.5">
                {([['historical_event', 'Replay a recorded event'], ['scenario', 'Enter a scenario manually']] as const).map(([k, l]) => (
                  <button key={k} type="button" role="tab" aria-selected={mode === k} onClick={() => { setMode(k); setResult(null); setRunErr(null) }} data-testid={`v2-mode-${k}`}
                    className={`rounded-lg border px-3 py-1.5 text-[13px] font-semibold ${mode === k ? 'border-ink bg-ink text-card' : 'border-line-strong bg-card text-ink-2 hover:text-ink'} ${focusRing}`}>{l}</button>
                ))}
              </div>
              {!gauge ? <p className="text-[13px] text-ink-2">Choose a gauge first.</p> : mode === 'historical_event' ? (
                <div className="space-y-2">
                  <p className="text-[13px] text-ink-2">Inputs come from the INDOFLOODS record for that event (rainfall from EM-Earth). The observed value is shown beside the estimate.</p>
                  {!events ? <LoadState error={null} label="Loading events…" /> : (
                    <label className="block text-[12px] text-ink-2">Recorded event ({events.length})
                      <select className={input} value={eventId} onChange={e => setEventId(e.target.value)} data-testid="v2-event">
                        <option value="">Select an event…</option>
                        {events.map(e => <option key={e.event_id} value={e.event_id}>{e.event_id} · {e.start_date} · {e.split === 'train' ? 'training (in-sample)' : e.split === 'val' ? 'validation 2010-2015' : 'test 2016-2020'}</option>)}
                      </select>
                    </label>
                  )}
                  <button type="button" className={btn} disabled={!eventId || busy} onClick={run} data-testid="v2-run"><PlayCircle size={15} aria-hidden />{busy ? 'Estimating…' : 'Estimate exceedance'}</button>
                </div>
              ) : (
                <div className="space-y-3" data-testid="v2-scenario-form">
                  <p className="rounded-lg border border-line-strong bg-card-2 px-3 py-2 text-[13px] text-ink" data-testid="v2-manual-label">
                    Manually entered scenario: these values are not measurements and not live data. Use cumulative rainfall totals over the 1 to 10 days of the event window, in mm, from the same kind of source as the training data (EM-Earth via INDOFLOODS).
                  </p>
                  <label className="block max-w-[14rem] text-[12px] text-ink-2">Event start date
                    <input className={input} value={date} onChange={e => setDate(e.target.value)} placeholder="YYYY-MM-DD" data-testid="v2-date" />
                  </label>
                  <fieldset>
                    <legend className="mb-1 text-[12px] text-ink-2">Cumulative rainfall (mm)</legend>
                    <div className="grid grid-cols-2 gap-2 sm:grid-cols-5">
                      {T.map(t => (
                        <label key={t} className="text-[12px] text-ink-2">{t}
                          <input className={input} inputMode="decimal" value={rain[t]} onChange={e => setRain(r => ({ ...r, [t]: e.target.value }))} data-testid={`v2-${t}`} aria-label={`${t} cumulative rainfall in millimetres`} />
                        </label>
                      ))}
                    </div>
                  </fieldset>
                  {rainErrors.length > 0 && <ul className="list-disc pl-5 text-[12.5px] text-ink-2" data-testid="v2-form-errors">{rainErrors.map(e => <li key={e}>{e}</li>)}</ul>}
                  <button type="button" className={btn} disabled={rainErrors.length > 0 || busy} onClick={run} data-testid="v2-run"><Gauge size={15} aria-hidden />{busy ? 'Estimating…' : 'Estimate exceedance'}</button>
                </div>
              )}
              {runErr && <p role="alert" className="mt-3 rounded-xl border border-ink/60 bg-card px-4 py-3 text-[13.5px] text-ink" data-testid="v2-error">{runErr}</p>}
            </Section>
          </div>
          {busy && <LoadState error={null} label="Running the V2 model…" />}
          {result && <Result r={result} />}
          {gauge && <WeatherPanel gaugeId={gauge} context="estimator" />}
        </>
      )}
    </PlatformShell>
  )
}
