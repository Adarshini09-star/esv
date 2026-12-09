/**
 * Shown wherever the legacy Phase 0 interface used to display the synthetic Random Forest's score.
 * The model is quarantined (backend/legacy/quarantine.py): it returns no number, and nothing replaces it.
 */
export function QuarantinedModel({ className = '' }: { className?: string }) {
  return (
    <div data-testid="legacy-model-quarantined" className={`rounded-xl border border-line-strong bg-card-2 p-3 text-[13px] leading-5 text-ink ${className}`}>
      <p className="font-semibold">Synthetic model quarantined</p>
      <p className="mt-0.5 text-ink-2">
        This model was trained on generated data, not real floods, so it no longer produces a score. Flood figures on these pages use the rule-based index only.
        TerraSense has not trained any model that predicts floods ahead of time.
      </p>
    </div>
  )
}
