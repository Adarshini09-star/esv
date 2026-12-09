'use client'

/**
 * Research reports (/reports, /reports/[id]). Browsing the platform needs no account; saving and reading personal
 * reports does. A report is the station or event page exactly as the research API returned it when saved, with the data
 * versions it came from. Exports: print / save as PDF (browser), CSV and JSON. Missing values export as empty, never 0.
 */
import { useEffect, useState } from 'react'
import { Download, FileText, Printer, Trash2 } from 'lucide-react'
import { authClient } from '@/lib/auth-client'
import { download, ReportFull, ReportListItem, reportsApi, toCsv } from '@/lib/research-reports'
import { PlatformShell, focusRing } from './shell'
import { DataTable, LoadState, NA, pct, Section } from './ui'

const btn = `inline-flex h-8 items-center gap-1.5 rounded-lg border border-line-strong px-2.5 text-[12.5px] font-semibold text-ink hover:bg-card-2 disabled:opacity-60 ${focusRing}`
const when = (s: string) => new Date(s).toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' })
const KIND = { station: 'Station', event: 'Event' } as const
const VERSION_LABEL: Record<string, string> = { events_sha256: 'Flood events (SHA-256)', stations_sha256: 'Stations (SHA-256)', model_sha256: 'Frozen model (SHA-256)', classification: 'Data-quality classification', station_metadata: 'Station metadata', presentation_config: 'Presentation configuration', saved_from: 'Saved from' }
const TYPE_LABEL: Record<string, string> = { river: 'River', reservoir: 'Reservoir', barrage: 'Barrage / weir', unknown: 'Unconfirmed type' }

function SignInNeeded({ next }: { next: string }) {
  return (
    <Section title="Sign in to use reports" testid="reports-signin">
      <p className="text-[14px] leading-6 text-ink-2">Reports are saved to your account and visible only to you. Everything else on the platform works without an account.</p>
      <p className="mt-3 flex flex-wrap gap-2">
        <a href={`/sign-in?next=${encodeURIComponent(next)}`} className={btn}>Sign in</a>
        <a href={`/sign-up?next=${encodeURIComponent(next)}`} className={btn}>Create an account</a>
      </p>
    </Section>
  )
}

