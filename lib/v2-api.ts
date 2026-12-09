/**
 * Typed access to the V2 exceedance model (backend/v2/api.py) through the /api/py proxy.
 * Every response is historical or manually entered; none is live data.
 */
export type V2R<T> = { ok: true; data: T } | { ok: false; status: number; message: string }

export interface V2Station {
  gauge_id: string; station_name: string | null; river: string | null; state: string | null; basin: string | null
  station_type: string; warning_level_m: number | null; danger_level_m: number | null; gauge_start_date: string
  recorded_events: number; datum_caution: boolean; min_recorded_exceedance_m: number | null; station_flag_target_extreme: string
}
export interface V2Event { event_id: string; start_date: string; split: 'train' | 'val' | 'test'; split_label: string; observed_exceedance_m: number }
export interface Metric { n: number; mae_m: number; rmse_m: number; r2: number | null }
export interface V2Meta {
  name: string; model: string; target: string; units: string
  inputs: { count: number; numeric: number; one_hot: number; rainfall_windows: string[]; not_inputs: string[] }
  training: { events: Record<string, number>; period: string; dataset: string }
  reported_metrics: { temporal_val: Record<string, number>; temporal_test: Record<string, number>; unseen_gauge_holdout: Record<string, number> }
  recomputed: { temporal_test_all: Metric; temporal_test_datum_consistent: Metric; temporal_val_datum_consistent: Metric
    constant_baseline_val_datum_consistent: Metric; datum_suspect_events: number }
  baseline: { constant_median_exceedance_m: number; definition: string; note: string }
  limitations: string[]; live_data: false
}
export interface V2Prediction {
  mode: 'historical_event' | 'scenario'; event_id?: string; station: V2Station
  inputs: { start_date: string; rainfall_mm: Record<string, number>; source: string; is_live: false }
  prediction: { exceedance_m: number; range_m?: [number, number] | null; implied_peak_level_m: number | null; units: string }
  observed?: { exceedance_m: number; peak_flood_level_m: number; error_m: number; split: string; split_label: string }
  baseline: V2Meta['baseline']; warnings: string[]; live_data: false
}

async function call<T>(path: string, init?: RequestInit): Promise<V2R<T>> {
  let res: Response
  try {
    res = await fetch(`/api/py/v2/${path}`, { cache: 'no-store', ...init })
  } catch {
    return { ok: false, status: 0, message: 'The application server could not be reached.' }
  }
  let body: any = null
  try { body = await res.json() } catch { /* non-JSON */ }
  if (res.ok) return { ok: true, data: body as T }
  const d = body?.detail
  const message = typeof d === 'string' ? d : Array.isArray(d) ? d.map((x: any) => x?.msg).filter(Boolean).join('; ') : body?.message
  return { ok: false, status: res.status, message: message || (res.status === 503 ? 'The model service is unavailable.' : `Request failed (${res.status}).`) }
}

export const v2 = {
  meta: () => call<V2Meta>('meta'),
  stations: () => call<{ stations: V2Station[]; count: number }>('stations'),
  events: (gauge: string) => call<{ events: V2Event[] }>(`events?gauge_id=${encodeURIComponent(gauge)}`),
  predictEvent: (eventId: string) => call<V2Prediction>('predict', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ mode: 'historical_event', event_id: eventId }) }),
  predictScenario: (gaugeId: string, startDate: string, rainfall: Record<string, number>) =>
    call<V2Prediction>('predict', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ mode: 'scenario', gauge_id: gaugeId, start_date: startDate, rainfall_mm: rainfall }) }),
}
