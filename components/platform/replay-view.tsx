'use client'

/**
 * Historical flood event replay (/replay). One recorded event, reading by reading. A single playback position (`i`, an
 * index into `frames`) drives the river illustration, both charts' cursor, the day strip, the slider and the table.
 * Frames are the recorded readings plus one empty frame for each day without any reading, so gaps are part of the replay.
 */
import { useCallback, useEffect, useMemo, useState } from 'react'
import { Pause, Play, RotateCcw, SkipBack, SkipForward } from 'lucide-react'
import { replayApi, ReplayEvent, ReplayEventItem, ReplayStation } from '@/lib/replay-api'
import { Cursor, LevelChart, LevelPoint, RainChart, timeText } from './replay-charts'
import { RiverScene } from './river-scene'
import { PlatformShell, focusRing } from './shell'
import { DataTable, LoadState, NA, Section } from './ui'

type Frame = { t: number; time: string | null; day: string; level: number | null; quality: string }
const ms = (iso: string) => new Date(iso).getTime()
const HOUR = 3_600_000
const DAY = 24 * HOUR
const IST = { timeZone: 'Asia/Kolkata' } as const
const dayText = (d: string) => new Date(`${d}T00:00:00+05:30`).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric', ...IST })
const frameText = (f: Frame) => (f.time ? timeText(f.t) : `${dayText(f.day)}, no readings`)
const metres = (v: number | null | undefined) => (v === null || v === undefined ? <NA /> : `${v.toFixed(2)} m`)
const SPEEDS = [1, 2, 5, 10]
const field = `mt-1 h-10 w-full rounded-lg border border-line-strong bg-card px-3 text-[14px] text-ink ${focusRing}`
const btn = `inline-flex h-10 items-center gap-1.5 rounded-lg border border-line-strong bg-card px-3 text-[13.5px] font-semibold text-ink hover:bg-card-2 disabled:opacity-40 ${focusRing}`

function buildFrames(e: ReplayEvent): Frame[] {
  if (!e.readings.length) return []
  const f: Frame[] = e.readings.map(r => ({ t: ms(r.time), time: r.time, day: r.time.slice(0, 10), level: r.level_m, quality: r.level_m === null ? 'missing' : r.quality }))
  const have = new Set(f.map(x => x.day))
  for (const d of e.quality.days_without_readings) if (!have.has(d)) f.push({ t: ms(`${d}T12:00:00+05:30`), time: null, day: d, level: null, quality: 'missing' })
  return f.sort((a, b) => a.t - b.t)
}

function status(f: Frame, warning: number | null, danger: number | null) {
  if (f.level === null) return 'Nothing was recorded here, so no water is drawn.'
  if (f.quality !== 'good') return 'Suspect reading: it failed quality checks and is not confirmed.'
  if (danger !== null && f.level >= danger) return 'At or above the danger level.'
  if (warning !== null) return f.level >= warning ? 'At or above the warning level.' : 'Below the warning level.'
  return 'Recorded reading.'
}

