'use client'

import { useMemo, useState } from 'react'
import { Search, Download, Trash2, FileText, Plus, X } from 'lucide-react'
import { useData, SavedReport } from '../data'
import { Panel, PanelHead, Button, Loading, ErrorState, Empty, cx, inputCls, timeLabel, provFromSourceType, Prov } from '../ui'
import { PageHeader } from '../shell'
import { FEATURE_LABELS } from '../charts'

function parse<T = any>(s?: string | null): T | null {
  if (!s) return null
  try { return JSON.parse(s) as T } catch { return null }
}

function ModeTag({ mode }: { mode: SavedReport['dataMode'] }) {
  if (mode === 'operational') return <Prov kind="observed" />
  return <span data-report-mode={mode} className="inline-flex items-center rounded-md bg-demo-bg px-1.5 py-0.5 text-[11px] font-semibold text-demo-ink">{mode === 'demo' ? 'Demo data' : 'Unknown (saved before Phase 0)'}</span>
}

function exportReport(r: SavedReport) {
  const body = {
    ...r,
    metricsJson: parse(r.metricsJson), parametersJson: parse(r.parametersJson), inputsJson: parse(r.inputsJson),
    exported_at: new Date().toISOString(),
    note: r.dataMode === 'operational' ? undefined : 'Built from demo data for fictional sites. Not observations.',
  }
  const blob = new Blob([JSON.stringify(body, null, 2)], { type: 'application/json' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = `terrasense-report-${r.id}.json`
  a.click()
  URL.revokeObjectURL(url)
}

function Detail({ r, onClose }: { r: SavedReport; onClose: () => void }) {
  const { deleteReport } = useData()
  const [msg, setMsg] = useState('')
  const inputs = parse<Record<string, { value: number | null; unit: string; source: string; source_type: string; observed_at: string | null }>>(r.inputsJson)
  const metrics = parse<any>(r.metricsJson)
  return (
    <Panel tone="hero" className="p-5 sm:p-6" aria-label="Report" data-testid="report-detail">
      <div className="flex items-start justify-between gap-3">
        <div>
          <div className="flex flex-wrap items-center gap-2"><ModeTag mode={r.dataMode} /><span className="text-[12.5px] text-ink-3">Report {r.id}</span></div>
          <h2 className="mt-1.5 font-display text-[21px] font-semibold text-ink">{r.title}</h2>
          <p className="text-[13px] text-ink-2">{r.location}. Saved {timeLabel(r.createdAt)}.</p>
        </div>
        <button onClick={onClose} aria-label="Close report" className="rounded-lg p-1.5 text-ink-2 hover:bg-card-2"><X size={18} /></button>
      </div>
      <p className="mt-4 text-[14px] leading-6 text-ink">{r.summary}</p>
      <dl className="mt-4 grid gap-3 text-[13px] sm:grid-cols-2">
        <div className="rounded-xl bg-card-2 p-3"><dt className="text-ink-3">Decision at the time</dt><dd className="font-semibold text-ink">{r.decision || 'Not recorded'}</dd></div>
        <div className="rounded-xl bg-card-2 p-3"><dt className="text-ink-3">Level</dt><dd className="font-semibold text-ink">{r.riskLevel} ({r.riskScore}/100, prototype score)</dd></div>
      </dl>

      {metrics?.gauge && (
        <div className="mt-5">
          <h3 className="font-display text-[15px] font-semibold text-ink">River gauge</h3>
          <p className="mt-1 text-[13.5px] tabular-nums text-ink-2">Stage {metrics.gauge.stage_m} m | Warning level {metrics.gauge.warning_level_m} m | Danger level {metrics.gauge.danger_level_m} m | {metrics.gauge.status_label}</p>
          <p className="text-[12.5px] text-ink-3">Thresholds: {metrics.gauge.threshold_source}</p>
        </div>
      )}
      {metrics?.current_conditions_model && (
        <div className="mt-4">
          <h3 className="font-display text-[15px] font-semibold text-ink">Model output</h3>
          <p className="mt-1 text-[13.5px] text-ink-2">{metrics.current_conditions_model.probability === null
            ? 'No model score: the synthetic model is quarantined and no longer runs. Flood figures use the rule-based index only.'
            : `Developer override: synthetic-model score ${(metrics.current_conditions_model.probability * 100).toFixed(1)}%, no forecast horizon, trained on ${metrics.current_conditions_model.training_data} data. Model ${r.modelVersion ?? metrics.current_conditions_model.model_version}.`}</p>
        </div>
      )}
      {!metrics?.gauge && metrics && (
        <div className="mt-4"><h3 className="font-display text-[15px] font-semibold text-ink">Stored values</h3>
          <pre className="mt-1 max-h-48 overflow-auto rounded-xl bg-card-2 p-3 text-[12px] text-ink-2">{JSON.stringify(metrics, null, 2)}</pre></div>
      )}

      {inputs && (
        <div className="mt-5">
          <h3 className="font-display text-[15px] font-semibold text-ink">Measurements at the time of saving</h3>
          <div className="mt-2 overflow-x-auto">
            <table className="w-full min-w-[480px] text-[13px]">
              <thead><tr className="border-b border-line text-left text-ink-3"><th className="py-1.5 pr-3 font-semibold">Measurement</th><th className="py-1.5 pr-3 text-right font-semibold">Value</th><th className="py-1.5 pr-3 font-semibold">Observed</th><th className="py-1.5 font-semibold">Source</th></tr></thead>
              <tbody className="divide-y divide-line">
                {Object.entries(inputs).map(([k, v]) => (
                  <tr key={k}>
                    <td className="py-1.5 pr-3 text-ink">{FEATURE_LABELS[k] ?? k}</td>
                    <td className="py-1.5 pr-3 text-right tabular-nums">{v?.value ?? '—'} <span className="text-ink-3">{v?.unit}</span></td>
                    <td className="py-1.5 pr-3 text-ink-2">{v?.observed_at ? timeLabel(v.observed_at) : 'None'}</td>
                    <td className="py-1.5"><Prov kind={provFromSourceType(v?.source_type)} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
      <p className="mt-4 text-[12.5px] text-ink-3">
        Sources: {metrics?.provenance?.source ?? 'not recorded'}. Assessment generated {metrics?.generated_at ? timeLabel(metrics.generated_at) : 'at an unrecorded time'}.
      </p>
      <div className="mt-5 flex flex-wrap gap-2">
        <Button size="sm" onClick={() => exportReport(r)} data-testid="export-report"><Download size={14} aria-hidden />Export as JSON</Button>
        <Button size="sm" variant="quiet-danger" onClick={async () => {
          if (!confirm('Delete this report permanently?')) return
          const res = await deleteReport(r.id)
          if (res.ok) onClose(); else setMsg(res.message)
        }}><Trash2 size={14} aria-hidden />Delete</Button>
      </div>
      {msg && <p className="mt-2 text-[12.5px] text-st-danger-ink" role="alert">{msg}</p>}
    </Panel>
  )
}

export function ReportsPage({ onNew }: { onNew: () => void }) {
  const { user, reports, reloadReports, risk } = useData()
  const [q, setQ] = useState('')
  const [site, setSite] = useState('all')
  const [from, setFrom] = useState('')
  const [to, setTo] = useState('')
  const [openId, setOpenId] = useState<number | null>(null)

  const list = reports?.state === 'ok' ? reports.data : []
  const sites = useMemo(() => Array.from(new Set(list.map(r => r.location))).sort(), [list])
  const filtered = list.filter(r => {
    const t = new Date(r.createdAt).getTime()
    return (site === 'all' || r.location === site) &&
      (!from || t >= new Date(`${from}T00:00:00`).getTime()) && (!to || t <= new Date(`${to}T23:59:59`).getTime()) &&
      (!q.trim() || `${r.title} ${r.summary} ${r.decision ?? ''}`.toLowerCase().includes(q.trim().toLowerCase()))
  })
  const open = list.find(r => r.id === openId) ?? null

  if (!user) {
    return (
      <div>
        <PageHeader title="Reports" />
        <Empty icon={FileText} title="Sign in to use reports" body="Reports are saved to your account and visible only to you." action={<a href="/sign-in" className="inline-flex h-9 items-center rounded-xl bg-forest px-4 text-[13px] font-semibold text-on-forest">Sign in</a>} />
      </div>
    )
  }

  return (
    <div>
      <PageHeader title="Reports" description="Situation reports you saved, with the measurements, model output and sources they were built from. Visible only to you."
        aside={<Button variant="primary" onClick={onNew} disabled={risk.state !== 'ok'}><Plus size={15} aria-hidden />Save situation report</Button>} />
      <div className="mb-4 flex flex-wrap items-center gap-2" role="search">
        <label className="relative min-w-[220px] flex-1 sm:max-w-sm">
          <span className="sr-only">Search reports</span>
          <Search size={15} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-ink-3" aria-hidden />
          <input value={q} onChange={e => setQ(e.target.value)} placeholder="Search title, summary or decision" className={cx(inputCls, 'pl-9')} data-testid="report-search" />
        </label>
        <label><span className="sr-only">Site</span>
          <select value={site} onChange={e => setSite(e.target.value)} className={cx(inputCls, 'w-auto pr-8')}>
            <option value="all">All sites</option>{sites.map(s => <option key={s} value={s}>{s}</option>)}
          </select>
        </label>
        <label className="text-[12.5px] text-ink-2">From <input type="date" value={from} onChange={e => setFrom(e.target.value)} className={cx(inputCls, 'ml-1 h-10 w-auto')} /></label>
        <label className="text-[12.5px] text-ink-2">To <input type="date" value={to} onChange={e => setTo(e.target.value)} className={cx(inputCls, 'ml-1 h-10 w-auto')} /></label>
      </div>

      {reports?.state === 'loading' && <Panel className="p-6"><Loading rows={5} /></Panel>}
      {reports?.state === 'error' && <ErrorState error={reports.error} onRetry={reloadReports} />}
      {reports?.state === 'ok' && (
        <div className={cx('grid gap-5', open && 'xl:grid-cols-12')}>
          <Panel className={cx('overflow-hidden', open && 'xl:col-span-5')}>
            {filtered.length === 0 ? (
              <div className="p-5"><Empty icon={FileText} title={list.length ? 'No reports match' : 'No reports yet'} body={list.length ? 'Change the search or filters.' : 'Save a situation report from any station to keep a record of what was known at the time.'} /></div>
            ) : (
              <ul className="divide-y divide-line" data-testid="report-list">
                {filtered.map(r => (
                  <li key={r.id}>
                    <button onClick={() => setOpenId(r.id)} aria-current={r.id === openId ? 'true' : undefined}
                      className={cx('w-full px-4 py-3 text-left transition-colors', r.id === openId ? 'bg-sage/25' : 'hover:bg-card-2')}>
                      <div className="flex flex-wrap items-center gap-2"><span className="text-[14px] font-semibold text-ink">{r.title}</span><ModeTag mode={r.dataMode} /></div>
                      <p className="mt-0.5 text-[12.5px] text-ink-2">{r.location} | {r.riskLevel} | saved {timeLabel(r.createdAt)}</p>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </Panel>
          {open && <div className="xl:col-span-7"><Detail r={open} onClose={() => setOpenId(null)} /></div>}
        </div>
      )}
    </div>
  )
}

export function SaveReportDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { saveReport, risk, mode } = useData()
  const [title, setTitle] = useState('')
  const [notes, setNotes] = useState('')
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null)
  const [busy, setBusy] = useState(false)
  if (!open) return null
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4" role="dialog" aria-modal="true" aria-labelledby="save-report-title">
      <button className="absolute inset-0 bg-olive/40" aria-label="Close" onClick={onClose} />
      <Panel tone="hero" className="relative w-full max-w-lg p-6">
        <h2 id="save-report-title" className="font-display text-[20px] font-semibold text-ink">Save situation report</h2>
        <p className="mt-1 text-[13px] text-ink-2">
          Saves the current assessment for {risk.state === 'ok' ? risk.data.location.name : 'this station'}, with its measurements, sources and model version.
          {mode === 'demo' && ' The report is marked as demo data.'}
        </p>
        <form className="mt-4 space-y-3" onSubmit={async e => {
          e.preventDefault(); setBusy(true)
          const r = await saveReport(title, notes)
          setMsg({ ok: r.ok, text: r.message }); setBusy(false)
          if (r.ok) { setTitle(''); setNotes(''); setTimeout(() => { setMsg(null); onClose() }, 900) }
        }}>
          <label className="block text-[13px] font-semibold text-ink">Title
            <input value={title} onChange={e => setTitle(e.target.value)} maxLength={300} className={cx(inputCls, 'mt-1 font-normal')} placeholder={risk.state === 'ok' ? `${risk.data.location.name} situation report` : ''} />
          </label>
          <label className="block text-[13px] font-semibold text-ink">Notes
            <textarea value={notes} onChange={e => setNotes(e.target.value)} rows={3} maxLength={5000} className={cx(inputCls, 'mt-1 h-auto py-2 font-normal')} placeholder="Leave empty to use an automatic summary" />
          </label>
          {msg && <p role="status" className={cx('text-[13px]', msg.ok ? 'text-st-normal-ink' : 'text-st-danger-ink')}>{msg.text}</p>}
          <div className="flex justify-end gap-2 pt-1">
            <Button type="button" variant="ghost" onClick={onClose}>Cancel</Button>
            <Button type="submit" variant="primary" disabled={busy || risk.state !== 'ok'}>{busy ? 'Saving' : 'Save report'}</Button>
          </div>
        </form>
      </Panel>
    </div>
  )
}
