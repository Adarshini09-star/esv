'use client'

/** About & sources (/about): what the platform is and is not, sources, data versions and hashes, and the labelled archive. */
import { useEffect, useState } from 'react'
import { research, ResearchMeta } from '@/lib/research-api'
import { Card, Disclaimer, ResearchSources } from '@/components/research/research-shared'
import { TutorialVideo } from './tutorial-video'
import { PlatformShell, PRODUCT_NAME, PRODUCT_TAGLINE, focusRing } from './shell'
import { DataTable, LoadState, Section } from './ui'

export function AboutView() {
  const [meta, setMeta] = useState<ResearchMeta | null>(null)
  const [error, setError] = useState<string | null>(null)
  useEffect(() => { research<ResearchMeta>('meta').then(r => (r.ok ? setMeta(r.data) : setError(r.message))) }, [])
  return (
    <PlatformShell current="about" wide={false}>
      <div>
        <h1 className="font-display text-[26px] font-semibold text-ink">About {PRODUCT_NAME}</h1>
        <p className="mt-1 text-[15px] leading-7 text-ink-2">{PRODUCT_TAGLINE}. An interactive platform for analysing historical flood events, station-level severity patterns and rainfall characteristics across India.</p>
      </div>
      <Disclaimer />
      <Section title="What the platform shows" testid="about-scope">
        <ul className="list-disc space-y-1.5 pl-5 text-[14px] leading-6 text-ink">
          <li><b>Historical observations</b>: published INDOFLOODS flood events (1965–2020), gauge thresholds and station metadata.</li>
          <li><b>River-level readings</b>: Central Water Commission manual gauge readings for 137 stations, and daily IPED catchment rainfall for all 155 catchments (1991–2023).</li>
          <li><b>Flood event replay</b>: any recorded flood, reading by reading, with rainfall and warning levels. Recorded values only; gaps stay visible.</li>
          <li><b>Values derived from records</b>: each station&apos;s historical severe-flood rate and the national average, conditional on the warning level already having been reached.</li>
          <li><b>Experimental estimates</b>: a frozen research model&apos;s estimate for eligible past events at river stations, always labelled in-sample or held-out.</li>
          <li><b>Station weather</b>: current conditions, recent rainfall and a short weather forecast for each gauge&apos;s coordinates, retrieved from Open-Meteo (weather-model data, CC BY 4.0). It is shown for context only: it is not a river-level reading and is not used by any TerraSense model.</li>
          <li><b>24-hour river-level predictions</b> (experimental): for a past date, the model&apos;s prediction for the next 08:00 reading, shown beside simple baselines and the level actually recorded.</li>
        </ul>
      </Section>
      <Section title="Video tour" testid="about-tutorial"><TutorialVideo /></Section>
      {!meta ? <LoadState error={error} label="Loading data versions…" /> : (
        <>
          <Section title="Data versions in use" testid="about-versions" sub="SHA-256 hashes let anyone confirm the exact files behind every value.">
            <DataTable cols={[{ key: 'k', label: 'Item' }, { key: 'v', label: 'Version or SHA-256' }]} rows={[
              { k: 'Flood events (events.csv)', v: meta.data_files?.['events.csv']?.sha256 ?? null },
              { k: 'Stations (stations.csv)', v: meta.data_files?.['stations.csv']?.sha256 ?? null },
              { k: 'Frozen model', v: meta.data_files?.['model/lr_setC_frozen.joblib']?.sha256 ?? null },
              { k: 'Event data-quality classification', v: 'v4 (approved 2026-11-28)' },
              { k: 'Station metadata', v: 'v2 (approved 2026-11-27)' },
              { k: 'Presentation configuration', v: `${meta.config.version} (wording approved 2026-11-29)` },
            ].map(r => ({ ...r, v: r.v === null ? null : <span className="break-all font-mono text-[12px]">{r.v}</span> }))} />
          </Section>
          <Card title="Full disclaimer" testid="full-disclaimer"><p className="text-[13.5px] leading-6 text-ink">{meta.config.disclaimer}</p></Card>
        </>
      )}
      <ResearchSources meta={meta} />
      <Section title="Methodology" testid="about-methodology">
        <p className="text-[14px] leading-6 text-ink-2">The complete model methodology, eligibility conditions and limitations are on <a href="/model#limitations-section" className={`underline underline-offset-2 ${focusRing}`}>Model insights</a>. Data-quality decisions and provenance are documented in the project&apos;s research documentation (docs/research).</p>
      </Section>
      <section className="rounded-2xl border border-dashed border-line-strong p-5" aria-labelledby="archive-h" data-testid="about-archive">
        <h2 id="archive-h" className="font-display text-[16px] font-semibold text-ink">Archive: earlier interface study</h2>
        <p className="mt-1 text-[13.5px] leading-6 text-ink-2">
          Before the historical platform, the project built an interface study using fictional sites and simulated values. It is kept, unchanged in function,
          for the project record. It is not connected to the historical data and is not part of the platform.
        </p>
        <p className="mt-2"><a href="/legacy" className={`text-[13.5px] font-semibold text-ink underline underline-offset-2 ${focusRing}`} data-testid="archive-link">Open the archive (fictional data)</a></p>
      </section>
    </PlatformShell>
  )
}
