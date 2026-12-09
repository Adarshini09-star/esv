/**
 * Station weather from Open-Meteo (backend/weather/api.py), through the /api/py proxy.
 * Weather is separate from every model in TerraSense: nothing here is passed to the V2 exceedance estimator.
 * Values are weather-model data (current, recent past) or forecasts; none is a river-level or rain-gauge measurement.
 */
export type WeatherR<T> = { ok: true; data: T } | { ok: false; status: number; message: string }

export interface WeatherStation {
  gauge_id: string; station_name: string | null; river: string | null; state: string | null
  latitude: number | null; longitude: number | null; coordinate_source: string
}
export interface WeatherSource {
  name: string; url: string; endpoint: string; licence: string; licence_url: string; attribution: string; data_kind: string
}
export interface WeatherHour { time: string; precipitation_mm: number | null; rain_mm: number | null; probability_pct?: number | null }
export interface WeatherDay { date: string; precipitation_mm: number | null; rain_mm: number | null; probability_max_pct?: number | null }
export interface WeatherCurrent {
  kind: 'current_model'; label: string; valid_at: string; interval_minutes: number
  temperature_c: number | null; relative_humidity_pct: number | null; precipitation_mm: number | null; rain_mm: number | null; note: string
}
export interface WeatherRecent {
  kind: 'recent_model'; label: string; note: string
  hourly_last_24h: WeatherHour[]; total_last_24h_mm: number | null; daily: WeatherDay[]; total_last_7d_mm: number | null
}
export interface WeatherToday { kind: 'today_mixed'; date: string; precipitation_mm: number | null; rain_mm: number | null; note: string }
export interface WeatherForecast {
  kind: 'forecast'; label: string; note: string
  hourly_next_48h: WeatherHour[]; total_next_24h_mm: number | null; total_next_48h_mm: number | null; daily: WeatherDay[]
}
export interface StationWeather {
  available: true; station: WeatherStation
  grid_cell: { latitude: number | null; longitude: number | null; elevation_m: number | null; note: string }
  retrieved_at: string; timezone: string; utc_offset_seconds: number
  current: WeatherCurrent; recent: WeatherRecent; today: WeatherToday | null; forecast: WeatherForecast
  units: { temperature: string; relative_humidity: string; precipitation: string; probability: string }
  source: WeatherSource; disclaimers: string[]; v2_model_input: false
  cache: { served_from_cache: boolean; age_seconds: number }
}
export interface StationWeatherUnavailable {
  available: false; reason: string; station: WeatherStation; source: WeatherSource; v2_model_input: false
}

export async function stationWeather(gaugeId: string): Promise<WeatherR<StationWeather | StationWeatherUnavailable>> {
  let res: Response
  try {
    res = await fetch(`/api/py/weather/stations/${encodeURIComponent(gaugeId)}`, { cache: 'no-store' })
  } catch {
    return { ok: false, status: 0, message: 'The application server could not be reached, so weather data is unavailable.' }
  }
  let body: any = null
  try { body = await res.json() } catch { /* non-JSON */ }
  if (res.ok && body) return { ok: true, data: body }
  const d = body?.detail
  const message = typeof d === 'string' ? d : body?.message
  return { ok: false, status: res.status, message: message || `Weather data could not be loaded (${res.status}).` }
}
