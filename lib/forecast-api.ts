/**
 * Flood Forecasting Research API (backend/forecast/api.py), through the /api/py proxy.
 * Predictions come only from a trained model in the registry; otherwise the API answers 422 or 503 with the reason.
 * This client never calls the legacy Phase 0 endpoints.
 */
export type FR<T> = { ok: true; data: T } | { ok: false; status: number; code?: string; message: string; body?: any }

export type InputKind = 'observed_level' | 'historical_rainfall_iped' | 'forecast_rainfall' | 'manual_scenario' | 'static_catchment' | 'station_metadata' | 'calendar'

export interface ModelStatus {
  task: 'occurrence' | 'level'; horizon_h: 24 | 48; trained: boolean; validated: boolean; calibrated: boolean | null
  status: 'not_trained' | 'invalid_model_card' | 'experimental' | 'validated'; metrics: Record<string, number> | null; model_card: string | null; reason: string | null
  evaluation?: LevelEvaluationData | null
}
export interface EvalGroup { group: string; n: number; mae: number; rmse: number; mae_persistence: number; skill: number }
export interface LevelEvaluationData {
  model_version: string; kind: string; trained_at: string; features: string[]; fitted_stations: number
  validation: Record<string, number>; gate: Record<string, boolean>; groups: EvalGroup[]
  baselines: Record<string, { n: number; mae: number; rmse: number; r2: number; coverage: number }>
  stations: { count: number; eligible_100_samples: number; better_than_persistence: number; median_skill: number; top5_share_of_abs_error: number; top5_gauges: string[] }
  r2_level: number; r2_of_change: number; residuals: Record<string, number>; feature_importance: Record<string, number>; authorisation: string
}
/** A real model output for a past date, beside the baselines and the level that was actually recorded. */
export interface LevelPrediction {
  task: 'level'; horizon_h: 24 | 48; gauge_id: string; issue_time: string
  prediction: { level_m: number; change_m: number; unit: string; kind: 'model_prediction'; target_time: string }
  issue_level_m: number; warning_level_m: number | null; danger_level_m: number | null; baselines: Array<{ name: string; level_m: number | null }>
  recorded_level_m: number | null; period: string; in_sample: boolean; model_version: string; warnings: string[]; model: ModelStatus
}
export interface TaskInfo { task: 'occurrence' | 'level'; title: string; target: string; candidates: string[]; baselines: string[]; metrics: string[]; horizons_h: number[] }
export interface DatasetInfo { name: string; kind: string; status: string; coverage: string; as_of: string | null; note: string }
/** A. Whether a real CWC delivery passed validation and its files still match their hashes. Says nothing about training. */
export interface ObservationAvailability { available: boolean; reason: string | null; validated_at: string | null; meaning: string }
/** B. Training readiness for one task and horizon. training_approved is always false: code never approves training. */
export interface TaskReadiness {
  task: 'occurrence' | 'level'; horizon_h: 24 | 48; title: string
  status: 'no_observations' | 'blocked' | 'requirements_met_pending_review'; status_text: string; training_approved: false
  counts: Record<string, number> | null; by_block: Record<string, Record<string, number>> | null; coverage: Record<string, Record<string, number>> | null
  requirements: Array<{ id: string; requirement: string; justification: string; met: boolean }>; blockers: string[]; counted_from_test_fixture: boolean
  review_notes?: string[] | null; exclusions?: Record<string, unknown> | null; target?: string | null
}
export interface Readiness { observation_availability: ObservationAvailability; training_readiness: TaskReadiness[]; training_approved: false; models: ModelStatus[]; note: string; live_data: false }
export interface ForecastMeta {
  title: string; status: string; tasks: TaskInfo[]; horizons_h: number[]; models: ModelStatus[]
  observations: { available: boolean; reason: string | null; validated_at: string | null }
  observation_availability: ObservationAvailability
  training_readiness: TaskReadiness[]
  training_approved: false
  datasets: DatasetInfo[]
  data_as_of: { artifacts_built_at: string; iped_last_day: string; indofloods_last_event: string; observations_validated_at: string | null }
  unavailable_reasons: Array<{ code: string; message: string }>
  definitions: { issue_time: string; issue_time_status: string; regression_target: string; occurrence_target: string; streams: string
    rainfall_window: string; splits: { train: number[]; validation: number[]; test: number[]; gap_days: number; test_rule: string } }
  cwc_coverage: { available: boolean; gauges_total: number; gauges_with_observations: number; unavailable_gauges: string[] | null
    unavailable_reason?: string; primary_stream?: string; separate_stream?: string }
  event_frequency_label: string; limitations: string[]; live_data: false
}
export interface ForecastStation {
  gauge_id: string; station_name: string; river: string | null; basin: string | null; state: string | null; station_type: string
  is_regulated: number; stage_only: number; datum_suspect: number; station_group: string; sub_basin: string
  iped_first: string | null; iped_last: string | null; iped_missing_area_fraction: number | null; latest_event_1991_2020: string | null
}
export interface MonthFrequency { month: number; record_years: number; events_started: number; years_with_event: number; share_of_years_with_event: number | null; events_per_year: number | null }
export interface Baseline { gauge_id: string; station_name: string; label: string; definition: string; record_span: [string, string]; months: MonthFrequency[]; caveats: string[] }
export interface InputRec { name: string; value: number | string | null; unit: string; kind: InputKind; source: string; observed_at: string | null; retrieved_at: string | null; window: string | null; warnings: string[] }
export interface Inputs { gauge_id: string; station_name: string; issue_date: string; issue_time: string; inputs: InputRec[]; warnings: string[]; live_data: false }
export interface Unavailable {
  detail: string; code: string; task: 'occurrence' | 'level'; horizon_h: number; gauge_id: string; issue_time: string
  prediction: null; model: ModelStatus; missing_inputs?: string[]; warnings: string[]
  baselines?: Array<{ name: string; available: boolean; reason?: string; label?: string; endpoint?: string }>
}
export interface Observations { gauge_id: string; available: boolean; code?: string; reason?: string; readings: Array<{ obs_time: string; level_m: number | null; quality: string; reading_type: string }> }

