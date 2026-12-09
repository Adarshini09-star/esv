'use client'

import { useData, HistoryRange } from '../data'
import { GaugeStaff } from '../gauge-staff'
import { StageChart, RainChart, SoilChart } from '../charts'
import { Panel, PanelHead, Prov, StatusPill, Segmented, Loading, ErrorState, Val, signed, provFromSourceType } from '../ui'
import { PageHeader } from '../shell'
import { StationPicker, ObservationTime } from './shared'
import type { SensorReadings } from '@/lib/api'

const READING_ROWS: Array<{ key: keyof SensorReadings; label: string; group: string; digits?: number }> = [
  { key: 'river_gauge_m', label: 'River stage', group: 'Hydrology', digits: 2 },
  { key: 'rainfall_24h_mm', label: 'Rainfall, last 24 h', group: 'Hydrology' },
  { key: 'rainfall_72h_mm', label: 'Rainfall, last 72 h', group: 'Hydrology' },
  { key: 'soil_saturation_pct', label: 'Soil saturation', group: 'Hydrology', digits: 0 },
  { key: 'temperature_c', label: 'Air temperature', group: 'Weather' },
  { key: 'humidity_pct', label: 'Relative humidity', group: 'Weather', digits: 0 },
  { key: 'pm25', label: 'PM2.5', group: 'Air' },
  { key: 'pm10', label: 'PM10', group: 'Air' },
  { key: 'elevation_m', label: 'Elevation', group: 'Site', digits: 1 },
  { key: 'impervious_surface_pct', label: 'Impervious surface', group: 'Site', digits: 0 },
  { key: 'drainage_capacity_m3s', label: 'Drainage capacity', group: 'Site', digits: 0 },
]

