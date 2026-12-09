'use client'

import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { RotateCcw, ArrowRight, CloudOff } from 'lucide-react'
import { useData } from '../data'
import { GaugeStaff } from '../gauge-staff'
import { api, ApiError, WhatIfResponse, StationStatus } from '@/lib/api'
import { Panel, PanelHead, Prov, StatusPill, SeverityPill, NumberSlider, Button, Loading, ErrorState, Empty, cx, signed } from '../ui'
import { PageHeader } from '../shell'
import { StationPicker, MeasureLine } from './shared'

interface Inputs { rainfall_24h_mm: number; antecedent_mm: number; river_gauge_m: number; soil_saturation_pct: number }

const STATUS_RANK: Record<StationStatus, number> = { unknown: -1, normal: 0, approaching: 1, warning: 2, danger: 3 }

export function ScenarioPage() {
  const { risk, mode, stations, refresh } = useData()
  const [inputs, setInputs] = useState<Inputs | null>(null)
  const [result, setResult] = useState<WhatIfResponse | null>(null)
  const [error, setError] = useState<ApiError | null>(null)
  const [busy, setBusy] = useState(false)
  const seq = useRef(0)
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null)

  const baseline = useMemo<Inputs | null>(() => {
    if (risk.state !== 'ok') return null
    const r = risk.data.sensor_readings
    return { rainfall_24h_mm: r.rainfall_24h_mm, antecedent_mm: Math.round((r.rainfall_72h_mm - r.rainfall_24h_mm) * 10) / 10, river_gauge_m: r.river_gauge_m, soil_saturation_pct: r.soil_saturation_pct }
  }, [risk])
  const stationId = risk.state === 'ok' ? risk.data.location.id : null

  const run = useCallback(async (inp: Inputs, id: string) => {
    const n = ++seq.current
    setBusy(true)
    const res = await api<WhatIfResponse>(`risk/${id}/what-if?mode=${mode}`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        rainfall_24h_mm: inp.rainfall_24h_mm,
        rainfall_72h_mm: Math.round((inp.rainfall_24h_mm + inp.antecedent_mm) * 10) / 10,
        river_gauge_m: inp.river_gauge_m,
        soil_saturation_pct: inp.soil_saturation_pct,
      }),
    })
    if (n !== seq.current) return
    if (res.ok) { setResult(res.data); setError(null) } else { setResult(null); setError(res.error) }
    setBusy(false)
  }, [mode])

  // New station: start from its baseline.
  useEffect(() => {
    if (baseline && stationId) { setInputs(baseline); run(baseline, stationId) }
  }, [baseline, stationId, run])

  const change = (patch: Partial<Inputs>) => {
    if (!inputs || !stationId) return
    const next = { ...inputs, ...patch }
    setInputs(next)
    if (timer.current) clearTimeout(timer.current)
    timer.current = setTimeout(() => run(next, stationId), 250)
  }
  const reset = () => { if (baseline && stationId) { setInputs(baseline); run(baseline, stationId) } }

  const changes = useMemo(() => {
    if (!inputs || !baseline) return []
    const rows: string[] = []
    const d = (a: number, b: number, unit: string, label: string, digits = 1) => {
      if (Math.abs(a - b) > 1e-9) rows.push(`${label}: ${b.toFixed(digits)} → ${a.toFixed(digits)} ${unit} (${signed(a - b, digits)} ${unit})`)
    }
    d(inputs.rainfall_24h_mm, baseline.rainfall_24h_mm, 'mm', 'Rainfall, last 24 h')
    d(inputs.antecedent_mm, baseline.antecedent_mm, 'mm', 'Rainfall 24–72 h ago')
    d(inputs.river_gauge_m, baseline.river_gauge_m, 'm', 'River stage', 2)
    d(inputs.soil_saturation_pct, baseline.soil_saturation_pct, '%', 'Soil saturation', 0)
    return rows
  }, [inputs, baseline])

  if (stations.state === 'error') return <><PageHeader title="Scenario simulator" /><ErrorState error={stations.error} onRetry={refresh} demoHref={mode === 'operational' ? '/legacy/demo' : undefined} /></>

  return (
    <div>
      <PageHeader
        title="Scenario simulator"
        description="Change the conditions at a station and see how the alert rules and the model respond. Results are simulated scenarios: they are never saved as observations."
        aside={<><StationPicker /><Button onClick={reset} disabled={!baseline}><RotateCcw size={15} aria-hidden />Reset scenario</Button></>}
      />
      {risk.state === 'loading' || !inputs || !baseline ? <Panel className="p-6">{risk.state === 'error' ? <ErrorState error={risk.error} /> : <Loading rows={8} />}</Panel> : (
        <div className="grid gap-5 xl:grid-cols-12">
          <Panel className="space-y-6 p-5 sm:p-6 xl:col-span-5" aria-label="Scenario inputs">
            <PanelHead title="Inputs" description="Drag a slider or type a value. The tick under each slider marks the station's current value." />
            <NumberSlider label="Rainfall, last 24 h" unit="mm" min={0} max={300} step={0.5} value={inputs.rainfall_24h_mm} baseline={baseline.rainfall_24h_mm} onChange={v => change({ rainfall_24h_mm: v })} />
            <NumberSlider label="Rainfall 24–72 h ago" unit="mm" min={0} max={300} step={0.5} value={inputs.antecedent_mm} baseline={baseline.antecedent_mm} onChange={v => change({ antecedent_mm: v })}
              note={`72-hour total sent to the model: ${(inputs.rainfall_24h_mm + inputs.antecedent_mm).toFixed(1)} mm`} />
            <NumberSlider label="River stage" unit="m" min={0.5} max={10} step={0.05} value={inputs.river_gauge_m} baseline={baseline.river_gauge_m} onChange={v => change({ river_gauge_m: v })} />
            <NumberSlider label="Soil saturation" unit="%" min={0} max={100} step={1} value={inputs.soil_saturation_pct} baseline={baseline.soil_saturation_pct} onChange={v => change({ soil_saturation_pct: v })} />
            <div className="rounded-xl border border-dashed border-line-strong p-3 text-[13px] text-ink-2">
              <p className="flex items-center gap-2 font-semibold text-ink"><CloudOff size={15} aria-hidden />Forecast rainfall</p>
              <p className="mt-0.5">Not available: no rainfall forecast source is connected, and the model takes no forecast input.</p>
            </div>
          </Panel>

          <div className="space-y-5 xl:col-span-7" aria-busy={busy} aria-live="polite">
            {error ? <ErrorState error={error} onRetry={() => stationId && run(inputs, stationId)} /> : !result ? <Panel className="p-6"><Loading rows={6} /></Panel> : (() => {
              const b = result.baseline, s = result.scenario, dl = result.deltas
              const statusChange = STATUS_RANK[s.gauge.status] - STATUS_RANK[b.gauge.status]
              const newAlerts = s.alerts.filter(a => !b.alerts.some(x => x.rule_id === a.rule_id))
              const cleared = b.alerts.filter(a => !s.alerts.some(x => x.rule_id === a.rule_id))
              return (
                <>
                  <Panel tone="scenario" className="p-5 sm:p-6" data-testid="scenario-result">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <h2 className="font-display text-[19px] font-semibold text-ink">Simulated scenario result</h2>
                      <Prov kind="scenario" />
                    </div>
                    <div className="mt-4 grid gap-5 md:grid-cols-[200px_1fr]">
                      <div className="flex justify-center rounded-xl bg-card/80 py-2">
                        <GaugeStaff stage={b.gauge.stage_m} scenarioStage={s.gauge.stage_m} warning={s.gauge.warning_level_m} danger={s.gauge.danger_level_m} title="Baseline and scenario stage" height={260} />
                      </div>
                      <div className="space-y-3">
                        <div className="rounded-xl bg-card/90 p-4">
                          <p className="text-[12.5px] text-ink-3">Gauge status (rule-based)</p>
                          <div className="mt-1.5 flex flex-wrap items-center gap-2">
                            <StatusPill status={b.gauge.status} /><ArrowRight size={15} className="text-ink-3" aria-label="becomes" /><StatusPill status={s.gauge.status} />
                          </div>
                          <p className="mt-1.5 text-[13px] tabular-nums text-ink-2">Stage {s.gauge.stage_m} m against warning {s.gauge.warning_level_m} m ({s.gauge.margin_to_warning_m !== null ? `${signed(s.gauge.margin_to_warning_m)} m` : 'n/a'})</p>
                        </div>
                        <div className="grid grid-cols-2 gap-3">
                          <div className="rounded-xl bg-card/90 p-4">
                            <p className="text-[12.5px] text-ink-3">Model probability</p>
                            {s.flood_ml_probability === null || b.flood_ml_probability === null || dl.delta_probability_pct === null
                              ? <p className="mt-1 text-[13px] font-semibold text-ink" data-testid="legacy-model-quarantined">Not computed: synthetic model quarantined</p>
                              : (<><p className="mt-1 font-display text-[26px] font-semibold tabular-nums text-ink">{(s.flood_ml_probability * 100).toFixed(1)}%</p>
                            <p className="text-[12.5px] tabular-nums text-ink-2">baseline {(b.flood_ml_probability * 100).toFixed(1)}% ({signed(dl.delta_probability_pct, 1)} points)</p></>)}
                            <Prov kind="model-synthetic" wrap className="mt-1.5" />
                          </div>
                          <div className="rounded-xl bg-card/90 p-4">
                            <p className="text-[12.5px] text-ink-3">Rule-based flood index</p>
                            <p className="mt-1 font-display text-[26px] font-semibold tabular-nums text-ink">{s.flood_current_score}<span className="text-[14px] text-ink-3">/100</span></p>
                            <p className="text-[12.5px] tabular-nums text-ink-2">baseline {b.flood_current_score} (uncalibrated)</p>
                          </div>
                        </div>
                      </div>
                    </div>
                  </Panel>

                  <Panel className="p-5" aria-label="What changed">
                    <PanelHead as="h3" title="What changed and how the result responded" />
                    {changes.length === 0 ? <p className="mt-3 text-[13.5px] text-ink-2">No inputs changed: the scenario equals the station&apos;s current values.</p> : (
                      <div className="mt-3 grid gap-4 md:grid-cols-2 text-[13.5px]">
                        <div>
                          <p className="font-semibold text-ink">Inputs</p>
                          <ul className="mt-1 list-disc space-y-1 pl-5 text-ink-2" data-testid="changed-inputs">{changes.map(c => <li key={c} className="tabular-nums">{c}</li>)}</ul>
                          {result.assumptions.map(a => <p key={a} className="mt-2 text-[12.5px] text-ink-3">{a}</p>)}
                        </div>
                        <div>
                          <p className="font-semibold text-ink">Response</p>
                          <ul className="mt-1 list-disc space-y-1 pl-5 text-ink-2">
                            <li>Gauge status {statusChange === 0 ? `unchanged (${s.gauge.status_label.toLowerCase()})` : statusChange > 0 ? `worsens to “${s.gauge.status_label}”` : `improves to “${s.gauge.status_label}”`}.</li>
                            <li className="tabular-nums">{dl.delta_probability_pct === null ? 'Model probability not computed (synthetic model quarantined)' : `Model probability ${signed(dl.delta_probability_pct, 1)} points`}; rule-based index {signed(s.flood_current_score - b.flood_current_score, 0)}.</li>
                            <li>{newAlerts.length ? `New alerts: ${newAlerts.map(a => a.title.toLowerCase()).join('; ')}.` : 'No new alerts.'}{cleared.length ? ` Cleared: ${cleared.map(a => a.title.toLowerCase()).join('; ')}.` : ''}</li>
                          </ul>
                        </div>
                      </div>
                    )}
                  </Panel>

                  <Panel className="p-5" aria-label="Alerts under this scenario">
                    <PanelHead as="h3" title="Alerts under this scenario" aside={<Prov kind="scenario" />} description="The same documented rules, applied to the scenario values." />
                    {s.alerts.length === 0 ? <div className="mt-3"><Empty title="No rule triggered" body="None of the alert rules fire for these scenario values." /></div> : (
                      <ul className="mt-3 space-y-2">
                        {s.alerts.map(a => (
                          <li key={a.id} className={cx('rounded-xl bg-card-2 p-3', newAlerts.includes(a) && 'ring-1 ring-line-strong')}>
                            <div className="flex flex-wrap items-center gap-2"><SeverityPill severity={a.severity} /><span className="text-[13.5px] font-semibold text-ink">{a.title}</span>{newAlerts.includes(a) && <span className="text-[12px] font-semibold text-ink-2">new in scenario</span>}</div>
                            <p className="mt-1 text-[13px] text-ink-2"><MeasureLine alert={a} /></p>
                            <p className="mt-0.5 text-[13px] text-ink"><span className="text-ink-3">Recommended action:</span> {a.recommended_action}</p>
                          </li>
                        ))}
                      </ul>
                    )}
                  </Panel>
                </>
              )
            })()}
          </div>
        </div>
      )}
    </div>
  )
}
