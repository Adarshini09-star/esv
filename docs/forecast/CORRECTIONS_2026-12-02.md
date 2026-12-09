# Phase 2 post-implementation corrections (2 December 2026)

**Scope.** These are fixes to the Phase 2 forecasting infrastructure, made after the technical review. Nothing was rebuilt, retrained or predicted; V2 and all model artifacts are unchanged.

**Readiness.** The system is **not ready for model training**. The data-quality and label-eligibility rules are now implemented and tested, but they have never been applied to real data, because no CWC delivery has been received or validated.

## What changed, by finding

| # | Finding | Fix | Where |
| --- | --- | --- | --- |
| 1 | Availability discrepancies were only warnings | **Coverage is now mandatory.** `availability.csv` must list every day of each gauge's observation period; readings without an availability row are rejected; counts must be whole numbers with received ≤ expected (errors).<br>**Mismatches are quarantined.** If the declared count differs from the readings present, the gauge-day is quarantined and excluded from labels and features. Missing reasons are kept ("not given" if absent).<br>**Eligibility table.** Published as `gauge_day_eligibility.csv`, with coverage, threshold and datum status and `eligible_negative`. Only the days in the delivery are judged.<br>**Training gate.** `training_ready` stays false unless the delivery passes, eligibility is built, some day is eligible, and it is not a test fixture. | `backend/forecast/cwc/validate.py`, `cwc/eligibility.py` (new), `observations.py` |
| 2 | Suspect readings could enter features | **One policy** (`quality.py`): good is primary; estimated is separate, flagged with `level_uses_estimated`; suspect and missing are excluded; unknown codes are excluded.<br>**Features follow it.** Current level, changes, 30-day maximum and counts all apply the policy. New `level_readings_excluded_30d` and `level_uses_estimated`. No interpolation or carrying forward. | `backend/forecast/quality.py` (new), `pipeline/levels.py`, `feature_dictionary.py` |
| 3 | Any time of day was reset to 08:30 | **Exactly 08:30:00 IST.** Requests must give this time with a UTC offset (03:00Z accepted). Any other time, a missing offset or a date alone returns **422 `invalid_issue_time`**.<br>**One timestamp everywhere.** A single validator is used by the API and the labels. The inputs endpoint now takes `issue_time` instead of `issue_date`. The page sends `YYYY-MM-DDT08:30:00+05:30` and displays the timestamp the API returns. | `backend/forecast/issue_time.py` (new), `service.py`, `api.py`, `lib/forecast-api.ts`, `components/platform/forecast-view.tsx` |
| 4 | Threshold checks incomplete | **Station records required.** Every observation, availability and threshold gauge needs a station record (error).<br>**Thresholds by date.** They are resolved per date: none in force means `missing`, more than one means `ambiguous`, never the latest value. A missing or ambiguous threshold makes the day unlabelable. Overlaps and datum mismatches remain errors.<br>**Datum changes.** Reported but unreconciled changes mark the gauge `unresolved`. Level-minus-warning uses the threshold for the reading's date. | `pipeline/levels.py` (`threshold_in_force`), `cwc/validate.py`, `cwc/eligibility.py` |
| 5 | No label contract | **Three outcomes.** `labels.py` defines positive, negative and unknown for (gauge, t, H), as set out in [DATA_QUALITY_AND_LABELS.md](DATA_QUALITY_AND_LABELS.md).<br>**Unknown stays unknown.** `training_label()` raises on unknown, and `label_many()` drops unknown rows and counts them. | `backend/forecast/labels.py` (new) |
| 6 | Integrity verification | See below | — |

## Protected artifacts (full SHA-256)

The hashes were taken from three snapshots: before Phase 2, before these corrections, and after them. All three are identical:

