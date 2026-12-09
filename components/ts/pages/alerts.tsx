'use client'

import { useMemo, useState } from 'react'
import { CheckCheck, Info, BellRing } from 'lucide-react'
import { useData } from '../data'
import { Panel, PanelHead, Prov, SeverityPill, Button, Loading, ErrorState, Empty, cx, inputCls, severityRail, timeLabel } from '../ui'
import { PageHeader } from '../shell'
import { alertsLabel } from '../legacy-labels'
import { MeasureLine } from './shared'
import type { Alert, Severity } from '@/lib/api'

const SEVERITIES: Severity[] = ['Critical', 'Warning', 'Advisory', 'Informational']

function AlertCard({ alert }: { alert: Alert }) {
  const { user, acks, acknowledge, mode } = useData()
  const ack = acks?.state === 'ok' ? acks.data.find(a => a.alertId === alert.id) : undefined
  const [note, setNote] = useState('')
  const [open, setOpen] = useState(false)
  const [msg, setMsg] = useState('')
  const [busy, setBusy] = useState(false)

  async function submit() {
    setBusy(true)
    const r = await acknowledge(alert.id, note)
    setMsg(r.message)
    setBusy(false)
    if (r.ok) setOpen(false)
  }

  return (
    <li className="relative overflow-hidden rounded-2xl border border-line bg-card" data-alert-id={alert.id}>
      <span className={cx('absolute inset-y-0 left-0 w-1.5', severityRail(alert.severity))} aria-hidden />
      <div className="grid gap-4 p-4 pl-6 lg:grid-cols-[1fr_290px]">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            {mode === 'demo' && <span data-testid="simulated-alert" className="rounded-md bg-demo-bg px-1.5 py-0.5 text-[11px] font-semibold text-demo-ink">Simulated</span>}
            <SeverityPill severity={alert.severity} />
            <span className="text-[13.5px] font-semibold text-ink">{alert.station_name}</span>
            <span className="text-[12.5px] text-ink-3">{alert.hazard}</span>
            {alert.data_mode === 'demo' && <Prov kind="demo" />}
          </div>
          <h3 className="mt-2 font-display text-[16px] font-semibold text-ink">{alert.title}</h3>
          <p className="mt-1 text-[13.5px] text-ink-2"><MeasureLine alert={alert} /></p>
          <dl className="mt-3 grid gap-x-6 gap-y-1.5 text-[13px] sm:grid-cols-2">
            <div><dt className="text-ink-3">Triggering rule</dt><dd className="text-ink"><code className="text-[12px]">{alert.rule_id}</code>: {alert.condition}</dd></div>
            <div><dt className="text-ink-3">Threshold source</dt><dd className="text-ink">{alert.threshold.source}</dd></div>
            <div><dt className="text-ink-3">Evaluated</dt><dd className="tabular-nums text-ink">{timeLabel(alert.evaluated_at)}</dd></div>
            <div><dt className="text-ink-3">Observation time</dt><dd className="text-ink">{alert.observed_at ? timeLabel(alert.observed_at) : 'None (demo value)'}</dd></div>
          </dl>
        </div>
        <div className="rounded-xl bg-card-2 p-3.5">
          <p className="text-[12.5px] text-ink-3">Recommended action</p>
          <p className="mt-0.5 text-[13.5px] font-semibold leading-5 text-ink">{alert.recommended_action}</p>
          <p className="mt-2 text-[12.5px] text-ink-3">Responsible role</p>
          <p className="text-[13px] text-ink">{alert.responsible_role}</p>
          <div className="mt-3 border-t border-line pt-3">
            {!user ? (
              <p className="text-[12.5px] text-ink-2"><a href="/sign-in" className="font-semibold text-forest underline">Sign in</a> to record an acknowledgement.</p>
            ) : ack ? (
              <p className="flex items-start gap-1.5 text-[12.5px] text-st-normal-ink" data-testid="acknowledged">
                <CheckCheck size={15} className="mt-0.5 shrink-0" aria-hidden />
                <span>You acknowledged this on {timeLabel(ack.createdAt)}{ack.note ? `: “${ack.note}”` : '.'}</span>
              </p>
            ) : open ? (
              <div className="space-y-2">
                <label className="block text-[12.5px] text-ink-2" htmlFor={`note-${alert.id}`}>Note (optional)</label>
                <input id={`note-${alert.id}`} value={note} onChange={e => setNote(e.target.value)} maxLength={1000} className={cx(inputCls, 'h-9')} placeholder="For example: gauge reader informed" />
                <div className="flex gap-2">
                  <Button size="sm" variant="primary" onClick={submit} disabled={busy}>{busy ? 'Saving' : 'Record acknowledgement'}</Button>
                  <Button size="sm" variant="ghost" onClick={() => setOpen(false)}>Cancel</Button>
                </div>
              </div>
            ) : (
              <Button size="sm" onClick={() => { setOpen(true); setMsg('') }} disabled={acks?.state !== 'ok'}><CheckCheck size={14} aria-hidden />Acknowledge</Button>
            )}
            {msg && <p className="mt-1.5 text-[12px] text-ink-2" role="status">{msg}</p>}
          </div>
        </div>
      </div>
    </li>
  )
}

