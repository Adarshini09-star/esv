/**
 * Typed access to the FastAPI backend through the /api/py proxy.
 *
 * Phase 0: types are written by hand to match backend/main.py; tests/unit/test_frontend_contract.py checks
 * that every field the dashboard reads exists in a real demo response. (Generating these from FastAPI's
 * OpenAPI schema needs response models on the backend; that is left for Phase 1.)
 */

export type DataMode = 'demo' | 'operational'
export type SourceType = 'demo' | 'observed' | 'forecast' | 'reanalysis' | 'derived' | 'scenario' | 'synthetic'

export interface Provenance {
  source_type: SourceType
  source: string
  observed_at: string | null
  note?: string
}

export interface ApiError {
  status: number
  code: 'backend_unavailable' | 'operational_data_unavailable' | 'not_found' | 'model_unavailable' | 'legacy_model_quarantined' | 'error'
  message: string
}

export type ApiResult<T> = { ok: true; data: T } | { ok: false; error: ApiError }

export async function api<T>(path: string, init?: RequestInit): Promise<ApiResult<T>> {
  let res: Response
  try {
    res = await fetch(`/api/py/${path}`, { cache: 'no-store', ...init })
  } catch {
    return { ok: false, error: { status: 0, code: 'backend_unavailable', message: 'The application server could not be reached.' } }
  }
  let body: any = null
  try { body = await res.json() } catch { /* non-JSON body */ }
  if (res.ok) return { ok: true, data: body as T }

  const detail = body?.detail
  if (res.status === 503 && body?.error === 'backend_unavailable') {
    return { ok: false, error: { status: 503, code: 'backend_unavailable', message: body.message } }
  }
  if (res.status === 503 && detail?.code) {
    return { ok: false, error: { status: 503, code: detail.code, message: detail.message } }
  }
  if (res.status === 410 && detail?.code === 'legacy_model_quarantined') {
    return { ok: false, error: { status: 410, code: 'legacy_model_quarantined', message: detail.message } }
  }
  if (res.status === 404) {
    return { ok: false, error: { status: 404, code: 'not_found', message: String(detail ?? 'Not found') } }
  }
  return { ok: false, error: { status: res.status, code: 'error', message: typeof detail === 'string' ? detail : `Request failed (${res.status})` } }
}

export type StationStatus = 'normal' | 'approaching' | 'warning' | 'danger' | 'unknown'

/** River stage against the station's thresholds, computed by the backend's status rules (GET /rules). */
export interface Gauge {
  stage_m: number | null
  warning_level_m: number | null
  danger_level_m: number | null
  margin_to_warning_m: number | null
  margin_to_danger_m: number | null
  status: StationStatus
  status_label: string
  approach_margin_m: number
  threshold_source: string | null
  source_type: SourceType
  observed_at: string | null
}

export interface Location {
  id: string
  name: string
  region: string
  description?: string
  elevation_m: number
  slope_degrees: number
  impervious_surface_pct: number
  drainage_capacity_m3s: number
  thresholds: { warning_level_m: number; danger_level_m: number; source: string }
  gauge: Gauge
  data_mode: DataMode
}

export interface StationSummary {
  stations_total: number
  stations_reporting: number
  active_flood_warnings: number
  stations_approaching_warning: number
  forecasts_requiring_attention: number | null
  forecasts_note: string
  computed_from: string
}

export interface LocationsResponse {
  items: Location[]
  summary: StationSummary
  data_mode: DataMode
  provenance: Provenance
  generated_at: string
}

export interface HealthResponse {
  status: string
  ml_model_loaded: boolean
  model: { training_data: string; version: string }
  data_modes: { demo: string; operational: string }
  timestamp: string
}

export interface Reading {
  value: number | null
  unit: string
  source_type: SourceType
  source: string
  observed_at: string | null
  status: string
}

export interface ForecastHorizon {
  hours: number
  available: boolean
  warning_probability: number | null
  danger_probability: number | null
  reason: string
}

export interface Forecast {
  horizons: ForecastHorizon[]
  current_conditions_model: {
    /** 'quarantined' (default): probability is null. 'legacy_synthetic_demo': developer override only. */
    status: 'quarantined' | 'legacy_synthetic_demo'
    probability: number | null
    horizon_hours: null
    target: string
    calibrated: boolean
    model_version: string
    training_data: string
  }
  danger_level_supported: boolean
}

export type Severity = 'Critical' | 'Warning' | 'Advisory' | 'Informational'

export interface Measurement { name: string; value: number | null; unit: string }

export interface AlertRule {
  id: string
  hazard: string
  severity: Severity
  title: string
  condition: string
  threshold_source: string
  action: string
  role: string
}

