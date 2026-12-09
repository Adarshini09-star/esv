'use client'

/**
 * Station weather (Open-Meteo), shown beside the historical records and the V2 estimator but separate from both.
 * Every value carries its kind: current conditions (weather-model data), recent weather (past model data),
 * today (part past, part forecast) or forecast. Two times are shown: when the weather values apply, and when
 * TerraSense retrieved them. Nothing here is passed to any model, and none of it is a river level.
 */
import { useCallback, useEffect, useState } from 'react'
import { CloudRain, RefreshCw } from 'lucide-react'
import { stationWeather, StationWeather, StationWeatherUnavailable, WeatherDay, WeatherHour } from '@/lib/weather-api'
import { focusRing } from './shell'
import { DataTable, NA, Section, TableDisclosure } from './ui'

const IST = 'Asia/Kolkata'
const when = (iso: string, withSeconds = false) =>
  `${new Intl.DateTimeFormat('en-IN', { timeZone: IST, day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit', ...(withSeconds ? { second: '2-digit' } : {}), hour12: false }).format(new Date(iso))} IST`
const hourLabel = (iso: string) => new Intl.DateTimeFormat('en-IN', { timeZone: IST, weekday: 'short', hour: '2-digit', minute: '2-digit', hour12: false }).format(new Date(iso))
const dayLabel = (d: string) => new Intl.DateTimeFormat('en-IN', { timeZone: 'UTC', weekday: 'short', day: 'numeric', month: 'short' }).format(new Date(`${d}T00:00:00Z`))
const mm = (v: number | null | undefined) => (v === null || v === undefined ? null : `${v.toFixed(1)} mm`)
const deg = (v: number | null, ns: [string, string]) => (v === null ? null : `${Math.abs(v).toFixed(4)}° ${v >= 0 ? ns[0] : ns[1]}`)

type Kind = 'current' | 'recent' | 'today' | 'forecast'
const KIND: Record<Kind, string> = {
  current: 'Current weather (model-based)', recent: 'Recent weather (past, model data)', today: 'Today: past hours and forecast hours', forecast: 'Weather forecast',
}
function KindTag({ k }: { k: Kind }) {
  return <span className={`rounded-md border px-1.5 py-0.5 text-[11.5px] text-ink-2 ${k === 'forecast' ? 'border-dashed border-ink-2' : 'border-line'}`} data-kind={k}>{KIND[k]}</span>
}

function Tile({ label, value, sub, testid }: { label: string; value: React.ReactNode; sub?: string; testid: string }) {
  return (
    <div className="rounded-xl border border-line bg-card p-3" data-testid={testid}>
      <p className="text-[12px] font-semibold text-ink-2">{label}</p>
      <p className="mt-0.5 font-display text-[22px] font-semibold leading-tight text-ink tabular-nums">{value ?? <NA />}</p>
      {sub && <p className="mt-0.5 text-[11.5px] leading-4 text-ink-2">{sub}</p>}
    </div>
  )
}

/** Daily rainfall as labelled horizontal bars. Forecast days are hatched and tagged, so the distinction never relies on colour. */
function DayBars({ rows, max, testid }: { rows: Array<WeatherDay & { kind: Kind }>; max: number; testid: string }) {
  return (
    <ul className="space-y-1.5" data-testid={testid}>
      {rows.map(d => {
        const v = d.precipitation_mm
        const w = v === null || max <= 0 ? 0 : Math.max(v > 0 ? 2 : 0, (v / max) * 100)
        const hatched = d.kind !== 'recent'
        return (
          <li key={d.date} className="grid grid-cols-[6.5rem_1fr_4.5rem] items-center gap-2 text-[12.5px]" data-kind={d.kind}>
            <span className="text-ink-2">{dayLabel(d.date)}{d.kind === 'today' ? ' (today)' : ''}</span>
            <span className="relative h-3 rounded-sm bg-card-2" aria-hidden>
              {w > 0 && <span className={`absolute inset-y-0 left-0 rounded-sm ${hatched ? 'border border-dashed border-ink text-ink-2' : 'bg-ink/75'}`}
                style={{ width: `${w}%`, ...(hatched ? { backgroundImage: 'repeating-linear-gradient(45deg, currentColor 0 1.5px, transparent 1.5px 5px)' } : {}) }} />}
            </span>
            <span className="text-right tabular-nums text-ink">{v === null ? <NA text="n/a" /> : `${v.toFixed(1)} mm`}</span>
          </li>
        )
      })}
    </ul>
  )
}

