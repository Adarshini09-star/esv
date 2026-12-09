'use client'

/**
 * Public overview (/). Every number comes from GET /research/overview, which is built from the same included-event
 * frame (classification v4 exclusions, derived severity) as the station pages and reconciles with them in tests.
 */
import { useEffect, useState } from 'react'
import { ArrowRight } from 'lucide-react'
import { research, Overview } from '@/lib/research-api'
import { Disclaimer } from '@/components/research/research-shared'
import { PlatformShell, PRODUCT_TAGLINE, focusRing } from './shell'
import { RateHistogram, SevereStack } from './charts'
import { StationMap } from './station-map'
import { ReadingCoverage } from './station-levels'
import { countCols, DataTable, Figure, fmt, LoadState, pct, Section, TableDisclosure } from './ui'

const TYPE_LABEL: Record<string, string> = { river: 'River', reservoir: 'Reservoir', barrage: 'Barrage / weir', unknown: 'Unconfirmed type' }
const BASIS_LABEL: Record<string, string> = { station: 'Own historical rate (3 or more included events)', national_average: 'National average applies (fewer than 3 included events)', not_applicable: 'Reservoir: rate not applicable', unavailable_no_danger_level: 'No danger level published: rate not available' }

const MODULES = [
  { href: '/stations', title: 'Station explorer', text: 'Search and filter 155 gauging stations; see each station’s historical severe-flood rate, thresholds, classification and event history.' },
  { href: '/analytics', title: 'Historical analytics', text: 'Duration, peak level against the danger level, seasonality, rainfall context and side-by-side station comparison.' },
  { href: '/replay', title: 'Flood replay', text: 'Step through one recorded flood, reading by reading, with rainfall and warning levels.' },
  { href: '/forecast', title: 'River-level prediction (experimental)', text: 'What the 24-hour model would have predicted on a past date, beside what was recorded.' },
  { href: '/model', title: 'Model insights', text: 'The frozen research model’s experimental estimates for eligible past events, in-sample and held-out, with its limitations.' },
  { href: '/reports', title: 'Reports', text: 'Save station and event snapshots to your account, then print or export them. Browsing needs no account.' },
]

