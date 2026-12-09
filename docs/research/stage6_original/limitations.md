# Limitations (final)

## Scientific

1. **Historical and conditional.** Every rate and probability describes recorded events that had **already crossed the warning level**. Nothing here estimates whether a flood will happen.
2. **The model is experimental, and mostly station history.**
   - Its probability correlates 0.88 with the station's historical rate.
   - Its advantage over that rate on held-out years was small and uncertain (PR-AUC 0.543 against 0.487; Δ +0.057, 95% CI −0.011 to +0.121).
   - No alert threshold was stable across development years, and none is applied.
3. **Most displayed probabilities are in-sample.** Of the 3,665 events with a probability, 3,346 (before 2016) were used to fit the model, and the panel states this prominently. The 319 events from 2016–2020 are labelled as held-out years already used once for evaluation.
4. **Rainfall timing.** The rainfall accumulation window may include rainfall after the warning-level crossing, because INDOFLOODS records the event start date, not the exact warning-crossing time. These are not confirmed rainfall-before-warning measurements. The model's only positive rain signal is in the 1-day window.
5. **Association, not cause.** The explanation bars show statistical associations. The negative association with rain 3–6 days earlier is not physical.
6. **`rain_zero_T1d` is uninformative.** It was active in only 6 training events. It is never shown, and is folded into the 1-day rainfall group.
7. **Training versus display population.** The model was trained on 3,595 river and 137 unknown-type events. It is shown only for river stations with at least 3 earlier events; its behaviour elsewhere is untested and not displayed.
8. **The station rate has no interval.** A rate from 3–10 events is shown with its denominator, but without an uncertainty interval.
9. **Station types.** 41 stations remain `unknown`.
   - "River" means at least 100 discharge records, which does not rule out upstream regulation.
   - Indirasagar (1 event) and Mahi (2 events) stay in category 4, because physical impossibility is not established.
10. **Danger levels are administrative thresholds**, not damage measures. INDOFLOODS gives one value per gauge.
11. **The national average** pools very different basins. It is a weak substitute and is always labelled.

## Operational

12. **Not an operational warning system.** There is no live data, no real-time rainfall (EM-Earth ends in 2019; IPED is retrospective), no warning-crossing timestamps and no lead time.
13. **No re-validation on new data.** Using the model for current conditions would need real-time rainfall with documented accumulation periods, hourly crossing timestamps, and evaluation on data never used before.
14. **Station metadata reflects the 2026 review.** Later gauge relocations, datum changes and new dams are not captured.

## Legacy Phase 0 Demo

15. **Kept for continuity, relabelled as simulated.** It still contains its original alert rules, severity pills (Warning/Advisory), coloured status tiles and the scenario-view tabs. They run only on fictional sites and simulated values, and are now under a prominent disclaimer and "Simulated…" labels. Their colours were not changed, because the instruction was to relabel, not remove, existing functionality.
16. **The signed-in legacy dashboard (`/`)** still has no operational data source (it answers 503, as before). Signed-out visitors are still redirected to sign-in, as an existing test requires. After sign-in, users now land on `/research`.

## Open items

- **Two cases tested only with fixtures.** Real data has no "new station" and no missing EM-Earth value among model-scored events, so those two cases were tested with temporary fixtures.
- **Integration-test rate limit.** The acknowledgement tests hit the sign-in service's rate limit (HTTP 429) if run immediately after the reports tests. Run separately, they pass (10/10). This is an environment matter, not a defect.
- **Not committed.** The clone's changes are uncommitted on branch `stage6-research`, ready for review.