function Loaded({ w, onRefresh, busy }: { w: StationWeather; onRefresh: () => void; busy: boolean }) {
  const c = w.current
  const past: Array<WeatherDay & { kind: Kind }> = [...w.recent.daily.map(d => ({ ...d, kind: 'recent' as Kind })),
    ...(w.today ? [{ date: w.today.date, precipitation_mm: w.today.precipitation_mm, rain_mm: w.today.rain_mm, kind: 'today' as Kind }] : [])]
  const fut: Array<WeatherDay & { kind: Kind }> = w.forecast.daily.map(d => ({ ...d, kind: 'forecast' as Kind }))
  const max = Math.max(1, ...[...past, ...fut].map(d => d.precipitation_mm ?? 0))     // shared scale for both lists
  const hours = (rows: WeatherHour[], forecast: boolean) => rows.map(h => ({ t: hourLabel(h.time), p: mm(h.precipitation_mm), r: mm(h.rain_mm), pr: forecast ? (h.probability_pct ?? null) : undefined }))
  return (
    <>
      <dl className="grid gap-x-6 gap-y-1 text-[12.5px] sm:grid-cols-2">
        <div><dt className="inline text-ink-2">Weather valid at: </dt><dd className="inline text-ink" data-testid="weather-valid-at">{when(c.valid_at)}</dd></div>
        <div><dt className="inline text-ink-2">Retrieved from Open-Meteo: </dt><dd className="inline text-ink" data-testid="weather-retrieved-at">{when(w.retrieved_at, true)}{w.cache.served_from_cache ? ` (reused for ${Math.round(w.cache.age_seconds / 60)} min)` : ''}</dd></div>
      </dl>

      <div className="mt-4">
        <div className="mb-2 flex flex-wrap items-center gap-2"><h3 className="text-[14px] font-semibold text-ink">Current conditions</h3><KindTag k="current" /></div>
        <div className="grid grid-cols-2 gap-2 md:grid-cols-4" data-testid="weather-current">
          <Tile label="Temperature" value={c.temperature_c === null ? null : `${c.temperature_c.toFixed(1)} °C`} testid="weather-temperature" />
          <Tile label="Relative humidity" value={c.relative_humidity_pct === null ? null : `${Math.round(c.relative_humidity_pct)}%`} testid="weather-humidity" />
          <Tile label="Precipitation" value={mm(c.precipitation_mm)} sub={`In the ${c.interval_minutes} min to the valid time`} testid="weather-precipitation" />
          <Tile label="Rain" value={mm(c.rain_mm)} sub={`In the ${c.interval_minutes} min to the valid time`} testid="weather-rain" />
        </div>
        <p className="mt-1.5 text-[12px] text-ink-2">{c.note}</p>
      </div>

      <div className="mt-5 grid gap-5 lg:grid-cols-2">
        <div data-testid="weather-recent">
          <div className="mb-2 flex flex-wrap items-center gap-2"><h3 className="text-[14px] font-semibold text-ink">Recent rainfall</h3><KindTag k="recent" /></div>
          <p className="mb-2 text-[12.5px] text-ink">Last 24 hours: <strong className="tabular-nums" data-testid="weather-total-24h">{mm(w.recent.total_last_24h_mm) ?? 'not available'}</strong>.
            {' '}Last 7 full days: <strong className="tabular-nums" data-testid="weather-total-7d">{mm(w.recent.total_last_7d_mm) ?? 'not available'}</strong>.</p>
          <DayBars rows={past} max={max} testid="weather-recent-days" />
          <p className="mt-1.5 text-[12px] text-ink-2">{w.recent.note} {w.today?.note}</p>
        </div>
        <div data-testid="weather-forecast">
          <div className="mb-2 flex flex-wrap items-center gap-2"><h3 className="text-[14px] font-semibold text-ink">Forecast rainfall</h3><KindTag k="forecast" /></div>
          <p className="mb-2 text-[12.5px] text-ink">Next 24 hours: <strong className="tabular-nums" data-testid="weather-next-24h">{mm(w.forecast.total_next_24h_mm) ?? 'not available'}</strong>.
            {' '}Next 48 hours: <strong className="tabular-nums" data-testid="weather-next-48h">{mm(w.forecast.total_next_48h_mm) ?? 'not available'}</strong>.</p>
          <DayBars rows={fut} max={max} testid="weather-forecast-days" />
          <p className="mt-1.5 text-[12px] text-ink-2">{w.forecast.note}</p>
        </div>
      </div>

      <TableDisclosure label="Show hourly rainfall as a table">
        <div className="grid gap-3 lg:grid-cols-2">
          <DataTable caption="Hourly rainfall, last 24 hours (past, model data)" testid="weather-hourly-past" maxH="max-h-64"
            cols={[{ key: 't', label: 'Hour ending (IST), past' }, { key: 'p', label: 'Precipitation', num: true }, { key: 'r', label: 'Rain', num: true }]}
            rows={hours(w.recent.hourly_last_24h, false)} />
          <DataTable caption="Hourly rainfall, next 48 hours (forecast)" testid="weather-hourly-forecast" maxH="max-h-64"
            cols={[{ key: 't', label: 'Hour ending (IST), forecast' }, { key: 'p', label: 'Precipitation', num: true }, { key: 'r', label: 'Rain', num: true },
              { key: 'pr', label: 'Chance', num: true, render: (r: any) => (r.pr === null ? null : `${r.pr}%`) }]}
            rows={hours(w.forecast.hourly_next_48h, true)} />
        </div>
      </TableDisclosure>

      <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
        <p className="text-[12px] text-ink-2" data-testid="weather-grid">
          Open-Meteo grid cell used: {deg(w.grid_cell.latitude, ['N', 'S']) ?? 'n/a'}, {deg(w.grid_cell.longitude, ['E', 'W']) ?? 'n/a'}
          {w.grid_cell.elevation_m === null ? '' : `, elevation ${Math.round(w.grid_cell.elevation_m)} m`}. {w.grid_cell.note}
        </p>
        <button type="button" onClick={onRefresh} disabled={busy} data-testid="weather-refresh"
          className={`inline-flex h-8 items-center gap-1.5 rounded-lg border border-line-strong px-2.5 text-[12.5px] font-semibold text-ink hover:bg-card-2 disabled:opacity-60 ${focusRing}`}>
          <RefreshCw size={13} aria-hidden />{busy ? 'Checking…' : 'Check again'}
        </button>
      </div>
    </>
  )
}

