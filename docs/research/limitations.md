# Limitations (integrated application)

## Scientific (unchanged from Stage 6)

1. **Historical and conditional.** Every rate and probability describes recorded events that had **already crossed the warning level**. Nothing estimates whether a flood will happen.
2. **The model is experimental, and mostly station history.**
   - Its probability correlates 0.88 with the station's historical rate.
   - Its advantage over that rate on held-out years was small and uncertain (PR-AUC 0.543 against 0.487; Δ +0.057, 95% CI −0.011 to +0.121).
   - No threshold is applied.
3. **Most probabilities are in-sample.** 3,346 of the 3,665 events with a probability (those before 2016) were used to fit the model; the panel says so. The 319 events from 2016–2020 are held-out years already used once for evaluation.
4. **Rainfall timing.** The rainfall accumulation window may include rainfall after the warning-level crossing, because INDOFLOODS records the event start date, not the exact warning-crossing time. These are not confirmed rainfall-before-warning measurements.
5. **Association, not cause.** The rain-3-to-6-days-earlier association is not physical, and `rain_zero_T1d` is uninformative and never shown.
6. **Training versus display population.** Trained on 3,595 river and 137 unknown-type events; displayed only for river stations with at least 3 earlier events.
7. **Station rates have no interval.** 41 stations remain `unknown`. Indirasagar and Mahi stay in category 4 because physical impossibility is not established.
8. **Danger levels are administrative thresholds.** The national average pools different basins and is always labelled.

## Operational

9. **No live data or real-time rainfall** (EM-Earth ends in 2019; IPED is retrospective), no warning-crossing timestamps, no lead time, no alerts. Using the model for current conditions would need real-time inputs with documented accumulation periods and re-validation on unused data.

## Legacy Phase 0 Demo

10. **Kept as a secondary feature.** Its original rule-based alerts, severity pills and status colours remain, under the "Legacy Phase 0 Demo" branding, a prominent disclaimer and "Simulated…" labels. Its synthetic current-conditions model is unrelated to the research model; any numerical coincidence (for example 33.6% in the demo against the 33.6% national research average) is accidental.

## Integration-specific

11. **The target had no changes after `aa899d7`.** The integration therefore merged without conflicts. If a newer version exists outside this chat (for example in a teammate's GitHub repository, which was not linked to this session), it would need its own reconciliation against this branch.
12. **The provenance scripts in `research/scripts/` read the original Stage 2–5R output folders by absolute path.** They document how the artifacts were built. The application does not need them at runtime; its data is in `backend/research/data/` with hashes.
13. **`data_integrity_check.py` needs the extracted Stage 6 source** (path argument) to compare calculations, and the Stage 5 model path for the model comparison.
14. **Two test cases use fixtures only.** Real data has no "new station" and no missing EM-Earth value among scored events.
15. **Integration-test rate limit.** The acknowledgement tests hit the sign-up rate limit if run straight after the reports tests; run them separately.
16. **Not committed.** The integration branch `stage7-integration` is uncommitted, per instructions, until results are reviewed.