/** The project's issue-time contract: 08:00 IST on the chosen date (working decision, subject to project-guide approval). */
export const issueTimeFor = (isoDate: string) => `${isoDate}T08:00:00+05:30`

async function call<T>(path: string, init?: RequestInit): Promise<FR<T>> {
  let res: Response
  try {
    res = await fetch(`/api/py/forecast/${path}`, { cache: 'no-store', ...init })
  } catch {
    return { ok: false, status: 0, message: 'The application server could not be reached.' }
  }
  let body: any = null
  try { body = await res.json() } catch { /* not JSON */ }
  if (res.ok) return { ok: true, data: body as T }
  const d = body?.detail
  return { ok: false, status: res.status, code: body?.code, message: typeof d === 'string' ? d : `Request failed (${res.status})`, body }
}

export const forecastApi = {
  meta: () => call<ForecastMeta>('meta'),
  readiness: () => call<Readiness>('readiness'),
  stations: () => call<{ stations: ForecastStation[]; count: number }>('stations'),
  baseline: (g: string) => call<Baseline>(`stations/${encodeURIComponent(g)}/baseline`),
  /** issueTime must be exactly 08:00 IST with an offset (issueTimeFor). The API answers 422 otherwise. */
  inputs: (g: string, issueTime: string) => call<Inputs>(`stations/${encodeURIComponent(g)}/inputs?issue_time=${encodeURIComponent(issueTime)}`),
  observations: (g: string) => call<Observations>(`stations/${encodeURIComponent(g)}/observations`),
  /** 200 with a prediction; 422 when this date cannot be predicted; 503 when the model is not trained. The body explains why. */
  probe: (task: 'occurrence' | 'level', g: string, issueTime: string, horizon: 24 | 48) =>
    call<LevelPrediction>(task, { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ gauge_id: g, issue_time: issueTime, horizon_h: horizon, mode: 'historical_replay' }) }),
}
