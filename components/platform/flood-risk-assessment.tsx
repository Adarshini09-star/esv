/**
 * Flood Risk Assessment (/forecast): states what the model's predicted next 08:00 reading means against the warning and
 * danger levels in force on the issue date, and, separately, where the reading observed at issue time stood. Values
 * come unchanged from the prediction API; lib/flood-assessment.ts decides the category and refuses when one is missing.
 */
import { assess, Category, DISCLAIMER } from '@/lib/flood-assessment'
import type { LevelPrediction } from '@/lib/forecast-api'
import { ExperimentalTag } from './level-evaluation'
import { Section } from './ui'

/** Neutral tones only (the platform uses no alert colours); a heavier border marks a threshold crossed. */
const TONE: Record<Category, string> = {
  below_warning: 'border border-line-strong bg-card-2 text-ink',
  above_warning: 'border-2 border-ink-2 bg-card-2 text-ink',
  above_danger: 'border-[3px] border-ink bg-card-2 text-ink',
}
const m2 = (v: number | null | undefined) => (typeof v === 'number' && Number.isFinite(v) ? `${v.toFixed(2)} m` : null)
const gap = (d: number | null) => d === null ? null : d === 0 ? 'at the threshold' : `${Math.abs(d) < 0.005 ? '< 0.01' : Math.abs(d).toFixed(2)} m ${d > 0 ? 'above' : 'below'}`
const ist = (iso: string) => iso.replace('T', ' ').replace(/:00\+05:30$/, ' IST')

function Row({ k, v, testid }: { k: string; v: React.ReactNode; testid?: string }) {
  return <div data-testid={testid}><dt className="text-[12px] text-ink-2">{k}</dt><dd className="font-semibold text-ink tabular-nums">{v ?? <span className="font-normal text-ink-2">not available</span>}</dd></div>
}

function Disclaimer() {
  return <p className="mt-4 rounded-lg border border-line-strong bg-card-2 px-3 py-2 text-[12.5px] leading-5 text-ink" role="note" data-testid="assessment-disclaimer">{DISCLAIMER}</p>
}

/** `p` is the prediction, or null when there is none; `pending` while the model is being asked. */
export function FloodRiskAssessment({ p, pending, issueDate }: { p: LevelPrediction | null; pending: boolean; issueDate: string }) {
  const danger = p?.danger_level_m ?? null
  const pred = p ? assess(p.prediction.level_m, p.warning_level_m, danger, 'predicted') : null
  const obs = p ? assess(p.issue_level_m, p.warning_level_m, danger, 'observed') : null
  // differences shown whenever both numbers exist (thresholds not contradictory), even when no category is given
  const usable = p !== null && p.warning_level_m !== null && !(danger !== null && danger < p.warning_level_m)
  const vsW = usable ? p.prediction.level_m - (p.warning_level_m as number) : null
  const vsD = usable && danger !== null ? p.prediction.level_m - danger : null

  return (
    <Section title="Flood Risk Assessment" testid="flood-risk-assessment" aside={<ExperimentalTag />}
      sub="What the predicted next 08:00 reading means against the station’s warning and danger levels. A level comparison only: no probability is estimated.">
      {pending ? <p className="text-[13px] text-ink-2" role="status">Waiting for the prediction…</p>
        : !p || !pred ? (
          <div data-testid="assessment-none">
            <p className="font-display text-[18px] font-semibold text-ink">No assessment</p>
            <p className="mt-1 text-[13px] text-ink-2">There is no prediction for {issueDate || 'this date'}, so no assessment is made. The reason is given below.</p>
          </div>
        ) : (
          <>
            {pred.status === 'assessed' ? (
              <div className={`rounded-xl p-4 ${TONE[pred.category]}`} data-testid="assessment-predicted" data-category={pred.category} role="status">
                <p className="text-[12px] font-semibold uppercase tracking-wide">Predicted condition · next 08:00 IST reading</p>
                <p className="mt-1 font-display text-[22px] font-semibold leading-tight">{pred.label}</p>
                <p className="mt-1 text-[14px] leading-6" data-testid="assessment-statement">{pred.statement}</p>
              </div>
            ) : (
              <div className="rounded-xl border border-line-strong bg-card-2 p-4" data-testid="assessment-predicted" data-category="none">
                <p className="text-[12px] font-semibold uppercase tracking-wide text-ink-2">Predicted condition · next 08:00 IST reading</p>
                <p className="mt-1 font-display text-[20px] font-semibold text-ink">No assessment</p>
                <p className="mt-1 text-[13.5px] leading-6 text-ink" data-testid="assessment-reason">{pred.reason}</p>
              </div>
            )}

            <dl className="mt-4 grid gap-x-6 gap-y-3 text-[14px] sm:grid-cols-2 lg:grid-cols-4" data-testid="assessment-values">
              <Row k="Assessment category" v={pred.status === 'assessed' ? pred.label : 'Not assessed'} testid="assessment-category" />
              <Row k="Predicted river level" v={m2(p.prediction.level_m)} testid="assessment-level" />
              <Row k="Warning threshold" v={m2(p.warning_level_m)} testid="assessment-warning" />
              <Row k="Danger threshold" v={m2(danger)} testid="assessment-danger" />
              <Row k="Predicted vs warning" v={gap(vsW)} testid="assessment-vs-warning" />
              <Row k="Predicted vs danger" v={gap(vsD)} testid="assessment-vs-danger" />
              <Row k="Prediction for" v={ist(p.prediction.target_time)} testid="assessment-target" />
              <Row k="Issued" v={ist(p.issue_time)} testid="assessment-issued" />
            </dl>

            <div className="mt-4 rounded-xl border border-line bg-card-2 p-4" data-testid="assessment-observed" data-category={obs?.status === 'assessed' ? obs.category : 'none'}>
              <p className="text-[12px] font-semibold uppercase tracking-wide text-ink-2">Observed condition · reading at issue time ({ist(p.issue_time)})</p>
              <p className="mt-1 text-[14px] leading-6 text-ink">
                Recorded river level: <span className="font-semibold tabular-nums">{m2(p.issue_level_m) ?? 'not available'}</span>.{' '}
                {obs?.status !== 'assessed' ? (p.warning_level_m !== null && obs ? <span data-testid="assessment-observed-statement">{obs.reason}</span> : null)
                  : obs.category === 'below_warning' ? 'Below the warning threshold at issue time.'
                  : <span className="font-semibold" data-testid="assessment-observed-statement">{obs.statement}</span>}
              </p>
              <p className="mt-1 text-[12.5px] text-ink-2">This is a recorded CWC reading, not a prediction. The assessment above is about the next morning’s reading.</p>
            </div>
            <p className="mt-2 text-[12px] text-ink-2">Thresholds: the CWC warning and danger levels in force on the issue date. The prediction is one scheduled 08:00 reading, not the day’s highest level.</p>
          </>
        )}
      <Disclaimer />
    </Section>
  )
}
