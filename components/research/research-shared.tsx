/**
 * Pieces shared by the platform pages (station explorer, model insights, about), so the disclaimer, sources and the full
 * limitation text each exist in one place only. The limitation statements are unchanged from Stage 6/7; values come from
 * /research/meta (presentation config v1.2 and the frozen model's metadata). Neutral styling only.
 */
import { BookOpen, Info } from 'lucide-react'
import type { ResearchMeta } from '@/lib/research-api'

export const LIMITATIONS_HREF = '/model#limitations'

/** Concise on-screen disclaimer (Stage 8 wording). The full statement from presentation config v1.2 is on the Model insights and About pages. */
export const RESEARCH_DISCLAIMER =
  'TerraSense analyses published historical flood records and shows experimental statistical estimates for past events. ' +
  'It is not an operational flood-warning system and does not provide live flood monitoring, alerts or flood forecasts.'

export const linkClass = 'underline underline-offset-2 hover:text-ink focus-visible:rounded focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink'

export function Card({ title, children, testid, aside, id }: { title: string; children: React.ReactNode; testid?: string; aside?: React.ReactNode; id?: string }) {
  return (
    <section className="rounded-2xl border border-line bg-card p-5" data-testid={testid} id={id}>
      <header className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="font-display text-[17px] font-semibold text-ink">{title}</h2>
        {aside}
      </header>
      {children}
    </section>
  )
}

export function Disclaimer() {
  return (
    <div role="note" className="rounded-2xl border border-ink/40 bg-card px-5 py-3 text-[13.5px] leading-6 text-ink" data-testid="disclaimer">
      <p className="flex items-start gap-2">
        <Info size={17} className="mt-[3px] shrink-0" aria-hidden />
        <span>{RESEARCH_DISCLAIMER}</span>
      </p>
    </div>
  )
}

export function ResearchSources({ meta }: { meta: ResearchMeta | null }) {
  return (
    <section id="sources" className="rounded-2xl border border-line bg-card p-5 text-[13px] leading-6 text-ink-2" data-testid="sources">
      <p className="mb-1 flex items-center gap-2 font-display text-[16px] font-semibold text-ink"><BookOpen size={16} aria-hidden />Sources</p>
      <p>Flood events, thresholds and published flood types: INDOFLOODS (Kuntla &amp; Saharia 2025, IIT Delhi; academic use). Gauge inventory: CWC via INDOFLOODS.</p>
      <p>Rainfall: {meta?.config.rainfall.source ?? 'EM-Earth via INDOFLOODS'}. Data-quality review: TerraSense classification v4. Station types: station metadata v2.</p>
      <p>Model: {meta?.model ? `frozen logistic regression (${meta.model.frozen_key}); ${meta.model.identity_check}.` : 'loading'}</p>
    </section>
  )
}

function Group({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="border-t border-line/70 pt-3 first:border-t-0 first:pt-0">
      <h3 className="mb-1.5 text-[14px] font-semibold text-ink">{title}</h3>
      <ul className="list-disc space-y-1.5 pl-5 text-[13.5px] leading-6 text-ink">{children}</ul>
    </div>
  )
}

/** The complete model-limitations text (moved from the station page; statements unchanged), grouped by topic. */
export function ModelLimitations({ meta }: { meta: ResearchMeta }) {
  const c = meta.config
  return (
    <Card title={c.labels.limitations} testid="limitations" id="limitations">
      <div className="space-y-4">
        <Group title="The model">
          <li>{c.model_text.what}</li>
          <li>{c.model_text.association} {c.model_text.conditional}</li>
          <li>The reconstruction matched all saved Stage 3 predictions exactly. That verifies it is the same model, not that it can forecast live floods.</li>
        </Group>
        <Group title="Training population and where estimates are shown">
          <li>Trained on {meta.model?.n_train} events before 2016: {meta.model?.training_population.river} at river stations and {meta.model?.training_population.unknown_type} at stations of unconfirmed type. Probabilities are shown only for river stations with at least {c.eligibility.min_earlier_events} earlier events.</li>
        </Group>
        <Group title="Performance and in-sample estimates">
          <li>Its advantage over the station's historical rate alone was small and not statistically certain on held-out years. Events before 2016 (back to 1965) were used to fit it, so estimates for those events are in-sample.</li>
        </Group>
        <Group title="What it does not do">
          <li>No alert threshold is applied and no event is declared a flood by the model. It makes no 24-, 48- or 72-hour forecast.</li>
        </Group>
        <Group title="Rainfall data">
          <li>{c.rainfall.timing_caveat}</li>
          <li>Rainfall is {c.rainfall.availability}; it is not available in real time.</li>
        </Group>
      </div>
    </Card>
  )
}
