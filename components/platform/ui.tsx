'use client'

/** Small shared pieces for platform pages: figures with provenance, data tables (text alternative for charts), states. */
import { focusRing } from './shell'

export const pct = (v: number | null | undefined, d = 1) => (v === null || v === undefined ? null : `${(v * 100).toFixed(d)}%`)
export const fmt = (v: number | null | undefined, d = 0) => (v === null || v === undefined ? null : v.toLocaleString('en-IN', { maximumFractionDigits: d, minimumFractionDigits: d }))

export function NA({ text = 'Not available' }: { text?: string }) {
  return <span className="italic text-ink-2" data-missing="true">{text}</span>
}

export type Provenance = 'observed' | 'derived' | 'experimental' | 'metadata'
const PROV: Record<Provenance, string> = { observed: 'Historical observation', derived: 'Derived from records', experimental: 'Experimental model estimate', metadata: 'Station metadata' }

export function Figure({ label, value, sub, prov, testid }: { label: string; value: React.ReactNode; sub?: React.ReactNode; prov: Provenance; testid?: string }) {
  return (
    <div className={`rounded-2xl border bg-card p-4 ${prov === 'experimental' ? 'border-dashed border-ink-2' : 'border-line'}`} data-testid={testid} data-prov={prov}>
      <p className="text-[12.5px] font-semibold text-ink-2">{label}</p>
      <p className="mt-1 font-display text-[28px] font-semibold leading-tight text-ink tabular-nums">{value}</p>
      {sub && <p className="mt-1 text-[12.5px] leading-5 text-ink-2">{sub}</p>}
      <p className="mt-2 text-[11.5px] text-ink-2"><span className="rounded-md border border-line px-1.5 py-0.5">{PROV[prov]}</span></p>
    </div>
  )
}

export function Section({ title, children, testid, aside, id, sub }: { title: string; children: React.ReactNode; testid?: string; aside?: React.ReactNode; id?: string; sub?: React.ReactNode }) {
  return (
    <section className="rounded-2xl border border-line bg-card p-5" data-testid={testid} id={id} aria-labelledby={id ? `${id}-h` : undefined}>
      <header className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
        <div>
          <h2 id={id ? `${id}-h` : undefined} className="font-display text-[17px] font-semibold text-ink">{title}</h2>
          {sub && <p className="mt-0.5 max-w-[80ch] text-[12.5px] leading-5 text-ink-2">{sub}</p>}
        </div>
        {aside}
      </header>
      {children}
    </section>
  )
}

/** Data table; used as the text alternative of every chart (inside a disclosure) and for small tabular views. */
export function DataTable({ cols, rows, caption, testid, maxH }: { cols: Array<{ key: string; label: string; num?: boolean; render?: (r: any) => React.ReactNode }>; rows: any[]; caption?: string; testid?: string; maxH?: string }) {
  return (
    // a height-limited table scrolls, so it is a focusable, labelled region (keyboard users can scroll it)
    <div className={`overflow-auto rounded-xl border border-line ${maxH ?? ''} ${maxH ? 'focus-visible:outline focus-visible:outline-2 focus-visible:outline-ink' : ''}`} data-testid={testid}
      {...(maxH ? { tabIndex: 0, role: 'region', 'aria-label': caption ?? 'Scrollable table' } : {})}>
      <table className="w-full text-left text-[13px]">
        {caption && <caption className="sr-only">{caption}</caption>}
        <thead className="sticky top-0 bg-card-2 text-ink-2">
          <tr>{cols.map(c => <th key={c.key} scope="col" className={`px-3 py-2 font-semibold ${c.num ? 'text-right' : ''}`}>{c.label}</th>)}</tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i} className="border-t border-line/70">
              {cols.map(c => {
                const v = c.render ? c.render(r) : r[c.key]
                return <td key={c.key} className={`px-3 py-1.5 text-ink ${c.num ? 'text-right tabular-nums' : ''}`}>{v === null || v === undefined ? <NA /> : v}</td>
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export function TableDisclosure({ children, label = 'Show the numbers as a table' }: { children: React.ReactNode; label?: string }) {
  return (
    <details className="mt-2 text-[13px]">
      <summary className={`cursor-pointer font-semibold text-ink-2 underline underline-offset-2 hover:text-ink ${focusRing}`}>{label}</summary>
      <div className="mt-2">{children}</div>
    </details>
  )
}

export function LoadState({ error, label = 'Loading…' }: { error: string | null; label?: string }) {
  if (error) return <p role="alert" className="rounded-xl border border-ink/60 bg-card px-4 py-3 text-[13.5px] text-ink" data-testid="load-error">Research data could not be loaded: {error}. No values are shown.</p>
  return <p className="rounded-xl border border-line bg-card px-4 py-3 text-[13.5px] text-ink-2" role="status">{label}</p>
}

export const countCols = [
  { key: 'included_events', label: 'Included events', num: true },
  { key: 'severe_events', label: 'Reached danger level', num: true },
  { key: 'severe_share', label: 'Share severe', num: true, render: (r: any) => pct(r.severe_share) },
]
