export const metadata = { title: 'Archive · TerraSense', robots: { index: false } }

/**
 * Archive index (Stage 8). The Phase 0 interface study is kept unchanged in function but isolated from the platform:
 * it is linked only from here and from the labelled archive section on /about.
 */
export default function ArchivePage() {
  const link = 'font-semibold text-ink underline underline-offset-2 focus-visible:rounded focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink'
  return (
    <main className="min-h-screen bg-page px-5 py-10">
      <div className="mx-auto max-w-[760px] space-y-5">
        <p className="text-[13px] text-ink-2"><a href="/" className={link}>Back to the TerraSense platform</a></p>
        <h1 className="font-display text-[28px] font-semibold text-ink" data-testid="archive-title">Archive: Phase 0 interface study</h1>
        <div role="note" className="rounded-2xl border-2 border-demo-ink/40 bg-demo-bg px-5 py-4 text-[14px] leading-6 text-demo-ink" data-testid="archive-notice">
          <strong>Fictional sites and simulated values.</strong> These pages are an earlier design study kept for the project record. They are not connected to
          the historical INDOFLOODS data, the model behind them was trained on synthetic data, and nothing here is an observation, a warning, an alert or a forecast.
        </div>
        <ul className="space-y-3">
          <li className="rounded-2xl border border-line bg-card p-4">
            <a href="/legacy/demo" className={link} data-testid="archive-demo-link">Phase 0 demo (fictional sites, simulated readings)</a>
            <p className="mt-1 text-[13px] text-ink-2">Open to everyone. Includes the simulated rule-based alerts and scenario views of the interface study.</p>
          </li>
          <li className="rounded-2xl border border-line bg-card p-4">
            <a href="/legacy/dashboard" className={link} data-testid="archive-dashboard-link">Phase 0 dashboard shell (sign-in; no data source connected)</a>
            <p className="mt-1 text-[13px] text-ink-2">The dashboard layout without any data source. Its situation reports are separate from the platform&apos;s research reports.</p>
          </li>
        </ul>
      </div>
    </main>
  )
}
