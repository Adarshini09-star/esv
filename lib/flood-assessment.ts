/**
 * Flood-risk assessment statement for the /forecast page: compares one river level (the model's predicted next 08:00
 * reading, or the reading observed at issue time) with the warning and danger levels in force on the issue date.
 *
 * It only compares numbers the API returned. It never changes them, never estimates a probability, and gives no
 * category when a value it needs is missing: a level below the warning level needs the warning level; a level at or
 * above it also needs the danger level, to tell a flood condition from a severe one. Kept free of imports so it can be
 * unit-tested with plain Node (tests/frontend/flood-assessment.test.mjs).
 */

export type Category = 'below_warning' | 'above_warning' | 'above_danger'
export type Subject = 'predicted' | 'observed'

export type Assessment =
  | {
      status: 'assessed'; category: Category; label: string; statement: string
      level_m: number; warning_m: number; danger_m: number | null
      /** level − threshold, in metres: positive means above. danger is null only when it was not needed (below warning). */
      vs_warning_m: number; vs_danger_m: number | null
    }
  | { status: 'unavailable'; reason: string }

export const DISCLAIMER = 'Experimental model assessment based on historical data. This is not a confirmed flood event or an operational flood warning.'

export const LABEL: Record<Category, string> = {
  below_warning: 'No warning-level exceedance',
  above_warning: 'Potential flood condition',
  above_danger: 'Potential severe flood condition',
}

const finite = (v: number | null | undefined): v is number => typeof v === 'number' && Number.isFinite(v)

/** "0.47 m above the warning threshold"; a difference that rounds to 0.00 m is never shown as "0.00 m". */
export function describeGap(diff: number, threshold: 'warning' | 'danger'): string {
  if (diff === 0) return `exactly at the ${threshold} threshold`
  const size = Math.abs(diff) < 0.005 ? 'less than 0.01 m' : `${Math.abs(diff).toFixed(2)} m`
  return `${size} ${diff > 0 ? 'above' : 'below'} the ${threshold} threshold`
}

export function assess(level: number | null | undefined, warning: number | null | undefined, danger: number | null | undefined, subject: Subject): Assessment {
  const what = subject === 'predicted' ? 'predicted river level' : 'river level observed at issue time'
  if (!finite(level)) return { status: 'unavailable', reason: subject === 'predicted' ? 'There is no prediction for this date, so no assessment is made.' : 'No reading was observed at issue time.' }
  if (!finite(warning)) return { status: 'unavailable', reason: 'No warning level can be compared with this gauge’s readings on this date, so no assessment is made.' }
  if (finite(danger) && danger < warning) return { status: 'unavailable', reason: 'The published danger level is below the warning level, so the thresholds cannot be used for an assessment.' }

  const vsW = level - warning
  const vsD = finite(danger) ? level - danger : null
  const base = { status: 'assessed' as const, level_m: level, warning_m: warning, danger_m: finite(danger) ? danger : null, vs_warning_m: vsW, vs_danger_m: vsD }

  if (vsW < 0) {
    const detail = `The ${what} is ${describeGap(vsW, 'warning')}${vsD === null ? '' : ` and ${describeGap(vsD, 'danger')}`}.`
    const statement = subject === 'predicted' ? `No warning-level exceedance indicated by this prediction. ${detail}` : `Below the warning threshold. ${detail}`
    return { ...base, category: 'below_warning', label: LABEL.below_warning, statement }
  }
  if (vsD === null) return { status: 'unavailable', reason: `The ${what} is ${describeGap(vsW, 'warning')}, but no danger level is available for this date, so its severity is not assessed.` }
  if (vsD < 0) {
    const lead = subject === 'predicted' ? 'Potential flood condition — the predicted river level is' : 'Observed at or above the warning threshold — the river level observed at issue time was'
    return { ...base, category: 'above_warning', label: LABEL.above_warning, statement: `${lead} ${describeGap(vsW, 'warning')} and ${describeGap(vsD, 'danger')}.` }
  }
  const lead = subject === 'predicted' ? 'Potential severe flood condition — the predicted river level is' : 'Observed at or above the danger threshold — the river level observed at issue time was'
  return { ...base, category: 'above_danger', label: LABEL.above_danger, statement: `${lead} ${describeGap(vsD, 'danger')} (${describeGap(vsW, 'warning')}).` }
}

