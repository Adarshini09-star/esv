/**
 * Client for the signed-in user's research reports (/api/research-reports). Reports are snapshots of a station or event
 * page saved by the server from the research API, with the data versions they came from.
 */
export type ReportKind = 'station' | 'event'
export interface ReportListItem { id: number; kind: ReportKind; targetId: string; title: string; note: string | null; dataVersionsJson: string; createdAt: string }
export interface ReportFull { id: number; kind: ReportKind; targetId: string; title: string; note: string | null; createdAt: string; snapshot: any; dataVersions: Record<string, string | null> }

export type RR<T> = { ok: true; data: T } | { ok: false; status: number; message: string }

async function call<T>(url: string, init?: RequestInit): Promise<RR<T>> {
  let res: Response
  try {
    res = await fetch(url, { cache: 'no-store', ...init, headers: { 'Content-Type': 'application/json', ...(init?.headers ?? {}) } })
  } catch {
    return { ok: false, status: 0, message: 'The application server could not be reached.' }
  }
  let body: any = null
  try { body = await res.json() } catch { /* non-JSON */ }
  if (res.ok) return { ok: true, data: body as T }
  return { ok: false, status: res.status, message: String(body?.error ?? `Request failed (${res.status})`) }
}

export const reportsApi = {
  list: () => call<{ reports: ReportListItem[] }>('/api/research-reports'),
  get: (id: number | string) => call<{ report: ReportFull }>(`/api/research-reports/${encodeURIComponent(String(id))}`),
  create: (kind: ReportKind, targetId: string, note?: string) =>
    call<{ report: { id: number; title: string } }>('/api/research-reports', { method: 'POST', body: JSON.stringify({ kind, targetId, note: note || undefined }) }),
  remove: (id: number) => call<{ success: true }>(`/api/research-reports/${id}`, { method: 'DELETE' }),
}

/** CSV with a header row; null/undefined become empty cells (never 0). */
export function toCsv(rows: Array<Record<string, unknown>>): string {
  if (!rows.length) return ''
  const cols = Array.from(new Set(rows.flatMap(r => Object.keys(r))))
  const cell = (v: unknown) => {
    if (v === null || v === undefined) return ''
    const s = typeof v === 'object' ? JSON.stringify(v) : String(v)
    return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s
  }
  return [cols.join(','), ...rows.map(r => cols.map(c => cell(r[c])).join(','))].join('\n') + '\n'
}

export function download(name: string, text: string, type: string) {
  const url = URL.createObjectURL(new Blob([text], { type }))
  const a = document.createElement('a')
  a.href = url; a.download = name; document.body.appendChild(a); a.click(); a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