export function AlertsPage() {
  const { alerts, stations, acks, user, refresh, mode } = useData()
  const [station, setStation] = useState('all')
  const [sev, setSev] = useState<Severity[]>(SEVERITIES)
  const [ackFilter, setAckFilter] = useState<'all' | 'open' | 'acknowledged'>('all')
  const [from, setFrom] = useState('')
  const [to, setTo] = useState('')

  const ackIds = useMemo(() => new Set(acks?.state === 'ok' ? acks.data.map(a => a.alertId) : []), [acks])
  const list = alerts.state === 'ok' ? alerts.data.alerts : []
  const filtered = list.filter(a =>
    (station === 'all' || a.station_id === station) && sev.includes(a.severity) &&
    (ackFilter === 'all' || (ackFilter === 'acknowledged' ? ackIds.has(a.id) : !ackIds.has(a.id))),
  )
  const log = (acks?.state === 'ok' ? acks.data : []).filter(a => {
    const t = new Date(a.createdAt).getTime()
    return (!from || t >= new Date(`${from}T00:00:00`).getTime()) && (!to || t <= new Date(`${to}T23:59:59`).getTime())
  })
  const stationName = (id: string) => (stations.state === 'ok' ? stations.data.items.find(s => s.id === id)?.name : null) ?? id

  return (
    <div>
      <PageHeader title={alertsLabel(mode)} description={mode === 'demo' ? 'Simulated alerts: documented rules applied to fictional, simulated demo values. They are not real warnings. Each shows what triggered it, the threshold and its source, and who would be responsible for the recommended action.' : 'Every alert comes from a documented rule. Each shows what triggered it, the threshold and its source, and who is responsible for the recommended action.'} />
      <div className="mb-5 flex items-start gap-2 rounded-xl bg-card-2 p-3 text-[13px] text-ink-2">
        <Info size={16} className="mt-0.5 shrink-0" aria-hidden />
        <p>Acknowledging records, in TerraSense only, that you have seen an alert. It does not notify anyone, contact emergency services or dispatch any action. Acknowledgements are visible only to you.</p>
      </div>

      {alerts.state === 'loading' && <Panel className="p-6"><Loading rows={6} /></Panel>}
      {alerts.state === 'error' && <ErrorState error={alerts.error} onRetry={refresh} demoHref={mode === 'operational' ? '/legacy/demo' : undefined} />}
      {alerts.state === 'ok' && (
        <div className="space-y-6">
          <div className="flex flex-wrap items-center gap-2" aria-label="Filters">
            <label><span className="sr-only">Station</span>
              <select value={station} onChange={e => setStation(e.target.value)} className={cx(inputCls, 'w-auto pr-8')} data-testid="alert-station-filter">
                <option value="all">All stations</option>
                {stations.state === 'ok' && stations.data.items.map(s => <option key={s.id} value={s.id}>{s.name}</option>)}
              </select>
            </label>
            <div role="group" aria-label="Severity" className="flex flex-wrap gap-1.5">
              {SEVERITIES.map(s => {
                const on = sev.includes(s)
                return (
                  <button key={s} aria-pressed={on} data-severity-filter={s}
                    onClick={() => setSev(cur => (on ? cur.filter(x => x !== s) : [...cur, s]))}
                    className={cx('h-9 rounded-xl border px-3 text-[12.5px] font-semibold', on ? 'border-forest bg-forest text-on-forest' : 'border-line-strong bg-card text-ink-2')}>
                    {s} <span className="tabular-nums opacity-80">{alerts.data.counts_by_severity[s]}</span>
                  </button>
                )
              })}
            </div>
            {user && (
              <label><span className="sr-only">Acknowledgement</span>
                <select value={ackFilter} onChange={e => setAckFilter(e.target.value as typeof ackFilter)} className={cx(inputCls, 'w-auto pr-8')}>
                  <option value="all">Acknowledged and open</option>
                  <option value="open">Not acknowledged</option>
                  <option value="acknowledged">Acknowledged</option>
                </select>
              </label>
            )}
            <p className="text-[12.5px] text-ink-3" aria-live="polite">{filtered.length} of {list.length} alerts</p>
          </div>

          {filtered.length === 0 ? <Empty icon={BellRing} title="No alerts match" body={list.length ? 'Change the filters to see other alerts.' : 'No rule is triggered by the current values.'} /> : (
            SEVERITIES.filter(s => filtered.some(a => a.severity === s)).map(s => (
              <section key={s} aria-label={`${s} alerts`}>
                <h2 className="mb-2.5 font-display text-[17px] font-semibold text-ink">{s} <span className="text-ink-3 tabular-nums">({filtered.filter(a => a.severity === s).length})</span></h2>
                <ol className="space-y-3">{filtered.filter(a => a.severity === s).map(a => <AlertCard key={a.id} alert={a} />)}</ol>
              </section>
            ))
          )}

          {user && (
            <Panel className="p-5" aria-label="Your acknowledgements">
              <PanelHead as="h3" title="Your acknowledgements" description="Filter by the date you acknowledged."
                aside={<>
                  <label className="text-[12.5px] text-ink-2">From <input type="date" value={from} onChange={e => setFrom(e.target.value)} className={cx(inputCls, 'ml-1 h-9 w-auto')} data-testid="ack-from" /></label>
                  <label className="text-[12.5px] text-ink-2">To <input type="date" value={to} onChange={e => setTo(e.target.value)} className={cx(inputCls, 'ml-1 h-9 w-auto')} /></label>
                </>} />
              {acks?.state === 'error' ? <div className="mt-3"><ErrorState compact error={acks.error} /></div> : log.length === 0 ? (
                <p className="mt-3 text-[13.5px] text-ink-2">{acks?.state === 'ok' && acks.data.length ? 'No acknowledgements in this date range.' : 'You have not acknowledged any alerts yet.'}</p>
              ) : (
                <ul className="mt-3 divide-y divide-line text-[13.5px]" data-testid="ack-log">
                  {log.map(a => (
                    <li key={a.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                      <span><span className="font-semibold text-ink">{stationName(a.stationId)}</span> <code className="text-[12px] text-ink-2">{a.ruleId}</code>{a.note && <span className="text-ink-2">: “{a.note}”</span>}</span>
                      <span className="tabular-nums text-ink-3">{timeLabel(a.createdAt)}</span>
                    </li>
                  ))}
                </ul>
              )}
            </Panel>
          )}
        </div>
      )}
    </div>
  )
}
