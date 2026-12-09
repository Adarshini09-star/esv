'use client'

import { useEffect, useState } from 'react'
import { QuarantinedModel } from '../quarantine-note'
import { ArrowRight, CloudOff, Droplets, Sprout, Waves, CloudRain } from 'lucide-react'
import { useData } from '../data'
import { Landscape } from '../landscape'
import { GaugeStaff } from '../gauge-staff'
import { StageChart } from '../charts'
import {
  Panel, PanelHead, Prov, StatusPill, SeverityPill, Segmented, Loading, ErrorState, Empty, Val, cx, signed,
  statusDot, severityRail, provFromSourceType,
} from '../ui'
import type { ViewKey } from '../shell'
import { alertsLabel, scenariosLabel } from '../legacy-labels'
import { HistoryRange } from '../data'
import { StationPicker, ObservationTime, RainCategory, MeasureLine } from './shared'

function greeting(d: Date) {
  const h = d.getHours()
  return h < 12 ? 'Good morning' : h < 17 ? 'Good afternoon' : 'Good evening'
}

function Welcome() {
  const { user, mode, selectedStation, fetchedAt, stations } = useData()
  const [now, setNow] = useState<Date | null>(null)
  useEffect(() => {
    setNow(new Date())
    const t = setInterval(() => setNow(new Date()), 30_000)
    return () => clearInterval(t)
  }, [])
  const name = user?.name?.trim() || (mode === 'demo' ? 'demo visitor' : 'Disaster Monitoring Officer')
  return (
    <section className="contour-bg relative overflow-hidden rounded-[26px] bg-card-2 px-6 pb-6 pt-7 sm:px-8">
      <div className="relative z-10 max-w-[620px]">
        <h1 className="font-display text-[30px] font-semibold leading-9 text-ink sm:text-[34px] sm:leading-10">
          {now ? greeting(now) : 'Hello'}, {name}.
        </h1>
        <p className="mt-2 text-[15px] leading-6 text-ink-2" data-testid="welcome-subtitle">{mode === 'demo' ? 'Legacy Phase 0 Demo: explore simulated monitoring of fictional sites. Nothing here is a real observation, alert or forecast.' : 'Archived dashboard design. No operational data source is connected, so no river conditions are shown.'}</p>
        <dl className="mt-5 grid grid-cols-1 gap-x-8 gap-y-2 text-[13px] sm:grid-cols-3">
          <div>
            <dt className="text-ink-3">Date and time</dt>
            <dd className="font-semibold text-ink tabular-nums">{now ? now.toLocaleString(undefined, { weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }) : '—'}</dd>
          </div>
          <div>
            <dt className="text-ink-3">Monitoring region</dt>
            <dd className="font-semibold text-ink">{selectedStation ? `${selectedStation.region}${mode === 'demo' ? ' (fictional)' : ''}` : 'No station selected'}</dd>
          </div>
          <div>
            <dt className="text-ink-3">Data freshness</dt>
            <dd className="font-semibold text-ink" data-testid="freshness">
              {fetchedAt ? `Loaded ${fetchedAt.toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' })}` : stations.state === 'error' ? 'Nothing loaded' : 'Loading'}
              {fetchedAt && <span className="block text-[12px] font-normal text-ink-2">{mode === 'demo' ? 'Demo values have no observation time' : 'Observation times shown per reading'}</span>}
            </dd>
          </div>
        </dl>
      </div>
      <Landscape className="pointer-events-none absolute -bottom-1 right-0 hidden w-[440px] md:block" />
    </section>
  )
}