export function MonitoringPage() {
  const { risk, history, historyRange, setHistoryRange, refresh, stations, mode } = useData()

  return (
    <div>
      <PageHeader
        title="Situation monitoring"
        description="One station in detail: stage against its thresholds, recent rainfall and ground conditions, and every reading with its source."
        aside={<StationPicker />}
      />
      {stations.state === 'error' ? <ErrorState error={stations.error} onRetry={refresh} demoHref={mode === 'operational' ? '/legacy/demo' : undefined} />
        : risk.state === 'loading' ? <Panel className="p-6"><Loading rows={8} /></Panel>
        : risk.state === 'error' ? <ErrorState error={risk.error} onRetry={refresh} />
        : (() => {
          const d = risk.data
          const g = d.gauge
          return (
            <div className="space-y-5">
              <Panel tone="hero" className="grid gap-6 p-5 sm:p-6 lg:grid-cols-[240px_1fr]">
                <div className="flex flex-col items-center">
                  <GaugeStaff stage={g.stage_m} warning={g.warning_level_m} danger={g.danger_level_m} title={`${d.location.name} gauge`} height={360} />
                </div>
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <h2 className="font-display text-[22px] font-semibold text-ink">{d.location.name}</h2>
                    <StatusPill status={g.status} />
                    <Prov kind={provFromSourceType(g.source_type)} />
                  </div>
                  <p className="mt-1 text-[13px] text-ink-2">{d.location.region}. {d.location.description}</p>
                  <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
                    {[
                      ['Stage', <Val key="s" v={g.stage_m} unit="m" digits={2} />],
                      ['To warning level', g.margin_to_warning_m === null ? 'Not available' : `${signed(g.margin_to_warning_m)} m`],
                      ['To danger level', g.margin_to_danger_m === null ? 'Not available' : `${signed(g.margin_to_danger_m)} m`],
                      ['Last observation', <ObservationTime key="t" iso={g.observed_at} sourceType={g.source_type} />],
                    ].map(([k, v]) => (
                      <div key={String(k)} className="rounded-xl bg-card-2 p-3">
                        <p className="text-[12px] text-ink-3">{k}</p>
                        <p className="mt-0.5 text-[16px] font-semibold tabular-nums text-ink">{v}</p>
                      </div>
                    ))}
                  </div>
                  <div className="mt-5 flex flex-wrap items-center justify-between gap-2">
                    <p className="flex items-center gap-2 text-[14px] font-semibold text-ink">River stage <Prov kind="synthetic" /></p>
                    <Segmented<HistoryRange> label="History range" value={historyRange} onChange={setHistoryRange}
                      options={[{ value: '24 hours', label: '24 h' }, { value: '7 days', label: '7 days' }, { value: '30 days', label: '30 days' }]} />
                  </div>
                  {history.state === 'ok' ? <StageChart points={history.data.points} warning={g.warning_level_m} danger={g.danger_level_m} height={250} />
                    : history.state === 'error' ? <ErrorState compact error={history.error} /> : <Loading rows={5} />}
                  <p className="text-[12px] text-ink-3">Thresholds: {g.threshold_source}. Status rule: approaching within {g.approach_margin_m} m below the warning level.</p>
                </div>
              </Panel>

              <div className="grid gap-5 lg:grid-cols-2">
                <Panel className="p-5">
                  <PanelHead as="h3" title="Rainfall" aside={<Prov kind="synthetic" />} description={`Rainfall per interval, ${historyRange}.`} />
                  <div className="mt-3">{history.state === 'ok' ? <RainChart points={history.data.points} /> : history.state === 'error' ? <ErrorState compact error={history.error} /> : <Loading />}</div>
                </Panel>
                <Panel className="p-5">
                  <PanelHead as="h3" title="Soil saturation" aside={<Prov kind="synthetic" />} description={`Share of soil pore space filled with water, ${historyRange}.`} />
                  <div className="mt-3">{history.state === 'ok' ? <SoilChart points={history.data.points} /> : history.state === 'error' ? <ErrorState compact error={history.error} /> : <Loading />}</div>
                </Panel>
              </div>

              <Panel className="p-5">
                <PanelHead as="h3" title="Readings" description="Every value used by the alert rules and the model, with its source and status." />
                <div className="mt-3 overflow-x-auto">
                  <table className="w-full min-w-[640px] text-[13.5px]" data-testid="readings-table">
                    <thead>
                      <tr className="border-b border-line text-left text-[12.5px] text-ink-3">
                        <th className="py-2 pr-3 font-semibold">Measurement</th>
                        <th className="py-2 pr-3 text-right font-semibold">Value</th>
                        <th className="py-2 pr-3 font-semibold">Unit</th>
                        <th className="py-2 pr-3 font-semibold">Source</th>
                        <th className="py-2 pr-3 font-semibold">Observed</th>
                        <th className="py-2 font-semibold">Status</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-line">
                      {READING_ROWS.map(row => {
                        const r = d.readings[row.key]
                        return (
                          <tr key={row.key}>
                            <td className="py-2.5 pr-3 text-ink">{row.label}<span className="block text-[11.5px] text-ink-3">{row.group}</span></td>
                            <td className="py-2.5 pr-3 text-right font-semibold"><Val v={r.value} digits={row.digits ?? 1} /></td>
                            <td className="py-2.5 pr-3 text-ink-2">{r.unit}</td>
                            <td className="py-2.5 pr-3 text-[12.5px] text-ink-2">{r.source}</td>
                            <td className="py-2.5 pr-3 text-[12.5px]"><ObservationTime iso={r.observed_at} sourceType={r.source_type} /></td>
                            <td className="py-2.5"><Prov kind={provFromSourceType(r.source_type)} /></td>
                          </tr>
                        )
                      })}
                      <tr>
                        <td className="py-2.5 pr-3 text-ink">River discharge<span className="block text-[11.5px] text-ink-3">Hydrology</span></td>
                        <td className="py-2.5 pr-3 text-right text-ink-3">Not available</td>
                        <td className="py-2.5 pr-3 text-ink-2">m³/s</td>
                        <td className="py-2.5 pr-3 text-[12.5px] text-ink-2">No discharge source connected</td>
                        <td className="py-2.5 pr-3 text-[12.5px] text-ink-2">—</td>
                        <td className="py-2.5"><Prov kind="unavailable" /></td>
                      </tr>
                    </tbody>
                  </table>
                </div>
              </Panel>
            </div>
          )
        })()}
    </div>
  )
}