export function OverviewView() {
  const [o, setO] = useState<Overview | null>(null)
  const [error, setError] = useState<string | null>(null)
  useEffect(() => { research<Overview>('overview').then(r => (r.ok ? setO(r.data) : setError(r.message))) }, [])

  return (
    <PlatformShell current="overview">
      <section className="pt-2" data-testid="overview-hero">
        <h1 className="font-display text-[30px] font-semibold leading-tight text-ink sm:text-[34px]">{PRODUCT_TAGLINE}</h1>
        <p className="mt-2 max-w-[72ch] text-[15px] leading-7 text-ink-2" data-testid="product-description">
          An interactive platform for analysing historical flood events, station-level severity patterns and rainfall characteristics across India.
        </p>
      </section>
      <Disclaimer />
      {!o ? <LoadState error={error} label="Loading the historical record…" /> : (
        <>
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-5" data-testid="overview-figures">
            <Figure label="Gauging stations" value={fmt(o.totals.stations)} prov="metadata" testid="fig-stations"
              sub={`${o.totals.states} states · ${o.totals.basins} basins · ${o.totals.rivers} rivers`} />
            <Figure label="Recorded flood events" value={fmt(o.totals.events_recorded)} prov="observed" testid="fig-events"
              sub={`Warning level crossed, ${o.totals.first_event.slice(0, 4)}–${o.totals.last_event.slice(0, 4)} (INDOFLOODS)`} />
            <Figure label="Reached the danger level" value={fmt(o.totals.severe_events)} prov="derived" testid="fig-severe"
              sub={`of ${fmt(o.totals.events_included)} included events; ${fmt(o.totals.events_excluded)} excluded by data-quality review, ${fmt(o.totals.events_without_danger_level)} without a danger level`} />
            <Figure label="National average severe-flood rate" value={pct(o.national_average.rate)} prov="derived" testid="fig-national"
              sub={`${fmt(o.national_average.severe_events)} of ${fmt(o.national_average.events)} included events at ${o.national_average.stations} stations`} />
            <Figure label="Past events with an experimental estimate" value={fmt(o.experimental_model.eligible_events)} prov="experimental" testid="fig-eligible"
              sub={`${fmt(o.experimental_model.in_sample_events)} in-sample, ${fmt(o.experimental_model.held_out_events)} held-out (2016–2020); river stations only`} />
          </div>
          <p className="text-[12.5px] text-ink-2" data-testid="overview-definition">{o.definition} Every rate here is conditional on the warning level already having been reached.</p>

          <div className="grid gap-5 xl:grid-cols-[1.15fr_1fr]">
            <Section title="Where the stations are" testid="overview-map" sub="Station type by marker shape. Select a station in the station explorer for its record.">
              <StationMap stations={o.stations} onSelect={g => window.location.assign(`/stations?station=${g}`)} />
              <TableDisclosure label="Show stations by type as a table">
                <DataTable cols={[{ key: 't', label: 'Station type' }, { key: 'n', label: 'Stations', num: true }]}
                  rows={Object.entries(o.station_types).map(([t, n]) => ({ t: TYPE_LABEL[t] ?? t, n }))} caption="Stations by type" />
              </TableDisclosure>
            </Section>
            <div className="space-y-5">
              <Section title="Historical severe-flood rate across stations" testid="overview-rate-distribution" sub={o.station_rate_distribution.note}>
                <RateHistogram bins={o.station_rate_distribution.bins} />
                <TableDisclosure>
                  <DataTable cols={[{ key: 'band', label: 'Rate band' }, { key: 'stations', label: 'Stations', num: true }]}
                    rows={o.station_rate_distribution.bins.map(b => ({ band: `${Math.round(b.from * 100)}–${Math.round(b.to * 100)}%`, stations: b.stations }))} caption="Stations per rate band" />
                </TableDisclosure>
              </Section>
              <Section title="How each station's rate is determined" testid="overview-basis">
                <DataTable cols={[{ key: 'b', label: 'Basis' }, { key: 'n', label: 'Stations', num: true }]}
                  rows={Object.entries(o.rate_basis_counts).map(([b, n]) => ({ b: BASIS_LABEL[b] ?? b, n }))} caption="Rate basis" />
              </Section>
            </div>
          </div>

          <div className="grid gap-5 xl:grid-cols-2">
            <Section title="Season: included events by start month" testid="overview-seasonality" sub="Most recorded floods begin in the south-west monsoon months.">
              <SevereStack data={o.by_month} xKey="month" testid="chart-by-month" />
              <TableDisclosure><DataTable cols={[{ key: 'month', label: 'Month' }, ...countCols]} rows={o.by_month} caption="Included events by month" /></TableDisclosure>
            </Section>
            <Section title="Decades: included events by start decade" testid="overview-decades" sub="Counts reflect how many gauges were reporting, not only how often floods occurred.">
              <SevereStack data={o.by_decade} xKey="decade" testid="chart-by-decade" />
              <TableDisclosure><DataTable cols={[{ key: 'decade', label: 'Decade' }, ...countCols]} rows={o.by_decade} caption="Included events by decade" /></TableDisclosure>
            </Section>
          </div>

          <Section title="By state" testid="overview-states" sub="Pooled across the state's stations; stations differ in record length and thresholds, so compare with care.">
            <DataTable cols={[{ key: 'state', label: 'State' }, ...countCols]} rows={o.by_state} caption="Included events by state" maxH="max-h-[24rem]" />
          </Section>
        </>
      )}

      <ReadingCoverage />

      <nav aria-label="Platform modules" className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3" data-testid="overview-modules">
        {MODULES.map(m => (
          <a key={m.href} href={m.href} className={`group rounded-2xl border border-line bg-card p-4 hover:border-ink-2 ${focusRing}`}>
            <span className="flex items-center justify-between font-display text-[16px] font-semibold text-ink">{m.title}<ArrowRight size={16} aria-hidden className="text-ink-2 group-hover:text-ink" /></span>
            <span className="mt-1 block text-[13px] leading-5 text-ink-2">{m.text}</span>
          </a>
        ))}
      </nav>
    </PlatformShell>
  )
}
