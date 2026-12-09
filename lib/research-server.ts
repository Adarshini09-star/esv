/**
 * Server-side read of the research API (used when saving a research report). The snapshot is always fetched here by
 * the server from FastAPI, never accepted from the browser, so a saved report is exactly what the research API returned.
 */
const FASTAPI_URL = process.env.FASTAPI_URL || 'http://127.0.0.1:8000'
const TIMEOUT_MS = 10_000

export const GAUGE_RE = /^\d{1,5}$/
export const EVENT_RE = /^\d{1,5}-\d{1,4}$/

export type ResearchFetch = { ok: true; data: any } | { ok: false; status: number; message: string }

export async function fetchResearch(path: string): Promise<ResearchFetch> {
  let res: Response
  try {
    res = await fetch(`${FASTAPI_URL}/research/${path}`, { cache: 'no-store', signal: AbortSignal.timeout(TIMEOUT_MS) })
  } catch {
    return { ok: false, status: 503, message: 'The research service is unavailable, so the report could not be saved.' }
  }
  let body: any = null
  try { body = await res.json() } catch { /* non-JSON */ }
  if (res.ok) return { ok: true, data: body }
  return { ok: false, status: res.status === 404 || res.status === 400 ? res.status : 502, message: body?.detail?.message ?? `Research request failed (${res.status}).` }
}

/** The data versions a snapshot came from: file hashes, classification and presentation config. */
export function dataVersions(meta: any) {
  const files = meta?.data_files ?? {}
  const sha = (k: string) => (typeof files?.[k]?.sha256 === 'string' ? files[k].sha256 : null)
  return {
    events_sha256: sha('events.csv'),
    stations_sha256: sha('stations.csv'),
    model_sha256: sha('model/lr_setC_frozen.joblib'),
    classification: 'event classification v4 (approved 2026-11-28)',
    station_metadata: 'station metadata v2 (approved 2026-11-27)',
    presentation_config: meta?.config?.version ?? null,
    saved_from: 'TerraSense research API',
  }
}

/** Mutating requests from a browser must come from this site (defence in depth on top of SameSite=Lax cookies). */
export function sameOrigin(request: Request): boolean {
  const origin = request.headers.get('origin')
  if (!origin) return true
  try {
    return new URL(origin).host === (request.headers.get('x-forwarded-host') ?? request.headers.get('host') ?? new URL(request.url).host)
  } catch {
    return false
  }
}
