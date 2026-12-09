# Final data-quality review: three findings (2 December 2026)

Builds on the Phase 2 corrections of the same date ([CORRECTIONS_2026-12-02.md](CORRECTIONS_2026-12-02.md)). Those six corrections remain in place. One part of correction 1 is replaced: the single `training_ready` flag is superseded by task-specific readiness (finding 1).

Nothing was retrained, rebuilt or predicted. V2, the Stage 8 model and the legacy model are unchanged. No real CWC data has been received, so **the project is not ready for training**: every task and horizon reports `no_observations`.

## Finding 1: occurrence readiness requires both classes

**Before.** `_training_ready()` required eligible negative gauge-days but not positive evidence.

**Now.** `backend/forecast/readiness.py` assesses four entries separately: occurrence classification at 24 h and 48 h, and river-level regression at 24 h and 48 h.

- It counts actual samples for each (gauge, 08:30 IST issue day), using the same rules as `labels.occurrence_label` and `labels.level_target`. Tests compare it with those functions sample by sample: 24 randomised cases, both horizons, both quality policies.
- Occurrence requires:
  - at least one eligible positive (valid threshold-exceedance evidence) and at least one eligible negative;
  - both classes in each of the train, validation and test blocks;
  - training positives from at least 2 independent episodes and 2 physical stations;
  - training negatives from at least 2 physical stations.
- Every number is justified in [TRAINING_READINESS.md](TRAINING_READINESS.md). 1 is the minimum for a class or block to exist. 2 is the smallest count at which "across gauges" or "across episodes" has any meaning. Adequacy beyond that is left to the team, using the reported counts.
- Class counts are reported separately from coverage: gauges, physical stations (gauges 562 and 636 count once) and independent episodes (windows that overlap or touch at one station), per block.
- Unknown is its own count and is never added to either class. A test checks that positive + negative + unknown = all samples.
- Test fixtures are always `blocked`, in the validator, in the published report and when the report is read back.
- River-level regression has its own requirements. Examples: a target only from a fully observed window, a current-level input, and near-warning samples in validation and test. A test shows a dataset that meets occurrence but not regression.
- Best possible status: `requirements_met_pending_review`. `training_approved` is always `false`.

## Finding 2: missing observation records never become negative labels

**Definition fixed.**
- `readings_received` counts **observed** readings only: a numeric level with quality good, estimated or suspect.
- A `missing` placeholder row is never counted.
- The eligibility builder counts `readings_present` the same way. A row marked missing is never counted, even if it carries a level (the validator also rejects such rows).
- The contract, schema, template schema JSON and guide say this explicitly, with an example.

**Checks added.**
- `count_check = placeholder_counted`: the delivery counted placeholders as received. The day is quarantined, with a warning to fix `availability.csv`.
- `count_check = rows_exceed_expected`: observed readings plus placeholders exceed `readings_expected`. The day is quarantined.
- The negative-day rule is now one function, `negative_day_reasons`, with a vectorised twin; a test checks they agree on 400 random rows for both policies. It explicitly requires:
  - complete coverage;
  - consistent counts;
  - `n_missing_rows = 0`;
  - observed readings = `readings_expected`;
  - every expected reading usable under the policy;
  - no suspect reading;
  - threshold ok and datum ok.
- The table, the labels, the level targets and the readiness counts all use this one rule.

**Tests.** Each case checks that the label is unknown, that `training_label()` refuses it, that the readiness counts do not count it as negative, and that the level target is unknown.

| Case | Eligibility result |
| --- | --- |
| Complete day, all good | complete; negative possible |
| Missing placeholder with an availability row | none or partial; placeholder flagged |
| Placeholder counted as received | quarantined (`placeholder_counted`) |
| Placeholder carrying a level | not counted; validator error |
| Missing observation, no placeholder row | none or partial; reason "not given" |
| Partial coverage | partial ("2 of 3 expected readings observed") |
| Suspect reading | excluded |
| Estimated reading | excluded under the primary policy; separate analysis only |
| Count mismatch | quarantined (`mismatch`) |
| Rows exceed expected | quarantined (`rows_exceed_expected`) |
| Missing availability record (and the day absent from the table) | `no_availability_row`; validator error |

## Finding 3: observation availability separate from training readiness