export function WeatherPanel({ gaugeId, context }: { gaugeId: string; context: 'station' | 'estimator' }) {
  const [state, setState] = useState<{ id: string; r: Awaited<ReturnType<typeof stationWeather>> } | null>(null)
  const [busy, setBusy] = useState(false)
  const load = useCallback(async (id: string) => {
    setBusy(true)
    const r = await stationWeather(id)
    setBusy(false)
    setState({ id, r })
  }, [])
  useEffect(() => { setState(null); load(gaugeId) }, [gaugeId, load])

  const cur = state?.id === gaugeId ? state.r : null
  const data = cur?.ok ? cur.data : null
  const st = data?.station
  return (
    <Section title="Weather at this gauge" testid="weather-panel" id={`weather-${context}`}
      aside={<span className="inline-flex items-center gap-1.5 text-[12.5px] text-ink-2"><CloudRain size={14} aria-hidden />Source: Open-Meteo</span>}
      sub={st ? (
        <span data-testid="weather-station">
          {st.station_name ?? `Gauge ${st.gauge_id}`} (gauge {st.gauge_id}
          {st.latitude !== null && st.longitude !== null ? `, ${deg(st.latitude, ['N', 'S'])}, ${deg(st.longitude, ['E', 'W'])} from the station metadata` : ''}).
        </span>
      ) : undefined}>
      <div className="mb-3 rounded-xl border border-line-strong bg-card-2 px-3 py-2 text-[12.5px] leading-5 text-ink" data-testid="weather-separation">
        {context === 'estimator'
          ? 'Separate from the estimate above: this weather is not passed to the V2 model, and it is not equivalent to the EM-Earth rainfall the model was trained on. It is not a river-level reading, and TerraSense does not forecast floods.'
          : 'Weather near the gauge, separate from the historical flood records on this page. It is not a river-level reading, it is not used by any TerraSense model, and TerraSense does not forecast floods.'}
      </div>

      {!cur && <p className="text-[13px] text-ink-2" role="status" data-testid="weather-loading">Retrieving weather from Open-Meteo…</p>}
      {cur && !cur.ok && (
        <div role="alert" className="rounded-xl border border-ink/60 bg-card px-4 py-3 text-[13.5px] text-ink" data-testid="weather-error">
          <p><strong>Weather data unavailable.</strong> {cur.message}</p>
          <p className="mt-1 text-[12.5px] text-ink-2">{context === 'estimator' ? 'The exceedance estimator is not affected.' : 'The historical records on this page are not affected.'}</p>
          <button type="button" onClick={() => load(gaugeId)} disabled={busy} data-testid="weather-retry"
            className={`mt-2 inline-flex h-8 items-center gap-1.5 rounded-lg border border-line-strong px-2.5 text-[12.5px] font-semibold text-ink hover:bg-card-2 disabled:opacity-60 ${focusRing}`}>
            <RefreshCw size={13} aria-hidden />{busy ? 'Trying…' : 'Try again'}
          </button>
        </div>
      )}
      {data && !data.available && (
        <p className="rounded-xl border border-line-strong bg-card px-4 py-3 text-[13.5px] text-ink" data-testid="weather-unavailable">
          <strong>Weather not available for this station.</strong> {(data as StationWeatherUnavailable).reason}
        </p>
      )}
      {data && data.available && <Loaded w={data as StationWeather} onRefresh={() => load(gaugeId)} busy={busy} />}

      <p className="mt-3 border-t border-line pt-2 text-[12px] text-ink-2" data-testid="weather-attribution">
        <a href="https://open-meteo.com/" target="_blank" rel="noopener noreferrer" className={`underline underline-offset-2 hover:text-ink ${focusRing}`}>Weather data by Open-Meteo.com</a>
        {', licensed under '}
        <a href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noopener noreferrer" className={`underline underline-offset-2 hover:text-ink ${focusRing}`}>CC BY 4.0</a>.
        {' '}Totals and the split into past and forecast hours are calculated by TerraSense from Open-Meteo&apos;s hourly and daily values.
      </p>
    </Section>
  )
}
