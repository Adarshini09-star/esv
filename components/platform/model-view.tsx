'use client'

/**
 * Model insights (/model): the frozen research model's experimental estimates for every eligible past event, labelled
 * in-sample or held-out, beside the station's historical rate; then the complete methodology and limitations (moved
 * here from /research/limitations, text unchanged). Data: /research/model/cohort, /research/meta, /research/stations.
 */
import { useEffect, useMemo, useState } from 'react'
import { Cohort, research, ResearchMeta, StationItem } from '@/lib/research-api'
import { Card, Disclaimer, ModelLimitations, ResearchSources } from '@/components/research/research-shared'
import { PlatformShell, focusRing } from './shell'
import { forecastApi, ModelStatus } from '@/lib/forecast-api'
import { CohortScatter } from './charts'
import { LevelModelSummary } from './level-evaluation'
import { Figure, fmt, LoadState, pct, Section } from './ui'

const PAGE = 25

export function ModelView() {
  const [meta, setMeta] = useState<ResearchMeta | null>(null)
  const [co, setCo] = useState<Cohort | null>(null)
  const [names, setNames] = useState<Record<string, string>>({})
  const [error, setError] = useState<string | null>(null)
  const [sample, setSample] = useState<'all' | 'in_sample' | 'held_out'>('all')
  const [q, setQ] = useState('')
  const [page, setPage] = useState(0)
  const [level, setLevel] = useState<ModelStatus | undefined>()
  useEffect(() => { forecastApi.readiness().then(r => { if (r.ok) setLevel(r.data.models.find(m => m.task === 'level' && m.horizon_h === 24)) }) }, [])
  useEffect(() => {
    Promise.all([research<ResearchMeta>('meta'), research<Cohort>('model/cohort'), research<{ items: StationItem[] }>('stations')]).then(([m, c, s]) => {
      if (m.ok) setMeta(m.data); else setError(m.message)
      if (c.ok) setCo(c.data); else setError(c.message)
      if (s.ok) setNames(Object.fromEntries(s.data.items.map(i => [i.gauge_id, i.station_name])))
    })
  }, [])
  const rows = useMemo(() => {
    if (!co) return []
    const s = q.trim().toLowerCase()
    return co.events.filter(r => (sample === 'all' || r.sample === sample) && (!s || `${r.event_id} ${names[r.gauge_id] ?? ''}`.toLowerCase().includes(s)))
  }, [co, sample, q, names])
  useEffect(() => setPage(0), [sample, q])
  const pts = useMemo(() => {
    const m = (x: Cohort['events']) => x.map(r => ({ x: r.historical_rate_at_event, y: r.probability, id: r.event_id }))
    return co ? { ins: m(co.events.filter(r => r.sample === 'in_sample')), ho: m(co.events.filter(r => r.sample === 'held_out')) } : null
  }, [co])
  const ins = co?.summary.in_sample, ho = co?.summary.held_out

  return (
    <PlatformShell current="model">
      <div>
        <h1 className="font-display text-[26px] font-semibold text-ink">Model insights</h1>
        <p className="mt-1 max-w-[80ch] text-[14px] leading-6 text-ink-2">
          A frozen logistic-regression research model gives an experimental estimate for past events that meet every eligibility condition.
          The station&apos;s historical severe-flood rate remains the primary output; the estimate is secondary and describes statistical associations in recorded events.
        </p>
      </div>
      <Disclaimer />
      <LevelModelSummary model={level} />
      {!co || !meta ? <LoadState error={error} label="Loading model estimates…" /> : !co.available ? (
        <p role="alert" className="rounded-xl border border-ink/60 bg-card px-4 py-3 text-[13.5px] text-ink">{co.reason}</p>
      ) : (
        <>
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4" data-testid="model-figures">
            <Figure label="Past events with an estimate" value={fmt(co.events.length)} prov="experimental" testid="fig-cohort"
              sub={`River stations only, at least ${meta.config.eligibility.min_earlier_events} earlier events, all inputs present`} />
            <Figure label="In-sample events (before 2016)" value={fmt(ins?.events)} prov="experimental" testid="fig-in-sample" sub="Used to fit the model; agreement here is expected, not evidence of skill" />
            <Figure label="Held-out events (2016–2020)" value={fmt(ho?.events)} prov="experimental" testid="fig-held-out" sub="Years already used once for evaluation" />
            <Figure label="Correlation with the station's historical rate" value={ins ? ins.correlation_estimate_vs_historical_rate.toFixed(3) : '—'} prov="derived" testid="fig-corr"
              sub={`In-sample events; documented as 0.88 (held-out: ${ho ? ho.correlation_estimate_vs_historical_rate.toFixed(3) : '—'}). The estimate mostly follows station history.`} />
          </div>

          <Section title="Approved evaluation" testid="approved-evaluation" sub={co.approved_evaluation.source}>
            <p className="text-[14px] leading-6 text-ink">{co.approved_evaluation.text}</p>
            <p className="mt-2 text-[13px] text-ink-2">No alert threshold is applied, and the estimate is conditional on the warning level already having been reached. It does not predict whether or when a future flood will occur.</p>
          </Section>

          <div className="grid gap-5 xl:grid-cols-[1.3fr_1fr]">
            <Section title="Estimate against the station's historical rate" testid="model-scatter" sub="Each point is one past event. The horizontal axis is an observed rate from earlier events; the vertical axis is the experimental estimate.">
              {pts && <CohortScatter inSample={pts.ins} heldOut={pts.ho} />}
            </Section>
            <Section title="In-sample and held-out, side by side" testid="model-summary" sub={co.note}>
              <div className="overflow-auto rounded-xl border border-line">
                <table className="w-full text-left text-[13px]">
                  <caption className="sr-only">Descriptive summary by period</caption>
                  <thead className="bg-card-2 text-ink-2"><tr><th scope="col" className="px-3 py-2">Measure</th><th scope="col" className="px-3 py-2 text-right">In-sample</th><th scope="col" className="px-3 py-2 text-right">Held-out</th></tr></thead>
                  <tbody>
                    {([
                      ['Events', (g: any) => fmt(g?.events)],
                      ['Stations', (g: any) => fmt(g?.stations)],
                      ['Mean experimental estimate', (g: any) => pct(g?.mean_estimate)],
                      ['Mean historical rate at the event (observed)', (g: any) => pct(g?.mean_historical_rate)],
                      ['Share that reached the danger level (observed)', (g: any) => pct(g?.observed_severe_share)],
                    ] as Array<[string, (g: any) => any]>).map(([l, f]) => (
                      <tr key={l} className="border-t border-line/70"><th scope="row" className="px-3 py-1.5 font-normal text-ink-2">{l}</th><td className="px-3 py-1.5 text-right tabular-nums text-ink">{f(ins)}</td><td className="px-3 py-1.5 text-right tabular-nums text-ink">{f(ho)}</td></tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p className="mt-2 text-[12.5px] text-ink-2">In the held-out years a larger share of events reached the danger level than the mean estimate suggests. This is one reason the estimate is presented as experimental.</p>
            </Section>
          </div>

          <Section title="Every past event with an estimate" testid="cohort-table" sub="Open an event to see its record, rainfall context and how each input group moved the estimate.">
            <div className="mb-3 flex flex-wrap items-end gap-3">
              <label className="text-[12px] text-ink-2">Search
                <input value={q} onChange={e => setQ(e.target.value)} placeholder="Station or event id" className="block h-9 w-56 rounded-lg border border-line-strong bg-card px-3 text-[13px] text-ink" data-testid="cohort-search" />
              </label>
              <div role="group" aria-label="Filter by period" className="flex gap-1.5">
                {([['all', 'All'], ['in_sample', 'In-sample'], ['held_out', 'Held-out']] as const).map(([k, l]) => (
                  <button key={k} type="button" aria-pressed={sample === k} onClick={() => setSample(k)} data-testid={`cohort-filter-${k}`}
                    className={`rounded-lg border px-2.5 py-1.5 text-[12.5px] font-semibold ${sample === k ? 'border-ink bg-ink text-card' : 'border-line-strong bg-card text-ink-2 hover:text-ink'} ${focusRing}`}>{l}</button>
                ))}
              </div>
              <p className="text-[12.5px] text-ink-2" aria-live="polite">{fmt(rows.length)} events</p>
            </div>
            <div className="overflow-auto rounded-xl border border-line">
              <table className="w-full text-left text-[13px]">
                <caption className="sr-only">Past events with an experimental estimate</caption>
                <thead className="bg-card-2 text-ink-2">
                  <tr><th scope="col" className="px-3 py-2">Event</th><th scope="col" className="px-3 py-2">Station</th><th scope="col" className="px-3 py-2">Start</th><th scope="col" className="px-3 py-2">Period</th>
                    <th scope="col" className="px-3 py-2 text-right">Historical rate (observed)</th><th scope="col" className="px-3 py-2 text-right">Experimental estimate</th><th scope="col" className="px-3 py-2">Reached danger level</th></tr>
                </thead>
                <tbody>
                  {rows.slice(page * PAGE, page * PAGE + PAGE).map(r => (
                    <tr key={r.event_id} className="border-t border-line/70" data-cohort-event={r.event_id}>
                      <td className="px-3 py-1.5"><a href={`/stations?station=${r.gauge_id}&event=${r.event_id}`} className={`underline underline-offset-2 ${focusRing}`}>{r.event_id}</a></td>
                      <td className="px-3 py-1.5 text-ink">{names[r.gauge_id] ?? r.gauge_id}</td>
                      <td className="px-3 py-1.5 tabular-nums text-ink">{r.start_date}</td>
                      <td className="px-3 py-1.5 text-ink">{r.sample === 'held_out' ? 'Held-out' : 'In-sample'}</td>
                      <td className="px-3 py-1.5 text-right tabular-nums text-ink">{pct(r.historical_rate_at_event)}</td>
                      <td className="px-3 py-1.5 text-right tabular-nums text-ink">{pct(r.probability)}</td>
                      <td className="px-3 py-1.5 text-ink">{r.reached_danger_level ? 'Yes' : 'No'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="mt-2 flex items-center gap-2 text-[12.5px] text-ink-2">
              <button type="button" disabled={page === 0} onClick={() => setPage(p => p - 1)} className={`rounded-lg border border-line-strong px-2 py-1 disabled:opacity-50 ${focusRing}`}>Previous</button>
              <span>Page {page + 1} of {Math.max(1, Math.ceil(rows.length / PAGE))}</span>
              <button type="button" disabled={(page + 1) * PAGE >= rows.length} onClick={() => setPage(p => p + 1)} className={`rounded-lg border border-line-strong px-2 py-1 disabled:opacity-50 ${focusRing}`} data-testid="cohort-next">Next</button>
            </div>
          </Section>
        </>
      )}
      {meta && (
        <div id="limitations-section" className="space-y-5">
          <h2 className="pt-2 font-display text-[22px] font-semibold text-ink">Model methodology &amp; limitations</h2>
          <ModelLimitations meta={meta} />
          <Card title="When an experimental estimate is shown" testid="eligibility-conditions">
            <p className="mb-2 text-[13.5px] text-ink-2">An estimate appears for a past event only when all of these hold; otherwise the station page states which condition was not met.</p>
            <ul className="list-disc space-y-1 pl-5 text-[13.5px] leading-6 text-ink">{meta.config.eligibility.requires.map(r => <li key={r}>{r}</li>)}</ul>
          </Card>
          <Card title="Full disclaimer" testid="full-disclaimer">
            <p className="text-[13.5px] leading-6 text-ink">{meta.config.disclaimer}</p>
            <p className="mt-2 text-[12px] text-ink-2">Presentation configuration {meta.config.version}.</p>
          </Card>
          <ResearchSources meta={meta} />
        </div>
      )}
    </PlatformShell>
  )
}
