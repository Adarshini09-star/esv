/** Historical flood event replay (backend/replay), through the /api/py proxy. Every reading is as recorded; null means missing. */
export interface ReplayStation { gauge_id: string; station_name: string | null; river: string | null; state: string | null; station_type: string; events: number; cwc_readings_available: boolean }
export interface ReplayEventItem { event_id: string; start_date: string; end_date: string | null; peak_level_m: number | null; days: number; days_with_cwc_readings: number; excluded: boolean; classification_text: string | null }
export interface ReplayReading { time: string; level_m: number | null; quality: string }
export interface ReplayEvent {
  event_id: string; gauge_id: string; station_name: string | null; river: string | null; state: string | null
  start_date: string; end_date: string | null; peak_date: string | null; peak_level_m: number | null; duration_days: number | null; published_flood_type: string | null
  classification_text: string | null; excluded: boolean
  thresholds: { warning_level_m: number | null; danger_level_m: number | null; comparable_with_readings: boolean }
  window: { from: string; to: string; pad_days: number; truncated: boolean }
  readings: ReplayReading[]; readings_unavailable_reason: string | null
  rainfall: Array<{ date: string; rain_mm: number | null }>; rainfall_unavailable_reason: string | null
  quality: { readings: number; good: number; suspect: number; missing: number; days: number; days_without_readings: string[]; notes: string[] }
  provenance: { event: string; readings: string; rainfall: string }; disclaimer: string
}
export type RR<T> = { ok: true; data: T } | { ok: false; message: string }

async function get<T>(path: string): Promise<RR<T>> {
  try {
    const res = await fetch(`/api/py/replay/${path}`, { cache: 'no-store' })
    const body = await res.json().catch(() => null)
    if (res.ok && body) return { ok: true, data: body as T }
    const d = body?.detail
    return { ok: false, message: (typeof d === 'string' ? d : d?.message) || body?.message || `Request failed (${res.status})` }
  } catch {
    return { ok: false, message: 'The application server could not be reached.' }
  }
}

export const replayApi = {
  stations: () => get<{ items: ReplayStation[]; cwc_available: boolean; cwc_reason: string | null }>('stations'),
  events: (g: string) => get<{ station_name: string; items: ReplayEventItem[] }>(`stations/${encodeURIComponent(g)}/events`),
  event: (id: string) => get<ReplayEvent>(`events/${encodeURIComponent(id)}`),
}

export interface StationLevelsData {
  gauge_id: string; station_name: string; available: boolean; reason?: string; first: string; last: string; good_readings: number; not_good_readings: number; warning_level_m: number | null
  yearly: Array<{ year: number; readings: number; median_m: number | null; highest_m: number | null }>
  monthly: Array<{ month: number; readings: number; median_level_m: number | null; mean_rain_mm: number | null }>
  warnings: string[]; note: string
}
export interface CoverageData { available: boolean; reason?: string; gauges_total: number; gauges_with_readings: number; readings: number; good: number; suspect: number; first: string; last: string; gauges_reporting_by_year: Array<{ year: string; gauges: number }> }
export const levelsApi = {
  station: (g: string) => get<StationLevelsData>(`stations/${encodeURIComponent(g)}/levels`),
  coverage: () => get<CoverageData>('coverage'),
}
