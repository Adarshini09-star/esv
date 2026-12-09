'use client'

/**
 * Single source of truth for dashboard data. Every page reads from here; nothing on screen is computed from
 * values the backend did not send. Each resource carries its own loading/error state so a page can show an
 * honest unavailable state instead of a number.
 */
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react'
import {
  api, ApiError, ApiResult, DataMode, LocationsResponse, RiskResponse, HistoryResponse, AlertsResponse,
  MetricsResponse, RulesResponse, HealthResponse, Acknowledgement, Location,
} from '@/lib/api'

export interface UserSession { id: string; name: string; email: string; image?: string | null }

export type Res<T> = { state: 'loading'; data?: T; error?: undefined } | { state: 'ok'; data: T; error?: undefined } | { state: 'error'; data?: undefined; error: ApiError }

export interface SavedReport {
  id: number
  title: string
  location: string
  summary: string
  category?: string | null
  riskLevel: string
  riskScore: number
  decision?: string | null
  recommendation?: string | null
  metricsJson?: string | null
  parametersJson?: string | null
  inputsJson?: string | null
  modelVersion?: string | null
  dataMode: 'demo' | 'operational' | 'unknown'
  createdAt: string
}

export type HistoryRange = '24 hours' | '7 days' | '30 days'

interface Ctx {
  mode: DataMode
  user: UserSession | null
  health: Res<HealthResponse>
  stations: Res<LocationsResponse>
  alerts: Res<AlertsResponse>
  metrics: Res<MetricsResponse>
  rules: Res<RulesResponse>
  selectedId: string | null
  selectStation: (id: string) => void
  selectedStation: Location | null
  risk: Res<RiskResponse>
  history: Res<HistoryResponse>
  historyRange: HistoryRange
  setHistoryRange: (r: HistoryRange) => void
  fetchedAt: Date | null
  refresh: () => void
  acks: Res<Acknowledgement[]> | null
  acknowledge: (alertId: string, note?: string) => Promise<{ ok: boolean; message: string }>
  reports: Res<SavedReport[]> | null
  reloadReports: () => void
  deleteReport: (id: number) => Promise<{ ok: boolean; message: string }>
  saveReport: (title: string, notes: string) => Promise<{ ok: boolean; message: string }>
}

const DataContext = createContext<Ctx | null>(null)

export function useData() {
  const ctx = useContext(DataContext)
  if (!ctx) throw new Error('useData must be used inside DataProvider')
  return ctx
}

const loading = { state: 'loading' } as const
const fromResult = <T,>(r: ApiResult<T>): Res<T> => (r.ok ? { state: 'ok', data: r.data } : { state: 'error', error: r.error })
const DEFAULT_STATION_KEY = 'terrasense-default-station'

async function jsonFetch<T>(url: string, init?: RequestInit): Promise<ApiResult<T>> {
  try {
    const res = await fetch(url, { cache: 'no-store', ...init })
    const body = await res.json().catch(() => ({}))
    if (res.ok) return { ok: true, data: body as T }
    return { ok: false, error: { status: res.status, code: 'error', message: body?.error || `Request failed (${res.status})` } }
  } catch {
    return { ok: false, error: { status: 0, code: 'backend_unavailable', message: 'The application server could not be reached.' } }
  }
}