function SituationStrip({ go }: { go: (v: ViewKey) => void }) {
  const { stations, mode } = useData()
  if (stations.state === 'loading') return <Panel className="p-5"><Loading rows={2} /></Panel>
  if (stations.state === 'error') return null
  const { summary, items } = stations.data
  const warned = items.filter(i => i.gauge.status === 'warning' || i.gauge.status === 'danger')
  const approaching = items.filter(i => i.gauge.status === 'approaching')
  return (
    <section aria-label="Situation summary" className="grid gap-3 md:grid-cols-[1.25fr_1fr_1fr_1fr]">
      <button onClick={() => go('alerts')} data-testid="summary-warnings"
        className={cx('rounded-2xl p-5 text-left transition-colors', warned.length ? 'bg-st-warning-bg hover:brightness-[0.98]' : 'bg-card hover:bg-card-2 border border-line')}>
        <p className="flex flex-wrap items-center gap-2 text-[13px] font-semibold text-ink-2">{alertsLabel(mode)}{mode === 'demo' && <Prov kind="demo" />}</p>
        <p className="mt-1 font-display text-[40px] font-semibold leading-none tabular-nums text-ink">{summary.active_flood_warnings}</p>
        <p className="mt-2 text-[12.5px] text-ink-2">
          {warned.length ? `Above warning level: ${warned.map(w => w.name).join(', ')}` : 'No station above its warning level'}
        </p>
      </button>
      <div className="rounded-2xl border border-line bg-card p-5" data-testid="summary-reporting">
        <p className="text-[13px] font-semibold text-ink-2">Stations reporting data</p>
        <p className="mt-1 font-display text-[28px] font-semibold leading-none tabular-nums text-ink">
          {summary.stations_reporting}<span className="text-[16px] text-ink-3"> of {summary.stations_total}</span>
        </p>
        <div className="mt-3 flex gap-1.5" aria-label="Station status">
          {items.map(i => (
            <span key={i.id} title={`${i.name}: ${i.gauge.status_label}`} className={cx('h-2 flex-1 rounded-full', statusDot(i.gauge.status))} />
          ))}
        </div>
      </div>
      <div className="rounded-2xl border border-line bg-card p-5" data-testid="summary-approaching">
        <p className="text-[13px] font-semibold text-ink-2">Approaching warning level</p>
        <p className="mt-1 font-display text-[28px] font-semibold leading-none tabular-nums text-ink">{summary.stations_approaching_warning}</p>
        <p className="mt-2 text-[12.5px] text-ink-2">{approaching.length ? approaching.map(a => a.name).join(', ') : 'None within the approach margin'}</p>
      </div>
      <div className="rounded-2xl border border-dashed border-line-strong p-5" data-testid="summary-forecasts">
        <p className="text-[13px] font-semibold text-ink-2">{scenariosLabel(mode)}: none available</p>
        <p className="mt-1 font-display text-[18px] font-semibold leading-6 text-ink-2">{summary.forecasts_requiring_attention ?? 'None available'}</p>
        <p className="mt-1 text-[12.5px] text-ink-3">{summary.forecasts_note}</p>
      </div>
    </section>
  )
}

function RiverPanel({ go }: { go: (v: ViewKey) => void }) {
  const { risk, history, historyRange, setHistoryRange, refresh } = useData()
  return (
    <Panel tone="hero" className="p-5 sm:p-6 xl:col-span-8" aria-label="River monitoring">
      <PanelHead
        title={risk.state === 'ok' ? `${risk.data.location.name} river gauge` : 'River gauge'}
        description="Observed stage against the station's warning and danger levels. Rule-based monitoring, separate from the flood model."
        aside={<StationPicker />}
      />
      {risk.state === 'loading' && <Loading rows={6} className="mt-6" />}
      {risk.state === 'error' && <div className="mt-5"><ErrorState error={risk.error} onRetry={refresh} /></div>}
      {risk.state === 'ok' && (() => {
        const g = risk.data.gauge
        return (
          <div className="mt-5 grid gap-6 md:grid-cols-[210px_1fr]">
            <div className="flex flex-col items-center">
              <GaugeStaff stage={g.stage_m} warning={g.warning_level_m} danger={g.danger_level_m} title={`${risk.data.location.name} gauge`} height={290} />
            </div>
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-2">
                <StatusPill status={g.status} />
                <Prov kind={provFromSourceType(g.source_type)} />
              </div>
              <dl className="mt-4 grid grid-cols-2 gap-x-6 gap-y-3 sm:grid-cols-3">
                <div><dt className="text-[12.5px] text-ink-3">Current stage</dt><dd className="font-display text-[26px] font-semibold text-ink"><Val v={g.stage_m} unit="m" digits={2} /></dd></div>
                <div><dt className="text-[12.5px] text-ink-3">Warning level</dt><dd className="text-[17px] font-semibold text-st-warning-ink"><Val v={g.warning_level_m} unit="m" digits={2} /></dd></div>
                <div><dt className="text-[12.5px] text-ink-3">Danger level</dt><dd className="text-[17px] font-semibold text-st-danger-ink"><Val v={g.danger_level_m} unit="m" digits={2} /></dd></div>
                <div><dt className="text-[12.5px] text-ink-3">Difference from warning level</dt><dd className="text-[15px] font-semibold tabular-nums text-ink">{g.margin_to_warning_m === null ? 'Not available' : `${signed(g.margin_to_warning_m)} m`}</dd></div>
                <div><dt className="text-[12.5px] text-ink-3">Last observation</dt><dd className="text-[13.5px] text-ink"><ObservationTime iso={g.observed_at} sourceType={g.source_type} /></dd></div>
                <div><dt className="text-[12.5px] text-ink-3">Threshold source</dt><dd className="text-[12.5px] leading-5 text-ink-2">{g.threshold_source ?? 'Not available'}</dd></div>
              </dl>
              <div className="mt-5 flex flex-wrap items-center justify-between gap-2">
                <p className="flex items-center gap-2 text-[13px] font-semibold text-ink">River stage over time <Prov kind="synthetic" /></p>
                <Segmented<HistoryRange> label="History range" value={historyRange} onChange={setHistoryRange}
                  options={[{ value: '24 hours', label: '24 h' }, { value: '7 days', label: '7 days' }, { value: '30 days', label: '30 days' }]} />
              </div>
              {history.state === 'ok' ? (
                <StageChart points={history.data.points} warning={g.warning_level_m} danger={g.danger_level_m} height={210} />
              ) : history.state === 'error' ? <ErrorState compact error={history.error} /> : <Loading rows={4} />}
              <button onClick={() => go('monitoring')} className="mt-1 inline-flex items-center gap-1 text-[13px] font-semibold text-forest hover:underline">
                Open situation monitoring <ArrowRight size={14} aria-hidden />
              </button>
            </div>
          </div>
        )
      })()}
    </Panel>
  )
}