export function ReportsListView() {
  const { data: session, isPending } = authClient.useSession()
  const [list, setList] = useState<ReportListItem[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState<number | null>(null)
  const load = () => reportsApi.list().then(r => (r.ok ? (setList(r.data.reports), setError(null)) : setError(r.message)))
  useEffect(() => { if (session?.user) load() }, [session?.user?.id])
  return (
    <PlatformShell current="reports" wide={false}>
      <div>
        <h1 className="font-display text-[26px] font-semibold text-ink">Reports</h1>
        <p className="mt-1 text-[14px] leading-6 text-ink-2">Saved snapshots of station and event pages. Use “Save station report” or “Save event report” in the station explorer to add one.</p>
      </div>
      {isPending ? <LoadState error={null} label="Checking your session…" /> : !session?.user ? <SignInNeeded next="/reports" /> : !list ? <LoadState error={error} label="Loading your reports…" /> : (
        <Section title={`Your reports (${list.length})`} testid="reports-list"
          aside={list.length > 0 && <button type="button" className={btn} data-testid="reports-export-csv"
            onClick={() => download('terrasense-reports.csv', toCsv(list.map(r => ({ id: r.id, kind: r.kind, target: r.targetId, title: r.title, note: r.note, saved: r.createdAt }))), 'text/csv')}>
            <Download size={14} aria-hidden />Export list (CSV)</button>}>
          {error && <p role="alert" className="mb-2 text-[13px] text-ink">{error}</p>}
          {list.length === 0 ? (
            <div className="rounded-xl border border-dashed border-line-strong p-5 text-[13.5px] text-ink-2" data-testid="reports-empty">
              <FileText size={18} aria-hidden className="mb-1" />No reports yet. Open a station in the <a className={`underline ${focusRing}`} href="/stations">station explorer</a> and choose “Save station report”.
            </div>
          ) : (
            <ul className="divide-y divide-line/70">
              {list.map(r => (
                <li key={r.id} className="flex flex-wrap items-center justify-between gap-3 py-3" data-report={r.id}>
                  <div className="min-w-0">
                    <a href={`/reports/${r.id}`} className={`font-semibold text-ink underline-offset-2 hover:underline ${focusRing}`}>{r.title}</a>
                    <p className="text-[12.5px] text-ink-2">{KIND[r.kind]} {r.targetId} · saved {when(r.createdAt)}</p>
                  </div>
                  <span className="flex gap-2">
                    <a href={`/reports/${r.id}`} className={btn}>Open</a>
                    <button type="button" className={btn} disabled={busy === r.id} data-testid={`delete-${r.id}`}
                      onClick={async () => { if (!window.confirm(`Delete "${r.title}"?`)) return; setBusy(r.id); const d = await reportsApi.remove(r.id); setBusy(null); if (d.ok) load(); else setError(d.message) }}>
                      <Trash2 size={14} aria-hidden />Delete</button>
                  </span>
                </li>
              ))}
            </ul>
          )}
        </Section>
      )}
    </PlatformShell>
  )
}

// ---------------------------------------------------------------- report detail
const V = (v: any, unit = '', d = 2) => (v?.value === null || v?.value === undefined ? <NA text={v?.note ?? 'Not available'} /> : typeof v.value === 'number' ? `${v.value.toFixed(d)}${unit}` : String(v.value))

function StationSnapshot({ s }: { s: any }) {
  const h = s.history
  return (
    <>
      <Section title="Historical severe-flood rate" testid="report-rate" sub="Primary output · historical observation">
        <p className="font-display text-[36px] font-semibold text-ink tabular-nums">{h.rate.value === null ? <NA text={h.basis === 'not_applicable' ? 'Not applicable' : 'Not available'} /> : pct(h.rate.value)}</p>
        <p className="text-[13.5px] text-ink-2">{h.basis === 'station' ? `${h.severe_events} of ${h.included_events} included events reached the danger level` : h.rate.note}</p>
        {h.period && <p className="text-[13px] text-ink-2">Period {h.period[0]} to {h.period[1]}</p>}
      </Section>
      <Section title="Station">
        <DataTable cols={[{ key: 'k', label: 'Field' }, { key: 'v', label: 'Value' }]} rows={[
          { k: 'River · basin · state', v: `${s.station.river} · ${s.station.basin} · ${s.station.state}` },
          { k: 'Station type (metadata v2)', v: `${TYPE_LABEL[s.classification.station_type]}: ${s.classification.basis}` },
          { k: 'Warning level', v: V(s.station.warning_level_m, ' m') }, { k: 'Danger level', v: V(s.station.danger_level_m, ' m') },
          { k: 'Recorded / included / excluded events', v: `${h.recorded_events} / ${h.included_events} / ${h.excluded_events}` },
          { k: 'Past events with an experimental estimate', v: s.experimental_model.shown_for_station_type ? s.experimental_model.events_with_probability : s.experimental_model.note },
        ]} />
      </Section>
      <Section title={`Recorded events (${s.events.length})`}>
        <DataTable maxH="max-h-[28rem] print:max-h-none" cols={[{ key: 'event_id', label: 'Event' }, { key: 'start_date', label: 'Start' },
          { key: 'peak_level_m', label: 'Peak level (m)', num: true, render: (r: any) => (r.peak_level_m === null ? null : r.peak_level_m.toFixed(2)) },
          { key: 'severe', label: 'Reached danger level', render: (r: any) => (r.severe === null ? null : r.severe ? 'Yes' : 'No') },
          { key: 'excluded', label: 'Data quality', render: (r: any) => (r.excluded ? 'Excluded' : 'Included') }]} rows={s.events} />
      </Section>
    </>
  )
}

function EventSnapshot({ e }: { e: any }) {
  const o = e.observed, m = e.experimental_model
  return (
    <>
      <Section title="Observed record" testid="report-observed" sub="Historical observation (INDOFLOODS)">
        <DataTable cols={[{ key: 'k', label: 'Field' }, { key: 'v', label: 'Value' }]} rows={[
          { k: 'Start / end', v: `${o.start_date.value} to ${o.end_date.value ?? '—'}` }, { k: 'Duration', v: V(o.duration_days, ' days', 0) },
          { k: 'Peak level / peak date', v: <>{V(o.peak_level_m, ' m')} · {V(o.peak_date)}</> }, { k: 'Warning / danger level', v: <>{V(o.warning_level_m, ' m')} / {V(o.danger_level_m, ' m')}</> },
          { k: 'Reached danger level', v: o.reached_danger_level.value === null ? <NA text={o.reached_danger_level.note} /> : o.reached_danger_level.value ? 'Yes' : 'No' },
          { k: 'Peak discharge', v: V(o.peak_discharge_cumec, ' m³/s', 0) }, { k: 'Data-quality review', v: `${e.data_quality.text} (${e.data_quality.version})` },
        ]} />
      </Section>
      <Section title="Historical rainfall context" sub={`${e.rainfall.source}. Historical, not live.`}>
        <DataTable cols={[{ key: 'k', label: 'Window' }, { key: 'v', label: 'Rainfall' }]} rows={(['T1d', 'T3d', 'T7d', 'T10d'] as const).map(k => ({ k, v: V(e.rainfall.values[k], ' mm', 1) }))} />
        <p className="mt-2 text-[12.5px] text-ink-2">{e.rainfall.timing_caveat}</p>
      </Section>
      <Section title="Experimental model estimate" testid="report-model" sub="Secondary output · experimental">
        <p className="mb-2 rounded-xl border-2 border-ink/70 bg-card-2 px-3 py-2 text-[13.5px] font-semibold text-ink">{e.model_period.statement}</p>
        {m.eligible ? (
          <p className="text-[14px] text-ink">Estimate <b className="tabular-nums">{pct(m.probability.value)}</b> beside a historical rate of <b className="tabular-nums">{pct(m.shown_alongside.historical_rate_at_event)}</b> from {m.shown_alongside.earlier_events} earlier events.</p>
        ) : (
          <><p className="text-[14px] text-ink">No experimental estimate for this event.</p><ul className="mt-1 list-disc pl-5 text-[13px] text-ink-2">{m.reasons.map((r: string) => <li key={r}>{r}</li>)}</ul></>
        )}
        {m.conditional_note && <p className="mt-2 text-[12.5px] text-ink-2">{m.conditional_note} {m.association_note}</p>}
      </Section>
    </>
  )
}

function flatten(obj: any, prefix = '', out: Record<string, unknown> = {}) {
  if (obj === null || typeof obj !== 'object' || Array.isArray(obj)) { out[prefix] = Array.isArray(obj) ? JSON.stringify(obj) : obj; return out }
  for (const [k, v] of Object.entries(obj)) flatten(v, prefix ? `${prefix}.${k}` : k, out)
  return out
}

export function ReportDetailView({ id }: { id: string }) {
  const { data: session, isPending } = authClient.useSession()
  const [r, setR] = useState<ReportFull | null>(null)
  const [error, setError] = useState<string | null>(null)
  useEffect(() => { if (session?.user) reportsApi.get(id).then(x => (x.ok ? setR(x.data.report) : setError(x.status === 404 ? 'This report was not found in your account.' : x.message))) }, [session?.user?.id, id])
  return (
    <PlatformShell current="reports" wide={false}>
      <p className="print:hidden"><a href="/reports" className={`text-[13px] text-ink-2 underline underline-offset-2 ${focusRing}`}>All reports</a></p>
      {isPending ? <LoadState error={null} label="Checking your session…" /> : !session?.user ? <SignInNeeded next={`/reports/${id}`} /> : !r ? <LoadState error={error} label="Loading report…" /> : (
        <article className="space-y-5" data-testid="report-detail">
          <header className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h1 className="font-display text-[26px] font-semibold text-ink" data-testid="report-title">{r.title}</h1>
              <p className="text-[13px] text-ink-2">{KIND[r.kind]} {r.targetId} · saved {when(r.createdAt)} · TerraSense historical record snapshot</p>
              {r.note && <p className="mt-1 text-[13.5px] text-ink">{r.note}</p>}
            </div>
            <span className="flex flex-wrap gap-2 print:hidden">
              <button type="button" className={btn} onClick={() => window.print()} data-testid="report-print"><Printer size={14} aria-hidden />Print or save as PDF</button>
              <button type="button" className={btn} data-testid="report-csv" onClick={() => download(`terrasense-${r.kind}-${r.targetId}.csv`,
                r.kind === 'station' ? toCsv(r.snapshot.events) : toCsv([flatten(r.snapshot)]), 'text/csv')}><Download size={14} aria-hidden />CSV</button>
              <button type="button" className={btn} data-testid="report-json" onClick={() => download(`terrasense-${r.kind}-${r.targetId}.json`, JSON.stringify({ report: { id: r.id, title: r.title, kind: r.kind, targetId: r.targetId, createdAt: r.createdAt, note: r.note }, dataVersions: r.dataVersions, snapshot: r.snapshot }, null, 2), 'application/json')}>
                <Download size={14} aria-hidden />JSON</button>
            </span>
          </header>
          <p className="rounded-xl border border-ink/40 bg-card px-4 py-2 text-[13px] text-ink">Historical records and experimental estimates for past events only. Not a flood warning, alert or forecast.</p>
          {r.kind === 'station' ? <StationSnapshot s={r.snapshot} /> : <EventSnapshot e={r.snapshot} />}
          <Section title="Data versions" testid="report-versions" sub="The exact data this snapshot came from.">
            <DataTable cols={[{ key: 'k', label: 'Item' }, { key: 'v', label: 'Version or SHA-256' }]} rows={Object.entries(r.dataVersions).map(([k, v]) => ({ k: VERSION_LABEL[k] ?? k, v: v === null ? null : <span className="break-all font-mono text-[12px]">{v}</span> }))} />
          </Section>
        </article>
      )}
    </PlatformShell>
  )
}
