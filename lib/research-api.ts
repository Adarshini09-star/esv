/**
 * Typed access to the historical research endpoints (backend/research/api.py) through the /api/py proxy.
 * Every displayed value arrives as a `Valued` object carrying its provenance; null means missing, never zero.
 */

export type ValueKind = 'observed' | 'derived' | 'model_input' | 'model_estimate' | 'metadata' | 'unavailable' | 'not_applicable'
export interface Valued<T = number> { value: T | null; kind: ValueKind; source: string; note?: string; unit?: string }
export type StationType = 'river' | 'reservoir' | 'barrage' | 'unknown'

export interface ResearchConfig {
  version: string
  disclaimer: string
  labels: Record<'historical_rate' | 'earlier_events' | 'model_probability' | 'rainfall' | 'station_classification' | 'data_availability' | 'limitations', string>
  definitions: Record<'severe_flood' | 'recorded_event' | 'historical_rate' | 'national_prior', string>
  eligibility: { min_earlier_events: number; requires: string[] }
  rainfall: { source: string; availability: string; windows: string; timing_caveat: string }
  model_text: { what: string; association: string; conditional: string; explanation_note: string }
}
export interface ResearchMeta {
  config: ResearchConfig
  data_files?: Record<string, { sha256: string; source?: string }>
  national_prior: { rate: number | null; severe_events: number; events: number; stations: number; period: [string, string] | null; source: string }
  model_loaded: boolean
  model: { frozen_key: string; n_train: number; training_population: { river: number; unknown_type: number }; identity_check: string } | null
  station_type_counts: Record<string, number>
  events_recorded: number
  events_excluded: number
  live_data: false
}
export interface StationItem {
  gauge_id: string; station_name: string; river: string; state: string; station_type: StationType; recorded_events: number
  // Stage 8 explorer fields: location, basin, the station page's own rate and basis, and the eligible-event count
  basin: string | null; latitude: number | null; longitude: number | null
  historical_rate: number | null; rate_basis: StationDetail['history']['basis']; included_events: number; severe_events: number | null; eligible_events: number
}
export interface StationEventRow {
  event_id: string; start_date: string; end_date: string; peak_level_m: number | null; severe: boolean | null
  excluded: boolean; classification_text: string; model_period: string; probability_available: boolean
}
export interface StationDetail {
  station: { gauge_id: string; station_name: string; river: string; basin: string; state: string; warning_level_m: Valued; danger_level_m: Valued; record_start: string; record_end: string }
  classification: { station_type: StationType; type_text: string; basis: string; justification: string; sources: string[]; confidence: string; unconfirmed: boolean; previous_type: string }
  history: {
    recorded_events: number; included_events: number; severe_events: number | null; excluded_events: number
    excluded_by_reason: Record<string, number>; events_without_danger_level: number; period: [string, string] | null
    shares_record_with: string | null; rate: Valued; basis: 'station' | 'national_average' | 'not_applicable' | 'unavailable_no_danger_level'; is_national_average: boolean
  }
  experimental_model: { shown_for_station_type: boolean; events_with_probability: number; note: string | null }
  events: StationEventRow[]
}
export interface ExplanationItem { group: string; label: string; logodds_shift: number }
export interface EventDetail {
  event_id: string; gauge_id: string; station_name: string; station_type: StationType
  observed: Record<'start_date' | 'end_date' | 'peak_date' | 'published_flood_type', Valued<string>> & Record<'duration_days' | 'peak_level_m' | 'warning_level_m' | 'danger_level_m' | 'peak_discharge_cumec', Valued> & { reached_danger_level: Valued<boolean> }
  data_quality: { classification: string; text: string; excluded: boolean; version: string; last_changed_in: string }
  model_period: { code: string; text: string; sample: 'in_sample' | 'held_out' | 'not_in_model_data'; statement: string }
  history_at_event: { earlier_events_with_danger_level: Valued; rate: Valued; is_national_average: boolean | null }
  rainfall: { values: Record<'T1d' | 'T3d' | 'T7d' | 'T10d', Valued>; source: string; availability: string; windows: string; timing_caveat: string; live: false }
  experimental_model: {
    eligible: boolean; reasons: string[]; label: string
    probability?: Valued; shown_alongside?: { historical_rate_at_event: number; earlier_events: number }
    explanation?: ExplanationItem[]; explanation_baseline_logodds?: number; explanation_note?: string; association_note?: string; conditional_note?: string
  }
}