export function ForecastPanel({ go, compact = true }: { go?: (v: ViewKey) => void; compact?: boolean }) {
  const { risk, mode } = useData()
  const [hours, setHours] = useState(24)
  return (
    <Panel tone="hero" className={cx('p-5 sm:p-6', compact && 'xl:col-span-4')} aria-label={scenariosLabel(mode)}>
      <PanelHead title={scenariosLabel(mode)} description="Simulated scenario windows. No forecast model exists, so no view shows a forecast." aside={mode === 'demo' ? <Prov kind="scenario" /> : undefined} />
      <Segmented<number> className="mt-4" label={scenariosLabel(mode)} value={hours} onChange={setHours}
        options={[24, 48, 72].map(h => ({ value: h, label: `${h} h view` }))} />
      {risk.state === 'loading' && <Loading className="mt-4" />}
      {risk.state === 'error' && <div className="mt-4"><ErrorState compact error={risk.error} /></div>}
      {risk.state === 'ok' && (() => {
        const f = risk.data.forecast
        const h = f.horizons.find(x => x.hours === hours)
        const cur = f.current_conditions_model
        return (
          <>
            <div className="mt-4 rounded-xl border border-dashed border-line-strong p-4" data-testid="horizon-state" data-available={String(Boolean(h?.available))}>
              {h?.available && h.warning_probability !== null ? (
                <p className="font-display text-[34px] font-semibold text-ink">{(h.warning_probability * 100).toFixed(0)}%</p>
              ) : (
                <>
                  <p className="flex items-center gap-2 font-display text-[16px] font-semibold text-ink"><CloudOff size={17} aria-hidden />No forecast model for the {hours} h view</p>
                  <p className="mt-1 text-[13px] leading-5 text-ink-2">{h?.reason}</p>
                </>
              )}
            </div>
            <div className="mt-4 border-t border-line pt-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="text-[13px] font-semibold text-ink">Current-conditions model</p>
                <Prov kind="model-synthetic" />
              </div>
              {cur.probability === null ? <QuarantinedModel className="mt-2" /> : (<>
              <p className="mt-1 font-display text-[30px] font-semibold tabular-nums text-ink">{(cur.probability * 100).toFixed(1)}%</p>
              <p className="text-[12.5px] leading-5 text-ink-2">
                Developer override: the quarantined synthetic model&apos;s score for fictional inputs. Its target is a synthetic flood label, not a gauge threshold, and it is not calibrated. Not a forecast.
              </p></>)}
            </div>
            {go && compact && (
              <button onClick={() => go('forecasts')} className="mt-3 inline-flex items-center gap-1 text-[13px] font-semibold text-forest hover:underline">
                Open {scenariosLabel(mode).toLowerCase()} <ArrowRight size={14} aria-hidden />
              </button>
            )}
          </>
        )
      })()}
    </Panel>
  )
}