| File | SHA-256 |
| --- | --- |
| `backend/v2/artifacts/xgb_temporal.pkl` (V2 XGBoost) | `10c5d9bb9f65d0cbc307be8ed5f432b44f67ef6b50548edace8e0782cb73cd57` |
| `backend/research/data/model/lr_setC_frozen.joblib` (Stage 8 LR) | `89222322198152f635afb826cff8a7b7324f3e5702df9f933e2087aa088f94e2` |
| `backend/models/flood_model.joblib` (legacy synthetic RF) | `ffe2404a289654f386c6da74ad562c5c8d649ceb2cac023acaf00a04adba56a1` |
| `backend/v2/artifacts/feature_order.json` (170 features, T1d … Reliability_Safe) | `b98e49ca2f397463bdbf6f410acd694cdddae3df7098486f7c9f57aef4511452` |
| `backend/v2/artifacts/v2_meta.json` | `0295cd3f3c89ecbd3a29ac1c3b4c7e17ba2320c21f64b3356136ebee81e15d6f` |
| `backend/v2/artifacts/reference_predictions.csv` | `18d3ecc9038f89f4e5978102f4b168c83ecb2703167a589101bf0dc4bee072ae` |
| `backend/v2/service.py` | `20fac59092c46195075b3ba3af67cb964bc6470cab82e4a4fb149adf06abeaf6` |

**V2 outputs.** All 1,289 saved validation and test predictions are reproduced by the served model. The largest difference is 0.00005, which is the 4-decimal rounding of the API output.

**Legacy quarantine.** `/ml/metrics` returns 410 through the proxy; `/health` reports `ml_model_loaded: false` and `quarantined`; the 10 quarantine tests pass.

The data artifacts in `backend/forecast/artifacts/` are unchanged, except `feature_dictionary.json` and `MANIFEST.json`, which were regenerated for the two new level features.

## Tests

All suites were run on the complete working repository, which was identical to the project folder before the change (hashes checked), not on the ZIP package.

| Suite | Result |
| --- | --- |
| Unit (`tests/unit`) | **362 passed, 1 skipped** (was 304; +58 in `test_forecast_data_quality_and_labels.py`) |
| Browser (`tests/e2e`) | **59 passed**, including WCAG checks and the displayed issue time |
| `tests/verify_system.py` | passed |
| Integration | proxy modes + research reports security 25 passed; reports security 18; acknowledgements 10; backend down 8 |
| TypeScript, production build | pass |
| Stage 6 data integrity | verified |

The skipped test is the V2 exact-matrix check, which needs the Member 2 handover path.

## Files

**New:**
- `backend/forecast/quality.py`, `issue_time.py`, `labels.py`
- `backend/forecast/cwc/eligibility.py`
- `tests/unit/test_forecast_data_quality_and_labels.py`
- `docs/forecast/DATA_QUALITY_AND_LABELS.md`, `docs/forecast/CORRECTIONS_2026-12-02.md`

**Modified:**
- `backend/forecast/cwc/validate.py`, `observations.py`, `pipeline/levels.py`, `feature_dictionary.py`, `service.py`, `api.py`
- `backend/forecast/artifacts/feature_dictionary.json`, `MANIFEST.json` (regenerated)
- `lib/forecast-api.ts`, `components/platform/forecast-view.tsx`
- `tests/unit/test_forecast_cwc_and_api.py`: the inputs calls now use `issue_time`, and the naive-time case expects `invalid_issue_time`; no assertion removed
- `tests/e2e/test_forecast_e2e.py`: adds the issue-time display check
- `docs/forecast/API.md`, `CWC_DATA_CONTRACT.md`, `CWC_RECEIVING_GUIDE.md`, `FEATURE_DICTIONARY.md` (regenerated), `README.md`

**Not modified:**
- V2 (`backend/v2/**`), the Stage 8 model and `/research`, the legacy model artifact, `backend/main.py`, the legacy quarantine code;
- weather (`backend/weather`), the AI assistant, the proxy, all other pages and components;
- `requirements.txt`, all datasets;
- the forecast data artifacts (static, station, catalog, event frequency, datum-suspect events, IPED coverage).

**Backups:**
- the pre-correction versions of the 17 changed files: `_backup_pre_phase2_fixes/`, shipped inside the correction package. Their hashes match the versions delivered to the project folder on 1 December;
- the pre-Phase-2 versions: `_backup_pre_phase2/`.

## Remaining limitations

- **Not ready for training.** No real CWC dataset has been received or validated. The validator and label rules have been exercised only on labelled test fixtures.
- **Windows not verified.** Windows execution has not been tested in this environment. Run the PowerShell checks in `README.md`.
- **Conservative label rule.** Requiring the whole issue day D to be complete may discard samples where only the 08:00 reading of D is missing. Revisit once the real reading schedule is known.
- **Datum changes.** Reported datum changes are treated as unresolved until the team reconciles them. There is no automatic correction.
- **IPED day convention.** It is still to be confirmed against the IPED paper. The pipeline uses only days up to D−1, which is safe either way.