export interface RulesResponse {
  station_status: { rules: Array<{ status: string; condition: string; note?: string }>; labels: Record<string, string>; approach_margin_m: number }
  alert_rules: AlertRule[]
  severity_order: Severity[]
  forecast_horizons_hours: number[]
}

export interface Acknowledgement {
  id: number
  alertId: string
  stationId: string
  ruleId: string
  dataMode: DataMode
  note: string | null
  createdAt: string
}

export interface SensorReadings {
  rainfall_24h_mm: number
  rainfall_72h_mm: number
  river_gauge_m: number
  soil_saturation_pct: number
  temperature_c: number
  humidity_pct: number
  pm25: number
  pm10: number
  no2: number
  co: number
  elevation_m: number
  slope_degrees: number
  impervious_surface_pct: number
  drainage_capacity_m3s: number
}

export interface Recommendation { hazard: string; priority: string; action: string; rationale: string }

export interface ModelProvenance {
  model_type: string
  trained_at: string | null
  training_data: 'synthetic' | string
  warning: string
}

export interface RiskResponse {
  location: Location
  sensor_readings: SensorReadings
  readings: Record<keyof SensorReadings, Reading>
  gauge: Gauge
  forecast: Forecast
  model_feature_importances: Array<{ feature: string; importance: number }>
  data_mode: DataMode
  provenance: Provenance
  observed_at: string | null
  generated_at: string
  flood: {
    current_risk: { score: number; level: string; factors: string[]; method: string }
    ml_prediction: { flood_probability: number | null; predicted_flood: boolean | null; calibrated: boolean; status: 'quarantined' | 'legacy_synthetic_demo'; synthetic_model: true; model: ModelProvenance }
    combined_score: number
    combined_level: string
    weights: { flood_rule_index: number; flood_model_probability: number; note?: string }
  }
  heat: { score: number | null; level: string; temperature_c: number; humidity_pct: number; heat_index_c: number; within_valid_range: boolean; method: string; advisory: string }
  air_quality: { score: number; aqi: number; category: string; level: string; dominant_pollutant: string; method: string; sub_indices: Record<string, number>; raw_pollutants: { pm25: number; pm10: number } }
  decision_engine: {
    overall_level: string
    overall_score: number
    dominant_hazard: string
    decision: string
    causal_reasons: string[]
    recommendations: Recommendation[]
    composite_scores: Record<string, number | null>
    actionable: boolean
    data_mode: DataMode
    method: string
  }
  feature_influence: {
    method: string
    is_shap: false
    note: string
    factors: Array<{ feature: string; current_value: number; reference_value: number; direction: string; influence: number }>
  }
}

export interface WhatIfInputs {
  rainfall_24h_mm: number
  rainfall_72h_mm: number
  river_gauge_m: number
  soil_saturation_pct: number
}

export interface WhatIfSide {
  gauge: Gauge
  alerts: Alert[]
  inputs: WhatIfInputs & { temperature_c: number; humidity_pct: number }
  flood_current_score: number
  flood_ml_probability: number | null
  composite_flood_score: number
  flood_level: string
  heat: { score: number | null; heat_index_c: number; within_valid_range: boolean }
  overall_level: string
  dominant_hazard: string
  decision: string
  recommendations?: Recommendation[]
}

export interface WhatIfResponse {
  location_id: string
  data_mode: DataMode
  is_scenario: true
  provenance: Provenance
  assumptions: string[]
  baseline: WhatIfSide
  scenario: WhatIfSide
  deltas: { delta_composite_flood_score: number; delta_probability_pct: number | null; delta_heat_score: number | null; level_escalated: boolean }
}

export interface HistoryResponse {
  data_mode: DataMode
  series_type: 'synthetic'
  provenance: Provenance
  points: Array<{ timestamp: string; rainfall_mm: number; river_gauge_m: number; soil_saturation_pct: number }>
}

/** An alert produced by a documented rule (GET /rules). */
export interface Alert {
  id: string
  rule_id: string
  station_id: string
  station_name: string
  severity: Severity
  hazard: string
  title: string
  condition: string
  measurement: Measurement
  threshold: Measurement & { source: string | null }
  recommended_action: string
  responsible_role: string
  evaluated_at: string
  observed_at: string | null
  data_mode: DataMode
  is_scenario: boolean
}

export interface AlertsResponse {
  data_mode: DataMode
  provenance: Provenance
  evaluated_at: string
  count: number
  counts_by_severity: Record<Severity, number>
  alerts: Alert[]
}

export interface MetricsResponse {
  model_type: string
  sample_size: number
  features: string[]
  positive_rate: number
  evaluation: { accuracy: number; precision: number; recall: number; f1_score: number; roc_auc: number; pr_auc: number }
  feature_importances: Array<{ feature: string; importance: number }>
  provenance: ModelProvenance
  model_version: string
}
