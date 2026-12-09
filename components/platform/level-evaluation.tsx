'use client'

/**
 * The 24-hour river-level model's identity, experimental status and headline held-out test figures, always beside the
 * "no change" baseline. The full metrics, their explanation and the model's limitations are in
 * docs/MODEL_LIMITATIONS_AND_PRESENTATION_GUIDE.md and docs/forecast/LEVEL_MODEL.md.
 */
import type { ModelStatus } from '@/lib/forecast-api'
import { Section, fmt, pct } from './ui'

export function ExperimentalTag() {
  return <span className="inline-flex rounded-md border border-dashed border-ink-2 px-2 py-0.5 text-[12px] font-semibold text-ink-2" data-testid="experimental-tag">Experimental</span>
}

export function LevelModelSummary({ model, link = true }: { model: ModelStatus | undefined; link?: boolean }) {
  const e = model?.evaluation
  if (!e) return null
  const all = e.groups[0]
  const tiles = [
    { k: 'Average error (MAE)', v: `${fmt(all.mae, 3)} m` },
    { k: 'Assuming no change', v: `${fmt(all.mae_persistence, 3)} m` },
    { k: 'Improvement', v: pct(all.skill) },
    { k: 'Stations improved', v: `${e.stations.better_than_persistence} of ${e.stations.eligible_100_samples}` },
  ]
  return (
    <Section title="24-hour river-level model" testid="level-summary" aside={<ExperimentalTag />}
      sub={`Version ${e.model_version} · XGBoost · tested once on 2016–2020 (${fmt(all.n)} readings), years it never saw.`}>
      <dl className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {tiles.map(t => (
          <div key={t.k} className="rounded-xl border border-line p-3">
            <dt className="text-[12.5px] text-ink-2">{t.k}</dt>
            <dd className="mt-1 font-display text-[22px] font-semibold text-ink tabular-nums">{t.v}</dd>
          </div>
        ))}
      </dl>
      <p className="mt-3 text-[13px] text-ink-2">
        Predicts the river level at the next 08:00 IST reading for past dates. RMSE {fmt(all.rmse, 2)} m.
        {link && <>{' '}<a href="/forecast" className="font-semibold text-ink underline underline-offset-2">Try it on a past date</a></>}
      </p>
    </Section>
  )
}