// ---------------------------------------------------------------- Stage 8 aggregate views
export interface CountRow { included_events: number; severe_events: number; severe_share: number | null }
export interface Overview {
  definition: string
  totals: { stations: number; states: number; basins: number; rivers: number; events_recorded: number; events_excluded: number
    events_without_danger_level: number; events_included: number; severe_events: number; first_event: string; last_event: string }
  national_average: ResearchMeta['national_prior']
  station_types: Record<string, number>
  rate_basis_counts: Record<string, number>
  station_rate_distribution: { bins: Array<{ from: number; to: number; stations: number }>; stations: number; note: string }
  by_month: Array<CountRow & { month: string }>
  by_decade: Array<CountRow & { decade: string }>
  by_state: Array<CountRow & { state: string }>
  stations: Array<Pick<StationItem, 'gauge_id' | 'station_name' | 'state' | 'basin' | 'river' | 'station_type' | 'latitude' | 'longitude' | 'historical_rate' | 'rate_basis' | 'recorded_events' | 'eligible_events'>>
  experimental_model: { eligible_events: number; river_stations_with_eligible_events: number; in_sample_events: number; held_out_events: number }
  live_data: false
}
export interface RainWindow { severe_median_mm: number | null; not_severe_median_mm: number | null; events_with_value: number; events_missing: number }
export interface Analytics {
  definition: string
  duration: { bins: Array<CountRow & { bin: string }>; median_days_severe: number | null; median_days_not_severe: number | null; events_missing: number }
  peak_vs_danger: { bins: Array<CountRow & { bin: string }>; note: string; median_m_above_warning: number | null }
  rainfall: { windows: Record<'T1d' | 'T3d' | 'T7d' | 'T10d', RainWindow>; source: string; timing_caveat: string; note: string }
  seasonality: Array<CountRow & { month: string }>
  by_year: Array<CountRow & { year: number }>
  by_basin: Array<CountRow & { basin: string }>
  by_state: Array<CountRow & { state: string }>
  by_station_type: Array<CountRow & { station_type: string }>
  live_data: false
}
export interface CompareStation extends StationItem {
  warning_level_m: number | null; danger_level_m: number | null; median_duration_days: number | null; median_peak_minus_danger_m: number | null
  median_T3d_mm: number | null; median_T7d_mm: number | null; by_month: Array<CountRow & { month: string }>; period: [string, string] | null
}
export interface Compare { definition: string; stations: CompareStation[]; live_data: false }
export interface CohortRow { event_id: string; gauge_id: string; start_date: string; sample: 'in_sample' | 'held_out'; probability: number; historical_rate_at_event: number; reached_danger_level: boolean }
export interface CohortGroup { events: number; stations: number; mean_estimate: number; mean_historical_rate: number; observed_severe_share: number; correlation_estimate_vs_historical_rate: number }
export interface Cohort {
  available: boolean; reason?: string; events: CohortRow[]; summary: Partial<Record<'in_sample' | 'held_out', CohortGroup>>
  approved_evaluation: { text: string; source: string }; note: string; conditional: string; association: string; live_data: false
}

export type R<T> = { ok: true; data: T } | { ok: false; status: number; message: string }

export async function research<T>(path: string): Promise<R<T>> {
  let res: Response
  try {
    res = await fetch(`/api/py/research/${path}`, { cache: 'no-store' })
  } catch {
    return { ok: false, status: 0, message: 'The application server could not be reached.' }
  }
  let body: any = null
  try { body = await res.json() } catch { /* non-JSON */ }
  if (res.ok) return { ok: true, data: body as T }
  const msg = body?.detail?.message ?? body?.message ?? `Request failed (${res.status})`
  return { ok: false, status: res.status, message: String(msg) }
}