export function ReplayView() {
  const [stations, setStations] = useState<ReplayStation[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [q, setQ] = useState('')
  const [gauge, setGauge] = useState('')
  const [events, setEvents] = useState<ReplayEventItem[] | null>(null)
  const [eventId, setEventId] = useState('')
  const [ev, setEv] = useState<ReplayEvent | null>(null)
  const [evError, setEvError] = useState<string | null>(null)
  const [i, setI] = useState(0)
  const [playing, setPlaying] = useState(false)
  const [speed, setSpeed] = useState(2)

  useEffect(() => {
    const p = new URLSearchParams(window.location.search)
    const wanted = p.get('event') ?? ''
    replayApi.stations().then(r => {
      if (!r.ok) return setError(r.message)
      setStations(r.data.items)
      const g = wanted.split('-')[0] || p.get('station') || ''
      const start = r.data.items.find(s => s.gauge_id === g) ?? r.data.items.find(s => s.gauge_id === '739') ?? r.data.items[0]
      if (start) { setGauge(start.gauge_id); setEventId(wanted) }
    })
  }, [])

  useEffect(() => {
    if (!gauge) return
    let stale = false
    setEvents(null)
    replayApi.events(gauge).then(r => {
      if (stale) return
      if (!r.ok) return setEvError(r.message)
      const items = r.data.items
      setEvents(items)
      // keep a linked event; otherwise the latest one whose days all have readings, else the latest
      const full = [...items].reverse().find(e => e.days_with_cwc_readings === e.days)
      setEventId(id => (items.some(e => e.event_id === id) ? id : (full ?? items[items.length - 1])?.event_id ?? ''))
    })
    return () => { stale = true }
  }, [gauge])

  useEffect(() => {
    setPlaying(false); setEv(null); setEvError(null)
    if (!eventId) return
    let stale = false
    replayApi.event(eventId).then(r => {
      if (stale) return
      if (!r.ok) return setEvError(r.message)
      setEv(r.data); setI(0)
      window.history.replaceState(null, '', `/replay?event=${encodeURIComponent(eventId)}`)
    })
    return () => { stale = true }
  }, [eventId])

  const frames = useMemo(() => (ev ? buildFrames(ev) : []), [ev])
  const last = frames.length - 1
  const cur = frames[Math.min(i, last)] as Frame | undefined

  useEffect(() => {
    if (!playing) return
    const id = window.setInterval(() => setI(n => Math.min(n + 1, last)), 600 / speed)
    return () => window.clearInterval(id)
  }, [playing, speed, last])
  useEffect(() => { if (playing && i >= last) setPlaying(false) }, [playing, i, last])

  const go = useCallback((n: number) => { setPlaying(false); setI(Math.max(0, Math.min(n, last))) }, [last])
  const seekTime = useCallback((t: number) => {
    let best = 0
    frames.forEach((f, k) => { if (Math.abs(f.t - t) < Math.abs(frames[best].t - t)) best = k })
    go(best)
  }, [frames, go])

  // the line joins readings at most one hour apart; any longer gap is left open
  const chart = useMemo(() => {
    const rows: LevelPoint[] = []
    let prev: number | null = null
    for (const f of frames) {
      if (f.level === null) { rows.push({ t: f.t, level: null, suspect: null }); prev = null; continue }
      if (prev !== null && f.t - prev > HOUR) rows.push({ t: (f.t + prev) / 2, level: null, suspect: null })
      const good = f.quality === 'good'
      rows.push({ t: f.t, level: good ? f.level : null, suspect: good ? null : f.level })
      prev = f.t
    }
    return rows
  }, [frames])

  const th = ev?.thresholds
  const warning = th?.comparable_with_readings ? th.warning_level_m : null
  const danger = th?.comparable_with_readings ? th.danger_level_m : null
  const [lo, hi] = useMemo(() => {
    const levels = (good: boolean) => frames.filter(f => f.level !== null && (!good || f.quality === 'good')).map(f => f.level as number)
    const v = levels(true).length ? levels(true) : levels(false)
    if (!v.length) return [0, 1]
    const top = Math.max(...v, ...[warning, danger].filter((x): x is number => x !== null))
    const bottom = Math.min(...v)
    const pad = Math.max((top - bottom) * 0.08, 0.2)
    return [bottom - pad, top + pad]
  }, [frames, warning, danger])

  const from = ev ? ms(`${ev.window.from}T00:00:00+05:30`) : 0
  const to = ev ? ms(`${ev.window.to}T00:00:00+05:30`) + DAY : 1
  const gaps = useMemo(() => (ev && frames.length ? ev.quality.days_without_readings.map(d => ms(`${d}T00:00:00+05:30`)) : []), [ev, frames])
  const days = ev ? Array.from({ length: ev.quality.days }, (_, k) => new Date(from + k * DAY + 12 * HOUR).toISOString().slice(0, 10)) : []
  const rain = useMemo(() => (ev?.rainfall ?? []).map(r => ({ ...r, t: ms(`${r.date}T12:00:00+05:30`) })), [ev])
  const rainToday = cur ? ev?.rainfall.find(r => r.date === cur.day)?.rain_mm ?? null : null
  const shown = useMemo(() => {
    const t = q.trim().toLowerCase()
    return (stations ?? []).filter(s => s.gauge_id === gauge || !t || [s.station_name, s.river, s.state, s.gauge_id].some(v => (v ?? '').toLowerCase().includes(t)))
  }, [stations, q, gauge])
  const notes = ev ? [...ev.quality.notes, ...(ev.excluded ? [`Data quality: ${ev.classification_text}`] : []), ...(ev.window.truncated ? ['Long event: only the first part is shown.'] : [])] : []

  return (
    <PlatformShell current="replay">
      <div>
        <h1 className="font-display text-[26px] font-semibold text-ink">Flood event replay</h1>
        <p className="mt-1 max-w-[80ch] text-[14px] leading-6 text-ink-2">Step through a recorded flood one reading at a time. Every level shown was recorded at that moment. Gaps stay gaps.</p>
      </div>
      {!stations ? <LoadState error={error} label="Loading stations…" /> : (
        <>
          <Section title="Choose a flood" testid="replay-controls">
            <div className="grid gap-3 md:grid-cols-3">
              <label className="block text-[12px] text-ink-2">Search stations
                <input className={field} value={q} onChange={e => setQ(e.target.value)} placeholder="Station, river, state or gauge id" data-testid="replay-search" />
              </label>
              <label className="block text-[12px] text-ink-2">Station ({shown.length} of {stations.length})
                <select className={field} value={gauge} onChange={e => { setEventId(''); setGauge(e.target.value) }} data-testid="replay-station">
                  {shown.map(s => <option key={s.gauge_id} value={s.gauge_id}>{s.station_name} · {s.state} · {s.events} events{s.cwc_readings_available ? '' : ' · no river readings'}</option>)}
                </select>
              </label>
              <label className="block text-[12px] text-ink-2">Flood event
                <select className={field} value={eventId} onChange={e => setEventId(e.target.value)} disabled={!events?.length} data-testid="replay-event">
                  {(events ?? []).slice().reverse().map(e => (
                    <option key={e.event_id} value={e.event_id}>{dayText(e.start_date)} · peak {e.peak_level_m === null ? 'unknown' : `${e.peak_level_m.toFixed(2)} m`} · {e.days_with_cwc_readings ? `readings on ${e.days_with_cwc_readings} of ${e.days} days` : 'no readings'}</option>
                  ))}
                </select>
              </label>
            </div>
            {events && !events.length && <p className="mt-2 text-[13px] text-ink">No recorded flood events at this station.</p>}
          </Section>

          {!ev ? (eventId || evError ? <LoadState error={evError} label="Loading the event…" /> : null) : (
            <>
              <Section title={`${ev.station_name}, ${dayText(ev.start_date)}${ev.end_date && ev.end_date !== ev.start_date ? ` to ${dayText(ev.end_date)}` : ''}`} testid="replay-summary"
                sub={[ev.river, ev.state, ev.published_flood_type].filter(Boolean).join(' · ')}>
                <dl className="grid gap-3 text-[13.5px] sm:grid-cols-2 lg:grid-cols-4">
                  <div><dt className="text-ink-2">Recorded peak</dt><dd className="font-semibold text-ink">{metres(ev.peak_level_m)}{ev.peak_date ? ` on ${dayText(ev.peak_date)}` : ''}</dd></div>
                  <div><dt className="text-ink-2">Warning level</dt><dd className="font-semibold text-ink">{metres(th?.warning_level_m)}</dd></div>
                  <div><dt className="text-ink-2">Danger level</dt><dd className="font-semibold text-ink">{metres(th?.danger_level_m)}</dd></div>
                  <div data-testid="replay-coverage"><dt className="text-ink-2">River readings</dt><dd className="font-semibold text-ink">
                    {ev.quality.readings ? `${ev.quality.readings} on ${ev.quality.days - ev.quality.days_without_readings.length} of ${ev.quality.days} days (${ev.quality.suspect} suspect, ${ev.quality.missing} blank)` : 'None'}</dd></div>
                </dl>
                {notes.map(n => <p key={n} className="mt-2 text-[13px] text-ink">{n}</p>)}
              </Section>

              {!cur ? <p className="rounded-xl border border-dashed border-ink-2 bg-card p-4 text-[14px] text-ink" data-testid="replay-no-readings">{ev.readings_unavailable_reason}</p> : (
                <>
                  <Section title="Replay" testid="replay-player">
                    <div className="grid gap-5 lg:grid-cols-[3fr_2fr]">
                      <div>
                        <RiverScene frame={{ level: cur.level, quality: cur.quality, label: frameText(cur) }} lo={lo} hi={hi} warning={warning} danger={danger} />
                        <p className="mt-2 text-[12.5px] text-ink-2" data-testid="replay-disclaimer">{ev.disclaimer}</p>
                      </div>
                      <div className="flex min-w-0 flex-col gap-4">
                        <div data-testid="replay-current" aria-live={playing ? 'off' : 'polite'}>
                          <p className="text-[13.5px] text-ink-2">{frameText(cur)}</p>
                          <p className="font-display text-[34px] font-semibold leading-tight text-ink tabular-nums">{cur.level === null ? 'No reading' : `${cur.level.toFixed(2)} m`}</p>
                          <p className="text-[13.5px] text-ink">{status(cur, warning, danger)}</p>
                          <p className="mt-1 text-[13px] text-ink-2">Catchment rain that day: {rainToday === null ? 'not available' : `${rainToday.toFixed(1)} mm`}</p>
                        </div>
                        <div className="flex flex-wrap gap-2">
                          <button type="button" className={btn} data-testid="replay-play" onClick={() => { if (i >= last) setI(0); setPlaying(p => !p) }}>
                            {playing ? <Pause size={16} aria-hidden /> : <Play size={16} aria-hidden />}{playing ? 'Pause' : 'Play'}</button>
                          <button type="button" className={btn} data-testid="replay-restart" onClick={() => go(0)}><RotateCcw size={16} aria-hidden />Restart</button>
                          <button type="button" className={btn} data-testid="replay-prev" aria-label="Previous reading" disabled={i <= 0} onClick={() => go(i - 1)}><SkipBack size={16} aria-hidden /></button>
                          <button type="button" className={btn} data-testid="replay-next" aria-label="Next reading" disabled={i >= last} onClick={() => go(i + 1)}><SkipForward size={16} aria-hidden /></button>
                          <label className="inline-flex items-center gap-1.5 text-[13px] text-ink-2">Speed
                            <select className={`h-10 rounded-lg border border-line-strong bg-card px-2 text-ink ${focusRing}`} value={speed} onChange={e => setSpeed(Number(e.target.value))} data-testid="replay-speed">
                              {SPEEDS.map(s => <option key={s} value={s}>{s}×</option>)}
                            </select>
                          </label>
                        </div>
                        <label className="block text-[12.5px] text-ink-2">Reading {i + 1} of {frames.length}
                          <input type="range" min={0} max={last} value={i} onChange={e => go(Number(e.target.value))} className="mt-1 w-full accent-[var(--ts-forest)]" data-testid="replay-slider" aria-valuetext={frameText(cur)} />
                        </label>
                        <div>
                          <p className="text-[12.5px] text-ink-2">Days (dashed: no readings; underlined: flood recorded)</p>
                          <div className="mt-1 flex flex-wrap gap-1" data-testid="replay-days">
                            {days.map(d => {
                              const none = ev.quality.days_without_readings.includes(d)
                              const flood = d >= ev.start_date && d <= (ev.end_date ?? ev.start_date)
                              return (
                                <button key={d} type="button" aria-current={cur.day === d ? 'date' : undefined} aria-label={`${dayText(d)}${none ? ', no readings' : ''}${flood ? ', flood recorded' : ''}`}
                                  onClick={() => { const k = frames.findIndex(f => f.day === d); if (k >= 0) go(k) }}
                                  className={`h-8 min-w-8 rounded-md border px-1 text-[12px] tabular-nums ${none ? 'border-dashed border-ink-2' : 'border-line-strong'} ${cur.day === d ? 'bg-ink text-card' : 'bg-card text-ink'} ${flood ? 'underline underline-offset-2' : ''} ${focusRing}`}>
                                  {Number(d.slice(8))}
                                </button>
                              )
                            })}
                          </div>
                        </div>
                      </div>
                    </div>
                  </Section>

                  <Section title="River level (m)" testid="replay-level-chart" sub="Readings are joined only when they are an hour apart. Shaded days have no readings. Click the chart to jump to that moment.">
                    <div className="relative h-[300px] w-full">
                      <LevelChart data={chart} from={from} to={to} lo={lo} hi={hi} warning={warning} danger={danger} gaps={gaps} dots={frames.length <= 400} onSeek={seekTime} />
                      <Cursor t={cur.t} from={from} to={to} />
                    </div>
                  </Section>
                </>
              )}

              <Section title="Rain over the catchment (mm a day)" testid="replay-rain-chart">
                {rain.length ? (
                  <div className="relative h-[180px] w-full"><RainChart data={rain} from={from} to={to} />{cur && <Cursor t={cur.t} from={from} to={to} />}</div>
                ) : <p className="text-[13.5px] text-ink">{ev.rainfall_unavailable_reason}</p>}
              </Section>

              {cur && (
                <Section title={`Readings on ${dayText(cur.day)}`} testid="replay-table">
                  <DataTable caption={`Readings on ${dayText(cur.day)}`} maxH="max-h-[22rem]"
                    cols={[{ key: 'time', label: 'Time (IST)', render: (r: Frame) => r.time ? <span className={r === cur ? 'font-bold underline' : ''}>{r.time.slice(11, 16)}</span> : 'Whole day' },
                      { key: 'level', label: 'Level (m)', num: true, render: (r: Frame) => r.level?.toFixed(2) ?? <NA text="no reading" /> }, { key: 'quality', label: 'Quality' }]}
                    rows={frames.filter(f => f.day === cur.day)} />
                </Section>
              )}

              <Section title="Sources" testid="replay-sources">
                <ul className="list-disc space-y-1 pl-5 text-[13.5px] text-ink">
                  <li>Flood event: {ev.provenance.event}</li><li>River readings: {ev.provenance.readings}</li><li>Rainfall: {ev.provenance.rainfall}</li>
                </ul>
                <p className="mt-2 text-[13px]"><a className={`text-ink underline underline-offset-2 ${focusRing}`} href={`/stations?station=${ev.gauge_id}`}>Open the station page</a></p>
              </Section>
            </>
          )}
        </>
      )}
    </PlatformShell>
  )
}