function Conditions() {
  const { risk } = useData()
  if (risk.state !== 'ok') return (
    <Panel className="p-5 xl:col-span-5"><PanelHead as="h3" title="Rainfall and ground conditions" />{risk.state === 'loading' ? <Loading /> : <ErrorState compact error={risk.error} />}</Panel>
  )
  const r = risk.data.readings
  const rows: Array<{ key: string; label: string; icon: typeof Waves; node: React.ReactNode; extra?: React.ReactNode; src: string }> = [
    { key: 'r24', label: 'Rainfall, last 24 h', icon: CloudRain, node: <Val v={r.rainfall_24h_mm.value} unit="mm" />, extra: <RainCategory mm={r.rainfall_24h_mm.value} />, src: r.rainfall_24h_mm.source_type },
    { key: 'r72', label: 'Rainfall, last 72 h', icon: CloudRain, node: <Val v={r.rainfall_72h_mm.value} unit="mm" />, extra: <span className="text-[12px] text-ink-3">includes the last 24 h</span>, src: r.rainfall_72h_mm.source_type },
    { key: 'soil', label: 'Soil moisture', icon: Sprout, node: <Val v={r.soil_saturation_pct.value} unit="% saturation" digits={0} />,
      extra: <span className="mt-1 block h-1.5 w-full rounded-full bg-card-2"><span className="block h-full rounded-full bg-forest" style={{ width: `${r.soil_saturation_pct.value ?? 0}%` }} /></span>, src: r.soil_saturation_pct.source_type },
  ]
  return (
    <Panel className="p-5 xl:col-span-5" aria-label="Rainfall and ground conditions">
      <PanelHead as="h3" title="Rainfall and ground conditions" description="Values feeding both the alert rules and the model." />
      <ul className="mt-4 divide-y divide-line">
        {rows.map(row => (
          <li key={row.key} className="grid grid-cols-[1fr_auto] items-start gap-3 py-3">
            <div>
              <p className="flex items-center gap-2 text-[13px] text-ink-2"><row.icon size={15} aria-hidden />{row.label}</p>
              <div className="mt-0.5">{row.extra}</div>
            </div>
            <div className="text-right">
              <p className="text-[18px] font-semibold text-ink">{row.node}</p>
              <Prov kind={provFromSourceType(row.src)} />
            </div>
          </li>
        ))}
        <li className="grid grid-cols-[1fr_auto] items-start gap-3 py-3" data-testid="discharge">
          <p className="flex items-center gap-2 text-[13px] text-ink-2"><Droplets size={15} aria-hidden />River discharge</p>
          <div className="text-right">
            <p className="text-[13.5px] font-semibold text-ink-3">Not available</p>
            <Prov kind="unavailable" />
          </div>
        </li>
      </ul>
      <p className="mt-2 text-[12px] text-ink-3">No observation time: these are demo values. Discharge needs a gauge rating curve or a discharge source (Phase 1).</p>
    </Panel>
  )
}

function AlertsPreview({ go }: { go: (v: ViewKey) => void }) {
  const { alerts, refresh, mode } = useData()
  return (
    <Panel className="p-5 xl:col-span-7" aria-label={alertsLabel(mode)}>
      <PanelHead as="h3" title={alertsLabel(mode)}
        description={mode === 'demo' ? 'Simulated alerts from documented rules applied to fictional demo values. Not real warnings.' : 'From documented rules; each shows its trigger, threshold and the role responsible.'}
        aside={<button onClick={() => go('alerts')} className="inline-flex items-center gap-1 text-[13px] font-semibold text-forest hover:underline">All alerts <ArrowRight size={14} aria-hidden /></button>} />
      {alerts.state === 'loading' && <Loading className="mt-4" />}
      {alerts.state === 'error' && <div className="mt-4"><ErrorState compact error={alerts.error} onRetry={refresh} /></div>}
      {alerts.state === 'ok' && (alerts.data.alerts.length === 0 ? (
        <div className="mt-4"><Empty title="No alerts" body="No rule is triggered by the current values." /></div>
      ) : (
        <ol className="mt-4 space-y-2.5">
          {alerts.data.alerts.slice(0, 4).map(a => (
            <li key={a.id} className="relative overflow-hidden rounded-xl bg-card-2 py-3 pl-5 pr-4" data-alert-id={a.id}>
              <span className={cx('absolute inset-y-0 left-0 w-1.5', severityRail(a.severity))} aria-hidden />
              <div className="flex flex-wrap items-center gap-2">
                <SeverityPill severity={a.severity} />
                <span className="text-[13px] font-semibold text-ink">{a.station_name}</span>
                {a.data_mode === 'demo' && <Prov kind="demo" />}
              </div>
              <p className="mt-1.5 text-[14px] font-semibold text-ink">{a.title}</p>
              <p className="text-[13px] tabular-nums text-ink-2">
                <MeasureLine alert={a} />
              </p>
              <p className="mt-1 text-[13px] text-ink"><span className="text-ink-3">Recommended action:</span> {a.recommended_action}</p>
            </li>
          ))}
        </ol>
      ))}
    </Panel>
  )
}

export function OverviewPage({ go }: { go: (v: ViewKey) => void }) {
  const { stations, refresh, mode } = useData()
  return (
    <div className="space-y-5">
      <Welcome />
      {stations.state === 'error' ? (
        <ErrorState error={stations.error} onRetry={refresh} demoHref={mode === 'operational' ? '/legacy/demo' : undefined} />
      ) : (
        <>
          <SituationStrip go={go} />
          <div className="grid gap-5 xl:grid-cols-12">
            <RiverPanel go={go} />
            <ForecastPanel go={go} />
          </div>
          <div className="grid gap-5 xl:grid-cols-12">
            <Conditions />
            <AlertsPreview go={go} />
          </div>
        </>
      )}
    </div>
  )
}