export function DataProvider({ mode, user, children }: { mode: DataMode; user: UserSession | null; children: React.ReactNode }) {
  const q = `mode=${mode}`
  const [tick, setTick] = useState(0)
  const [health, setHealth] = useState<Res<HealthResponse>>(loading)
  const [stations, setStations] = useState<Res<LocationsResponse>>(loading)
  const [alerts, setAlerts] = useState<Res<AlertsResponse>>(loading)
  const [metrics, setMetrics] = useState<Res<MetricsResponse>>(loading)
  const [rules, setRules] = useState<Res<RulesResponse>>(loading)
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [risk, setRisk] = useState<Res<RiskResponse>>(loading)
  const [history, setHistory] = useState<Res<HistoryResponse>>(loading)
  const [historyRange, setHistoryRange] = useState<HistoryRange>('24 hours')
  const [fetchedAt, setFetchedAt] = useState<Date | null>(null)
  const [acks, setAcks] = useState<Res<Acknowledgement[]> | null>(user ? loading : null)
  const [reports, setReports] = useState<Res<SavedReport[]> | null>(user ? loading : null)

  const refresh = useCallback(() => setTick(t => t + 1), [])

  // Station-independent resources
  useEffect(() => {
    let cancelled = false
    setStations(s => (s.state === 'ok' ? s : loading))
    Promise.all([
      api<HealthResponse>('health'),
      api<LocationsResponse>(`locations?${q}`),
      api<AlertsResponse>(`alerts?${q}`),
      api<MetricsResponse>('ml/metrics'),
      api<RulesResponse>('rules'),
    ]).then(([h, l, a, m, r]) => {
      if (cancelled) return
      setHealth(fromResult(h)); setStations(fromResult(l)); setAlerts(fromResult(a))
      setMetrics(fromResult(m)); setRules(fromResult(r))
      setFetchedAt(l.ok ? new Date() : null)
      if (l.ok) {
        setSelectedId(prev => {
          if (prev && l.data.items.some(i => i.id === prev)) return prev
          let stored: string | null = null
          try { stored = localStorage.getItem(DEFAULT_STATION_KEY) } catch { /* storage unavailable */ }
          return l.data.items.find(i => i.id === stored)?.id ?? l.data.items[0]?.id ?? null
        })
      } else {
        setRisk({ state: 'error', error: l.error })
        setHistory({ state: 'error', error: l.error })
      }
    })
    return () => { cancelled = true }
  }, [q, tick])

  // Selected station
  useEffect(() => {
    if (!selectedId) return
    let cancelled = false
    setRisk(loading)
    api<RiskResponse>(`risk/${selectedId}?${q}`).then(r => { if (!cancelled) setRisk(fromResult(r)) })
    return () => { cancelled = true }
  }, [selectedId, q, tick])

  useEffect(() => {
    if (!selectedId) return
    let cancelled = false
    setHistory(loading)
    api<HistoryResponse>(`history/${selectedId}?range_type=${encodeURIComponent(historyRange)}&${q}`)
      .then(r => { if (!cancelled) setHistory(fromResult(r)) })
    return () => { cancelled = true }
  }, [selectedId, historyRange, q, tick])

  // Signed-in resources
  const loadAcks = useCallback(async () => {
    if (!user) return
    const r = await jsonFetch<{ acknowledgements: Acknowledgement[] }>(`/api/acknowledgements?mode=${mode}`)
    setAcks(r.ok ? { state: 'ok', data: r.data.acknowledgements } : { state: 'error', error: r.error })
  }, [user, mode])

  const reloadReports = useCallback(async () => {
    if (!user) return
    setReports(prev => prev ?? loading)
    const r = await jsonFetch<{ reports: SavedReport[] }>('/api/reports')
    setReports(r.ok ? { state: 'ok', data: r.data.reports } : { state: 'error', error: r.error })
  }, [user])

  useEffect(() => { loadAcks(); reloadReports() }, [loadAcks, reloadReports, tick])

  const acknowledge = useCallback(async (alertId: string, note?: string) => {
    const r = await jsonFetch<{ created: boolean }>('/api/acknowledgements', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ alertId, dataMode: mode, note: note || undefined }),
    })
    if (r.ok) await loadAcks()
    return { ok: r.ok, message: r.ok ? (r.data.created ? 'Acknowledged.' : 'Already acknowledged.') : r.error.message }
  }, [mode, loadAcks])

  const deleteReport = useCallback(async (id: number) => {
    const r = await jsonFetch(`/api/reports/${id}`, { method: 'DELETE' })
    if (r.ok) setReports(prev => (prev?.state === 'ok' ? { state: 'ok', data: prev.data.filter(x => x.id !== id) } : prev))
    return { ok: r.ok, message: r.ok ? 'Report deleted.' : r.error.message }
  }, [])

  const selectStation = useCallback((id: string) => setSelectedId(id), [])
  const selectedStation = useMemo(
    () => (stations.state === 'ok' ? stations.data.items.find(i => i.id === selectedId) ?? null : null),
    [stations, selectedId],
  )

  // Saving uses the risk assessment currently on screen, with its provenance.
  const riskRef = useRef(risk)
  riskRef.current = risk
  const saveReport = useCallback(async (title: string, notes: string) => {
    const cur = riskRef.current
    if (!user || cur.state !== 'ok') return { ok: false, message: 'Nothing to save yet.' }
    const d = cur.data
    const de = d.decision_engine
    const payload = {
      title: title.trim() || `${d.location.name} situation report${d.data_mode === 'demo' ? ' (demo data)' : ''}`,
      location: d.location.name,
      summary: notes.trim() || `${d.gauge.status_label}: stage ${d.gauge.stage_m} m against warning level ${d.gauge.warning_level_m} m. ${de.decision}.`,
      category: de.dominant_hazard,
      riskLevel: de.overall_level,
      riskScore: de.overall_score,
      decision: de.decision,
      recommendation: de.recommendations[0]?.action ?? '',
      dataMode: d.data_mode,
      modelVersion: d.forecast.current_conditions_model.model_version,
      inputsJson: d.readings,
      metricsJson: {
        gauge: d.gauge,
        current_conditions_model: d.forecast.current_conditions_model,
        forecast_horizons: d.forecast.horizons.map(h => ({ hours: h.hours, available: h.available })),
        heat_index_c: d.heat.heat_index_c,
        indicative_aqi: d.air_quality.aqi,
        provenance: d.provenance,
        generated_at: d.generated_at,
      },
      parametersJson: { decision: de, alerts_rule_source: '/rules' },
    }
    const r = await jsonFetch('/api/reports', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) })
    if (r.ok) reloadReports()
    return { ok: r.ok, message: r.ok ? `Report saved for ${d.location.name}.` : r.error.message }
  }, [user, reloadReports])

  const value: Ctx = {
    mode, user, health, stations, alerts, metrics, rules, selectedId, selectStation, selectedStation,
    risk, history, historyRange, setHistoryRange, fetchedAt, refresh, acks, acknowledge,
    reports, reloadReports, deleteReport, saveReport,
  }
  return <DataContext.Provider value={value}>{children}</DataContext.Provider>
}

export const DEFAULT_STATION_STORAGE_KEY = DEFAULT_STATION_KEY
