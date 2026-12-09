'use client'

import { useData } from '../data'
import { QuarantinedModel } from '../quarantine-note'
import { Panel, PanelHead, Prov, ProvKind, Loading, ErrorState, SeverityPill } from '../ui'
import { PageHeader } from '../shell'

const DATA_TYPES: Array<{ kind: ProvKind; meaning: string }> = [
  { kind: 'observed', meaning: 'Measured at a station. None connected yet.' },
  { kind: 'forecast', meaning: 'Output of a weather or river forecast model. None connected yet.' },
  { kind: 'reanalysis', meaning: 'Model reconstruction of past conditions. None connected yet.' },
  { kind: 'derived', meaning: 'Calculated from other values, such as the difference from the warning level.' },
  { kind: 'scenario', meaning: 'Result of inputs changed in the scenario simulator. Never stored as an observation.' },
  { kind: 'demo', meaning: 'Hardcoded value for a fictional site, used to show how the interface works.' },
  { kind: 'synthetic', meaning: 'Generated curves around demo values. Not a historical record.' },
  { kind: 'model-synthetic', meaning: 'Output of the flood model, which was trained on generated data.' },
  { kind: 'unavailable', meaning: 'No source provides this value yet. Nothing is shown in its place.' },
]

const PLANNED = [
  ['River stage and official warning/danger levels', 'Central Water Commission flood forecasting stations; state water resources department'],
  ['Daily rainfall', 'IMD 0.25° gridded rainfall'],
  ['Rainfall, temperature, soil moisture history', 'ERA5 / ERA5-Land reanalysis (Open-Meteo historical API)'],
  ['River discharge forecast', 'GloFAS (Open-Meteo flood API); model output, not observation'],
]

export function MethodologyPage() {
  const { rules, metrics, mode, refresh } = useData()
  return (
    <div className="space-y-5">
      <PageHeader title="Data sources and methodology" description="Where every value comes from, the rules that produce statuses and alerts, and what the flood model can and cannot tell you." />

      <Panel className="p-5 sm:p-6">
        <PanelHead title="Data in use" />
        <p className="mt-2 text-[14px] leading-6 text-ink-2 max-w-[75ch]">
          {mode === 'demo'
            ? 'Demo mode uses four fictional sites. Their readings, warning levels and danger levels are hardcoded demo values with no observation time. History charts show generated curves.'
            : 'No operational data source is connected yet. The operational view shows nothing until one is.'}
        </p>
        <h3 className="mt-5 font-display text-[15px] font-semibold text-ink">Planned sources for the Karnataka pilot (not connected)</h3>
        <div className="mt-2 overflow-x-auto">
          <table className="w-full min-w-[560px] text-[13.5px]"><tbody className="divide-y divide-line">
            {PLANNED.map(([what, src]) => <tr key={what}><td className="py-2 pr-4 text-ink">{what}</td><td className="py-2 text-ink-2">{src}</td></tr>)}
          </tbody></table>
        </div>
      </Panel>

      <Panel className="p-5 sm:p-6">
        <PanelHead title="How values are labelled" description="Every value on screen carries one of these tags." />
        <ul className="mt-3 grid gap-2 sm:grid-cols-2">
          {DATA_TYPES.map(t => <li key={t.kind} className="flex items-start gap-3 rounded-xl bg-card-2 p-3 text-[13px]"><Prov kind={t.kind} className="shrink-0" /><span className="text-ink-2">{t.meaning}</span></li>)}
        </ul>
      </Panel>

      {rules.state === 'loading' && <Panel className="p-6"><Loading /></Panel>}
      {rules.state === 'error' && <ErrorState error={rules.error} onRetry={refresh} />}
      {rules.state === 'ok' && (
        <>
          <Panel className="p-5 sm:p-6" data-testid="status-rules">
            <PanelHead title="Station status rules" description="Rule-based monitoring: the current stage compared with the station's own thresholds. Independent of the flood model." />
            <ul className="mt-3 divide-y divide-line text-[13.5px]">
              {rules.data.station_status.rules.map(r => (
                <li key={r.status} className="grid gap-1 py-2 sm:grid-cols-[14rem_1fr]">
                  <span className="font-semibold text-ink">{rules.data.station_status.labels[r.status]}</span>
                  <span className="text-ink-2">{r.condition}{r.note && <span className="block text-[12.5px] text-ink-3">{r.note}</span>}</span>
                </li>
              ))}
            </ul>
          </Panel>
          <Panel className="p-5 sm:p-6" data-testid="alert-rules">
            <PanelHead title="Alert rules" description="The complete list. Recommended actions are fixed text from these rules, not generated." />
            <div className="mt-3 overflow-x-auto">
              <table className="w-full min-w-[860px] text-[13px]">
                <thead><tr className="border-b border-line text-left text-ink-3"><th className="py-2 pr-3 font-semibold">Rule</th><th className="py-2 pr-3 font-semibold">Severity</th><th className="py-2 pr-3 font-semibold">Condition</th><th className="py-2 pr-3 font-semibold">Threshold source</th><th className="py-2 pr-3 font-semibold">Recommended action</th><th className="py-2 font-semibold">Role</th></tr></thead>
                <tbody className="divide-y divide-line align-top">
                  {rules.data.alert_rules.map(r => (
                    <tr key={r.id}>
                      <td className="py-2 pr-3"><code className="text-[12px] text-ink">{r.id}</code></td>
                      <td className="py-2 pr-3"><SeverityPill severity={r.severity} /></td>
                      <td className="py-2 pr-3 text-ink">{r.condition}</td>
                      <td className="py-2 pr-3 text-ink-2">{r.threshold_source}</td>
                      <td className="py-2 pr-3 text-ink">{r.action}</td>
                      <td className="py-2 text-ink-2">{r.role}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Panel>
        </>
      )}

      <Panel className="p-5 sm:p-6">
        <PanelHead title="Flood model" aside={<Prov kind="model-synthetic" />} />
        {metrics.state === 'ok' ? (
          <div className="mt-3 space-y-3 text-[13.5px] leading-6 text-ink-2 max-w-[78ch]">
            <p>{metrics.data.provenance.warning}</p>
            <p>Type: {metrics.data.model_type}. Inputs: {metrics.data.features.length}. Version: <code className="text-[12px]">{metrics.data.model_version}</code>. Base rate of the flood class in its data: {(metrics.data.positive_rate * 100).toFixed(1)}%.</p>
            <p>It has no forecast horizon, so the 24, 48 and 72-hour forecasts show as unavailable. Its stored accuracy figures are not displayed, because they measure agreement with the formula that generated the labels, not flood skill.</p>
          </div>
        ) : metrics.state === 'error' && metrics.error.code === 'legacy_model_quarantined' ? <QuarantinedModel className="mt-3" />
          : metrics.state === 'error' ? <div className="mt-3"><ErrorState compact error={metrics.error} /></div> : <Loading className="mt-3" />}
      </Panel>
    </div>
  )
}
