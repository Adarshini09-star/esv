'use client'

import { useState } from 'react'
import { QuarantinedModel } from '../quarantine-note'
import { CloudOff, Ban } from 'lucide-react'
import { useData, HistoryRange } from '../data'
import { StageChart, ImportanceBars, FEATURE_LABELS } from '../charts'
import { Panel, PanelHead, Prov, Segmented, Loading, ErrorState, Val, provFromSourceType, timeLabel } from '../ui'
import { PageHeader } from '../shell'
import { scenariosLabel } from '../legacy-labels'
import { StationPicker } from './shared'
import type { SensorReadings } from '@/lib/api'

const MODEL_INPUTS: Array<keyof SensorReadings> = [
  'rainfall_24h_mm', 'rainfall_72h_mm', 'river_gauge_m', 'soil_saturation_pct',
  'elevation_m', 'slope_degrees', 'impervious_surface_pct', 'drainage_capacity_m3s',
]

export function ForecastsPage() {
  const { risk, history, historyRange, setHistoryRange, metrics, refresh, stations, mode } = useData()
  const [hours, setHours] = useState(24)

  if (stations.state === 'error') return <><PageHeader title={scenariosLabel(mode)} /><ErrorState error={stations.error} onRetry={refresh} demoHref={mode === 'operational' ? '/legacy/demo' : undefined} /></>

  return (
    <div>
      <PageHeader
        title={scenariosLabel(mode)}
        description="Simulated scenario windows for the fictional demo sites. No forecast model exists, so none of these views is a forecast. Kept separate from rule-based monitoring, which compares the current stage with thresholds."
        aside={<StationPicker />}
      />
      {risk.state === 'loading' && <Panel className="p-6"><Loading rows={8} /></Panel>}
      {risk.state === 'error' && <ErrorState error={risk.error} onRetry={refresh} />}
      {risk.state === 'ok' && (() => {
        const d = risk.data
        const f = d.forecast
        const h = f.horizons.find(x => x.hours === hours)!
        const cur = f.current_conditions_model
        return (
          <div className="space-y-5">
            <div className="grid gap-5 xl:grid-cols-12">
              <Panel tone="hero" className="p-5 sm:p-6 xl:col-span-7">
                <PanelHead title="Scenario view" description="Each view is a simulated window; none is a forecast." aside={
                  <Segmented<number> label={scenariosLabel(mode)} value={hours} onChange={setHours} options={[24, 48, 72].map(x => ({ value: x, label: `${x} h view` }))} />
                } />
                <div className="mt-5 grid gap-3 sm:grid-cols-2" data-testid="horizon-state" data-available={String(h.available)}>
                  <div className="rounded-xl border border-dashed border-line-strong p-4">
                    <p className="text-[13px] font-semibold text-ink-2">Probability of crossing the warning level</p>
                    {h.available && h.warning_probability !== null
                      ? <p className="mt-1 font-display text-[36px] font-semibold text-ink">{(h.warning_probability * 100).toFixed(0)}%</p>
                      : <p className="mt-2 flex items-center gap-2 font-display text-[17px] font-semibold text-ink"><CloudOff size={17} aria-hidden />No {hours}-hour model</p>}
                  </div>
                  <div className="rounded-xl border border-dashed border-line-strong p-4">
                    <p className="text-[13px] font-semibold text-ink-2">Probability of crossing the danger level</p>
                    <p className="mt-2 flex items-center gap-2 font-display text-[17px] font-semibold text-ink"><Ban size={17} aria-hidden />{f.danger_level_supported ? 'Not available' : 'Not supported yet'}</p>
                  </div>
                </div>
                <p className="mt-3 text-[13px] leading-5 text-ink-2">{h.reason}</p>
                <div className="mt-5 flex flex-wrap items-center justify-between gap-2">
                  <p className="flex items-center gap-2 text-[14px] font-semibold text-ink">Recent river stage <Prov kind="synthetic" /></p>
                  <Segmented<HistoryRange> label="History range" value={historyRange} onChange={setHistoryRange}
                    options={[{ value: '24 hours', label: '24 h' }, { value: '7 days', label: '7 days' }, { value: '30 days', label: '30 days' }]} />
                </div>
                {history.state === 'ok' ? <StageChart points={history.data.points} warning={d.gauge.warning_level_m} danger={d.gauge.danger_level_m} height={230} />
                  : history.state === 'error' ? <ErrorState compact error={history.error} /> : <Loading rows={4} />}
                <p className="text-[12.5px] text-ink-3">Forecast trend: not shown, because no forecast series exists. The chart shows history only.</p>
              </Panel>

              <Panel tone="hero" className="p-5 sm:p-6 xl:col-span-5">
                <PanelHead title="Current-conditions model" aside={<Prov kind="model-synthetic" />} />
                {cur.probability === null ? <QuarantinedModel className="mt-3" /> : (<>
                <p className="mt-3 font-display text-[44px] font-semibold leading-none tabular-nums text-ink">{(cur.probability * 100).toFixed(1)}%</p>
                <p className="mt-3 text-[13.5px] leading-6 text-ink-2">
                  Developer override: the quarantined synthetic model&apos;s score for the fictional inputs on screen. It estimates a synthetic flood label (a threshold on a hand-written formula), not the chance of crossing a warning level, and it is not calibrated.
                </p></>)}
                <dl className="mt-4 grid grid-cols-2 gap-3 text-[13px]">
                  <div className="rounded-xl bg-card-2 p-3"><dt className="text-ink-3">Model version</dt><dd className="mt-0.5 break-all font-semibold text-ink">{cur.model_version}</dd></div>
                  <div className="rounded-xl bg-card-2 p-3"><dt className="text-ink-3">Prediction time</dt><dd className="mt-0.5 font-semibold tabular-nums text-ink">{timeLabel(d.generated_at)}</dd></div>
                  <div className="rounded-xl bg-card-2 p-3"><dt className="text-ink-3">Training data</dt><dd className="mt-0.5 font-semibold text-ink">{cur.training_data}</dd></div>
                  <div className="rounded-xl bg-card-2 p-3"><dt className="text-ink-3">Calibrated</dt><dd className="mt-0.5 font-semibold text-ink">{cur.calibrated ? 'Yes' : 'No'}</dd></div>
                </dl>
              </Panel>
            </div>

            <div className="grid gap-5 lg:grid-cols-2">
              <Panel className="p-5">
                <PanelHead as="h3" title="Model inputs" description="The values the model scored, with their source." />
                <ul className="mt-3 divide-y divide-line text-[13.5px]">
                  {MODEL_INPUTS.map(k => (
                    <li key={k} className="flex items-center justify-between gap-3 py-2">
                      <span className="text-ink-2">{FEATURE_LABELS[k]}</span>
                      <span className="flex items-center gap-2"><Val v={d.readings[k].value} digits={2} className="font-semibold" /><Prov kind={provFromSourceType(d.readings[k].source_type)} /></span>
                    </li>
                  ))}
                </ul>
              </Panel>
              <Panel className="p-5">
                <PanelHead as="h3" title="Global feature importance"
                  description="How much the model relies on each input across its synthetic training data. This is not SHAP and does not explain this particular prediction; per-prediction SHAP values arrive with the retrained model." />
                <div className="mt-4">
                  {metrics.state === 'ok' ? <ImportanceBars items={metrics.data.feature_importances} />
                    : metrics.state === 'error' && metrics.error.code === 'legacy_model_quarantined' ? <QuarantinedModel />
                    : metrics.state === 'error' ? <ErrorState compact error={metrics.error} /> : <Loading />}
                </div>
              </Panel>
            </div>
          </div>
        )
      })()}
    </div>
  )
}
