'use client'

import { useMemo, useState } from 'react'
import { Search, MapPin, ArrowRight } from 'lucide-react'
import { useData } from '../data'
import { GaugeStaff } from '../gauge-staff'
import { Panel, PanelHead, Prov, StatusPill, Loading, ErrorState, Empty, Val, cx, signed, inputCls, provFromSourceType, Button } from '../ui'
import { PageHeader, ViewKey } from '../shell'
import { ObservationTime } from './shared'
import type { StationStatus } from '@/lib/api'

const STATUS_FILTERS: Array<{ value: 'all' | StationStatus; label: string }> = [
  { value: 'all', label: 'All statuses' },
  { value: 'normal', label: 'Normal' },
  { value: 'approaching', label: 'Approaching warning' },
  { value: 'warning', label: 'Warning level crossed' },
  { value: 'danger', label: 'Danger level crossed' },
]

export function StationsPage({ go }: { go: (v: ViewKey) => void }) {
  const { stations, selectedId, selectStation, refresh, mode } = useData()
  const [query, setQuery] = useState('')
  const [region, setRegion] = useState('all')
  const [status, setStatus] = useState<'all' | StationStatus>('all')

  const items = stations.state === 'ok' ? stations.data.items : []
  const regions = useMemo(() => Array.from(new Set(items.map(i => i.region))).sort(), [items])
  const filtered = items.filter(i =>
    (region === 'all' || i.region === region) &&
    (status === 'all' || i.gauge.status === status) &&
    (query.trim() === '' || `${i.name} ${i.region} ${i.id}`.toLowerCase().includes(query.trim().toLowerCase())),
  )
  const detail = items.find(i => i.id === selectedId) ?? null

  return (
    <div>
      <PageHeader title="Monitoring stations" description="Registered river gauges, their current stage and thresholds. Select a station to see it in detail." />
      {stations.state === 'loading' && <Panel className="p-6"><Loading rows={6} /></Panel>}
      {stations.state === 'error' && <ErrorState error={stations.error} onRetry={refresh} demoHref={mode === 'operational' ? '/legacy/demo' : undefined} />}
      {stations.state === 'ok' && (
        <div className="space-y-5">
          <div className="flex flex-wrap items-center gap-2" role="search">
            <label className="relative min-w-[220px] flex-1 sm:max-w-sm">
              <span className="sr-only">Search stations</span>
              <Search size={15} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-ink-3" aria-hidden />
              <input value={query} onChange={e => setQuery(e.target.value)} placeholder="Search by name or region" className={cx(inputCls, 'pl-9')} data-testid="station-search" />
            </label>
            <label><span className="sr-only">Region</span>
              <select value={region} onChange={e => setRegion(e.target.value)} className={cx(inputCls, 'w-auto pr-8')} data-testid="region-filter">
                <option value="all">All regions</option>
                {regions.map(r => <option key={r} value={r}>{r}</option>)}
              </select>
            </label>
            <label><span className="sr-only">Status</span>
              <select value={status} onChange={e => setStatus(e.target.value as 'all' | StationStatus)} className={cx(inputCls, 'w-auto pr-8')} data-testid="status-filter">
                {STATUS_FILTERS.map(s => <option key={s.value} value={s.value}>{s.label}</option>)}
              </select>
            </label>
            <p className="text-[12.5px] text-ink-3" aria-live="polite">{filtered.length} of {items.length} stations</p>
          </div>

          <div className="grid gap-5 xl:grid-cols-12">
            <Panel className="overflow-hidden xl:col-span-8">
              {filtered.length === 0 ? (
                <div className="p-5"><Empty title="No stations match" body="Change the search text or filters." action={<Button size="sm" onClick={() => { setQuery(''); setRegion('all'); setStatus('all') }}>Clear filters</Button>} /></div>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[660px] text-[13.5px]" data-testid="stations-table">
                    <thead>
                      <tr className="border-b border-line bg-card-2/60 text-left text-[12.5px] text-ink-3">
                        <th className="px-4 py-2.5 font-semibold">Station</th>
                        <th className="px-3 py-2.5 font-semibold">Status</th>
                        <th className="px-3 py-2.5 text-right font-semibold">Stage</th>
                        <th className="px-3 py-2.5 text-right font-semibold">Warning</th>
                        <th className="px-3 py-2.5 text-right font-semibold">Danger</th>
                        <th className="px-3 py-2.5 text-right font-semibold">To warning</th>
                        <th className="px-4 py-2.5 font-semibold">Last observation</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-line">
                      {filtered.map(s => {
                        const g = s.gauge
                        const active = s.id === selectedId
                        return (
                          <tr key={s.id} onClick={() => selectStation(s.id)} aria-selected={active} data-station={s.id}
                            className={cx('cursor-pointer transition-colors', active ? 'bg-sage/25' : 'hover:bg-card-2')}>
                            <td className="px-4 py-3">
                              <button className="text-left font-semibold text-ink hover:underline" onClick={e => { e.stopPropagation(); selectStation(s.id) }}>{s.name}</button>
                              <span className="mt-0.5 flex flex-wrap items-center gap-1.5 text-[12px] text-ink-3">{s.region}<Prov kind={provFromSourceType(g.source_type)} /></span>
                            </td>
                            <td className="px-3 py-3"><StatusPill status={g.status} /></td>
                            <td className="px-3 py-3 text-right font-semibold"><Val v={g.stage_m} unit="m" digits={2} /></td>
                            <td className="px-3 py-3 text-right"><Val v={g.warning_level_m} unit="m" digits={2} /></td>
                            <td className="px-3 py-3 text-right"><Val v={g.danger_level_m} unit="m" digits={2} /></td>
                            <td className="px-3 py-3 text-right tabular-nums">{g.margin_to_warning_m === null ? '—' : `${signed(g.margin_to_warning_m)} m`}</td>
                            <td className="px-4 py-3 text-[12.5px]"><ObservationTime iso={g.observed_at} sourceType={g.source_type} /></td>
                          </tr>
                        )
                      })}
                    </tbody>
                  </table>
                </div>
              )}
            </Panel>

            <Panel tone="hero" className="p-5 xl:col-span-4" aria-label="Station detail" data-testid="station-detail">
              {detail ? (
                <>
                  <PanelHead title={detail.name} description={`${detail.region}. ${detail.description ?? ''}`} />
                  <div className="mt-3 flex flex-wrap gap-2"><StatusPill status={detail.gauge.status} /><Prov kind={provFromSourceType(detail.gauge.source_type)} /></div>
                  <div className="mt-3 flex justify-center">
                    <GaugeStaff stage={detail.gauge.stage_m} warning={detail.gauge.warning_level_m} danger={detail.gauge.danger_level_m} title={`${detail.name} gauge`} height={240} />
                  </div>
                  <dl className="mt-3 grid grid-cols-2 gap-2 text-[13px]">
                    <div><dt className="text-ink-3">Elevation</dt><dd className="font-semibold"><Val v={detail.elevation_m} unit="m" /></dd></div>
                    <div><dt className="text-ink-3">Drainage capacity</dt><dd className="font-semibold"><Val v={detail.drainage_capacity_m3s} unit="m³/s" digits={0} /></dd></div>
                    <div className="col-span-2"><dt className="text-ink-3">Threshold source</dt><dd className="text-ink-2">{detail.thresholds.source}</dd></div>
                  </dl>
                  <div className="mt-4 flex flex-wrap gap-2">
                    <Button size="sm" variant="primary" onClick={() => go('monitoring')}>Open situation monitoring <ArrowRight size={14} aria-hidden /></Button>
                    <Button size="sm" onClick={() => go('scenario')}>Run a scenario</Button>
                  </div>
                </>
              ) : <Empty title="No station selected" body="Select a station in the table." />}
            </Panel>
          </div>

          <Panel className="p-5" aria-label="Station map">
            <PanelHead as="h3" title="Map" />
            <div className="mt-3"><Empty icon={MapPin} title="No map yet"
              body={mode === 'demo'
                ? 'The demo stations are fictional and have no real location, so they are not plotted. The map appears when registered gauges with surveyed coordinates are added.'
                : 'No registered gauges with surveyed coordinates are connected yet.'} /></div>
          </Panel>
        </div>
      )}
    </div>
  )
}