- `observations.status()` now answers only whether validated, hash-intact, real observations are available. It no longer returns any training flag.
- `observations.training_readiness()` returns the four task entries. They come only from a report whose delivery is available. A report from the earlier validator that lacks them counts as not assessed.
- New endpoint `GET /forecast/readiness` returns `observation_availability`, the four `training_readiness` entries, `training_approved: false` and the model registry. `/forecast/meta` carries the same blocks.
- When observations are validated but training is not approved, `/forecast/meta` adds the reason code `training_not_approved`.
- **Registry.** A model is shown as trained only if its model card names a model file that exists and matches the recorded SHA-256, and as validated only if the card also records a passed validation. A card alone gives `invalid_model_card`.
- **Page.** A new section, "Data and training readiness", shows:
  - (A) the observation status, with the sentence that validated observations do not mean the models can be trained;
  - (B) a table with the four task and horizon rows: data requirement status, label or target counts (unknown named separately), what is outstanding, and model status.

  The status box and task panel chips now come from the registry instead of fixed text.

## Files

| Change | Files |
| --- | --- |
| New | `backend/forecast/readiness.py`, `tests/unit/test_forecast_readiness.py`, `docs/forecast/TRAINING_READINESS.md`, `docs/forecast/FINAL_REVIEW_2026-12-02.md` |
| Modified | `backend/forecast/cwc/eligibility.py`, `cwc/validate.py`, `cwc/schema.py`, `labels.py`, `observations.py`, `registry.py`, `service.py`, `api.py`, `data/cwc/schema/cwc_contract.schema.json` (regenerated), `components/platform/forecast-view.tsx`, `lib/forecast-api.ts`, `tests/unit/test_forecast_data_quality_and_labels.py` (2 assertions moved from `training_ready` to `training_readiness`), `tests/e2e/test_forecast_e2e.py` (1 test added), `docs/forecast/API.md`, `CWC_DATA_CONTRACT.md`, `CWC_RECEIVING_GUIDE.md`, `DATA_QUALITY_AND_LABELS.md`, `README.md` |
| Unchanged | V2 (model, 170-feature order, metadata, reference predictions, service), the Stage 8 model, the legacy model and its quarantine, `backend/main.py`, weather, the AI assistant, other pages, datasets, `requirements.txt` |

## Test results (complete repository, Linux sandbox)

| Suite | Result |
| --- | --- |
| Unit (`tests/unit`) | 414 passed, 1 skipped (was 362; 52 new). The skip needs the Member 2 handover folder, as before |
| Browser (`tests/e2e`) | 60 tests: 51 passed in the full run (10 forecast tests, including 1 new), plus the 9 weather tests run separately against the fake Open-Meteo |
| Weather browser tests | 8 of 9 pass at the real clock. The 9th assumes the fake's evening rain falls within the next 24 h, so it fails before about 16:00 IST. With the fake's clock set to 17:15 IST, all 9 pass. This is a pre-existing time-of-day dependency in that test; no weather file changed |
| Integration | acknowledgements 10, proxy modes 8, reports security 18, research reports security 17, backend down 8: all pass |
| `tests/verify_system.py` | passed |
| Stage 6 data integrity check | 26 checks pass, "DATA INTEGRITY VERIFIED" |
| TypeScript check, production build | pass |
| Protected SHA-256 | unchanged: `xgb_temporal.pkl` 10c5d9bb…, `feature_order.json` b98e49ca… (170 features), `v2_meta.json` 0295cd3f…, `reference_predictions.csv` 18d3ecc9…, `backend/v2/service.py` 20fac590…, `lr_setC_frozen.joblib` 89222322…, `flood_model.joblib` ffe2404a… |
| Legacy quarantine | `/ml/metrics` returns 410 through the proxy; `/health` reports `ml_model_loaded: false`, quarantined |
| No training, no prediction | no model card or model file exists; both prediction endpoints return 503 with `prediction: null` (tested) |

Not verified: running on Windows; any real CWC dataset.

## Remaining data requirements

1. A real CWC delivery: daily levels for the 155 gauges, 1991–2020, with availability, dated thresholds and station records, passing `python -m backend.forecast.cwc.validate --write`.
2. For each task and horizon to be trained, `requirements_met_pending_review`.
3. A team review of the counts and coverage, recorded with the decision.
4. Decisions on the 11 datum-suspect gauges and the regulated stations.
