'use client'

import { ChevronDown } from 'lucide-react'
import { useData } from '../data'
import { cx, timeLabel } from '../ui'
import type { Alert } from '@/lib/api'

/** Station selector bound to the shared selection. */
export function StationPicker({ className }: { className?: string }) {
  const { stations, selectedId, selectStation, mode } = useData()
  if (stations.state !== 'ok') return null
  return (
    <label className={cx('relative inline-flex items-center', className)}>
      <span className="sr-only">Station</span>
      <select
        value={selectedId ?? ''}
        onChange={e => selectStation(e.target.value)}
        data-testid="station-picker"
        className="h-9 appearance-none rounded-xl border border-line-strong bg-card pl-3 pr-8 text-[13px] font-semibold text-ink outline-none focus:border-forest"
      >
        {stations.data.items.map(s => (
          <option key={s.id} value={s.id}>{s.name}{mode === 'demo' ? ' (fictional)' : ''}</option>
        ))}
      </select>
      <ChevronDown size={14} className="pointer-events-none absolute right-2.5 text-ink-3" aria-hidden />
    </label>
  )
}

/** Observation time, or an explicit statement that there is none. */
export function ObservationTime({ iso, sourceType }: { iso: string | null; sourceType: string }) {
  if (iso) return <span className="tabular-nums">{timeLabel(iso)}</span>
  return <span className="text-ink-2">{sourceType === 'demo' ? 'None (demo value)' : 'Not recorded'}</span>
}

/** IMD category for 24-hour rainfall. Only the categories cited by the alert rules are named. */
export function RainCategory({ mm }: { mm: number | null }) {
  if (mm === null) return null
  const label = mm >= 204.5 ? 'IMD: extremely heavy' : mm >= 115.6 ? 'IMD: very heavy' : mm >= 64.5 ? 'IMD: heavy' : 'Below IMD heavy-rain threshold (64.5 mm)'
  return <span className="text-[12px] text-ink-3" title="IMD rainfall intensity categories for 24-hour rainfall">{label} <span className="sr-only">(derived)</span></span>
}

/** "River stage: 4.15 m | Warning level: 4.5 m" */
export function MeasureLine({ alert }: { alert: Alert }) {
  const u = (x: string) => (x ? ` ${x}` : '')
  return (
    <span className="tabular-nums">
      {alert.measurement.name}: {alert.measurement.value}{u(alert.measurement.unit)}
      <span className="mx-1.5 text-ink-3" aria-hidden>|</span>
      {alert.threshold.name}: {alert.threshold.value}{u(alert.threshold.unit)}
    </span>
  )
}
