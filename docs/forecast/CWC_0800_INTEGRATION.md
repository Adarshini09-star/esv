# CWC data integration and the 08:00 IST forecasting configuration

**Date:** 3 December 2026, with a final audit and correction pass (section 13), a forecast cold-start fix (section 14) and a research-store cold-start fix (section 15) the same day.

**Status:**
- The real CWC river levels (National Water Data Portal, Manual stream, 137 of 155 gauges) are integrated, validated and published in `data/cwc/validated/`.
- All four tasks meet their documented minimum data requirements. That status is `requirements_met_pending_review`: training is **not approved**. Code never approves training.
- **No model was trained. No prediction was made.** V2, the Stage 8 model and the quarantined legacy model are byte-identical to before.

The issue-time change from 08:30 to 08:00 IST is the team's working decision. It is subject to the project guide's approval.

## 1. Inputs used

| Package | Used for | Status |
| --- | --- | --- |
| `CWC_PREPROCESSING` (raw NWDP CSVs, metadata, scripts) | Raw Manual and Telemetry records: every reading with its own timestamp | Read only; 87 raw files untouched |
| `CWC_MEMBER2_HANDOVER` | Member 2's daily `quality_flag` (`SUSPECT_DATUM_OR_SPIKE`); quality, provenance and sub-daily suitability reports | Read; the averaged daily table is **not** used for targets |
| `CWC_MEMBER2_REPRODUCIBILITY_ADDENDUM` | 08:00 target guidance; alias pairs; `station_matching_audit.csv` (INDOFLOODS gauge ↔ CWC station) | Read |

Input SHA-256 values are recorded in `data/cwc/received/NWDP_BUILD_REPORT.json`.

The Drive folder also held CIC-IDS2018 network-intrusion files and two Phase 6/7 PDFs. They are unrelated and were not used.

## 2. What the audit found (and why the averaged daily table is not used)

1. **Not every Manual `water_level_0800_m` is an 08:00 reading.** The handover script averages every timestamp in the 08:00 hour. The addendum measured 100% exact 08:00 on one basin (Krishna, 2021–2025). Across all basins and years, the raw Manual records show:

   | 08:00-hour pattern | Gauge-days |
   | --- | ---: |
   | Exact 08:00 only | 670,306 |
   | 08:00 and 08:30 (averaged together in the handover) | 14,891 |
   | 08:30 only (presented as an 08:00 value in the handover) | 4,792 |

   The 08:30 records come mostly from Tapi, Narmada and Tapi–Tadri files from 2010 to 2024. TerraSense therefore rebuilds the readings from the raw files and uses only readings stamped exactly 08:00:00.
2. **Telemetry often reports in a different datum.** 247,910 Telemetry readings are more than 60 m from the INDOFLOODS warning level. That is gauge height, not Reduced Level, which confirms the brief's warning not to assume a shared datum.
3. **Spikes Member 2's flag missed.** 211 Manual readings are more than 60 m from the warning level but were not flagged by Member 2.
4. **Datum metadata changes.**
   - 14 gauges record more than one zero-gauge / mean-sea-level entry over time.
   - Readings remain in Reduced Level, but some zero-gauge values really change (e.g. Avarankuppam, Chakkalakuth, Kumbidi, Manikal, Takli).
   - 27 readings fall on days with two different datum records.
5. **Cadence.**
   - Manual readings are hourly in the monsoon and mostly three synoptic readings (08:00, 13:00, 18:00) in the dry season.
   - Only 273,296 of 865,149 gauge-days (31.6%) have all 24 hourly readings.
   - 170,235 gauge-days inside the gauges' observation periods have no reading at all.
6. **Rainfall timing leak.** IPED's rainfall day is *assumed* to run until 08:30 IST the next day (unverified; see section 13.3). At 08:00 on D, IPED day D−1 may still be accumulating, so the newest usable rainfall day moves from D−1 to **D−2** (`RAIN_LAG_DAYS = 2`). Keeping D−1 would have leaked up to 30 minutes of future rain.
7. **Warning-level plausibility** (for the team's review, not filtered). At five gauges a third to a half of all good 08:00 readings are at or above the INDOFLOODS warning level: 617 (52%), 370 (48%), 626 (38%), 97 (33%) and 243 (33%). That suggests a datum or warning-level mismatch, or a regulated site.

## 3. Data integration and validation

**Pipeline:**

```
CWC_PREPROCESSING/raw/*.csv
  → backend/forecast/cwc/nwdp_extract.py   (read-only; raw text kept; 41,096,461 rows read, 10,094,132 matched rows kept)
  → backend/forecast/cwc/nwdp.py           (rules below)
  → data/cwc/received/                     (existing contract; large tables as Parquet)
  → python -m backend.forecast.cwc.validate --write → data/cwc/validated/   (hash-checked on every read)
```

Two independent builds produced byte-identical files.

**Rules in `nwdp.py`** (each counted in `NWDP_BUILD_REPORT.json`):

| Rule | Result |
| --- | --- |
| Streams never mixed | Manual is the primary delivery: `observations` (exact 08:00) plus `hourly_observations` (every other reading). Telemetry is in `telemetry_observations`: validated and hashed, but never used for eligibility, labels, targets or features |
| Exact times only | An 08:30 reading stays an 08:30 reading. Nothing is averaged across times |
| Raw values kept | 98 empty or sentinel Manual values become `missing` placeholders with the raw text in `remark`. 213 values outside [−10, 3500] m become `suspect` |
| Duplicates | 160,010 duplicate Manual records collapsed. Identical values become one reading; differing values become one suspect reading, with all raw values in `remark` |
| Datum | Each reading carries `datum_reference` (raw RL_of_zeroGauge and MeanSeaLevel). A day with two references is `mixed`, and its readings are suspect. No label window or target pair spans a change of reference |
| Member 2's flag | 6,521 Manual days flagged `SUSPECT_DATUM_OR_SPIKE` make 69,077 Manual readings suspect. Values are kept, never shifted |
| Plausibility (the contract's 60 m rule) | 211 Manual and 247,910 Telemetry readings marked suspect |
| Gauge 679 (Yelli) | Datum `UNRESOLVED` (CWC ~339 m vs INDOFLOODS warning 221 m). No warning-threshold labels and no "level − warning" input. No reading altered |
| Completeness | `readings_expected` = 24 on-the-hour readings plus any off-hour reading recorded. This is a TerraSense rule (`expected_basis`), because CWC supplied no schedule |
| Warning levels | One INDOFLOODS warning level per gauge, applied from the first Manual reading. CWC's revision history was not supplied |
| Aliases 208/294, 562/636 | Both ids kept (identical series). One `station_group` each for splitting and counting |
| 18 unavailable gauges | 1010, 1012, 1013, 1018, 1020, 1042, 1050, 1056, 1059, 1074, 1076, 1084, 1085, 1086, 1095, 1100, 509, 944: classified Ganga, Brahmaputra and Meghna/Barak basins, not released on NWDP. No record was created for them |

**Resulting delivery:**

| Stream | Gauge readings | Good | Suspect | Missing placeholders | Exact 08:00 (good) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Manual (primary) | 8,118,129 | 7,997,221 | 120,810 | 98 | 685,197 (662,382) |
| Telemetry (separate) | 1,551,118 | 1,284,679 | 261,598 | 4,841 | 42,177 (37,104) |

**Validation:** passed with 0 errors and 17 warnings. The warnings, all expected and documented:
- extra audit columns kept;
- five gauges whose CWC coordinates differ from INDOFLOODS (370 and 943 are known INDOFLOODS errors);
- readings after 2020 kept;
- gauge 679's datum;
- 591,853 partial days with no `missing_reason`.

**Gauge-day eligibility:** 865,149 gauge-days in all.

| Measure | Counts |
| --- | --- |
| Coverage | complete 273,296; partial 421,618; none 170,235 |
| Datum | ok 839,961; unresolved (679) 13,082; no reference recorded 12,104; mixed 2 |
| Eligible for negatives | 253,716 |
| Exceedance days | 24,056, at 131 gauges |

### Changes to existing code needed for this delivery

All are small and tested:
- Parquet tables accepted, with the same checks.
- Publishing copies Parquet byte for byte.
- The validator keeps only the needed columns after the checks (peak memory 4.4 GB).
- Optional `telemetry_observations` table.
- Optional `datum_reference` and `expected_basis` columns in availability.
- Per-day datum status; no window may span a datum change.
- Readings already marked suspect are exempt from the 60 m plausibility error.
- A gauge declared `UNRESOLVED` gets a warning instead of the plausibility error.
- Warning-level lookup and eligibility counts vectorised.
- A pre-existing crash when `thresholds.csv` lacks the optional `danger_level_m` column is fixed.

## 4. Target construction

**Issue time:** exactly 08:00:00 IST (02:30 UTC) on issue date D, horizons 24 h and 48 h.
- One validator is used by the API, the pipeline and the labels.
- 08:30, no offset or date-only timestamps give 422.

### River-level regression (`backend/forecast/targets.py`)

| Element | Definition |
| --- | --- |
| Origin | The Manual reading at exactly 08:00:00.000000 IST on D (hour 8, minute 0, second 0, no fraction). It is also the current-level input |
| Target `level_0800_next_m` | The Manual reading at exactly 08:00:00.000000 IST on D+1 (24 h) or D+2 (48 h), same gauge, same stream |
| Join | Exact calendar date. Never `.shift()`: a test shows that a gap of missing dates gives `target_missing`, not a pair days later |
| Valid only if | Origin and target exist and are good; same `datum_reference`; no mixed or missing datum record; IPED rainfall exists for D−2 |
| Excluded | Each excluded candidate keeps its first failing reason: `origin_missing`, `origin_quality`, `target_missing`, `target_quality`, `stream_mismatch` (only Telemetry has the reading), `datum`, `rainfall_unavailable` |
| Not | The maximum level during the window. `water_level_max_m` and `water_level_mean_m` are never used. The API, the page and the model registry all say so. The old window-maximum function `labels.level_target` has been removed (section 13.1) |

### Occurrence classification (`labels.py`; counts in `readiness.py`)

The rules are unchanged except for the issue time and the datum-window rule.

| Label | Rule |
| --- | --- |
| Positive | A valid good Manual reading in (08:00 D, 08:00 D+H] at or above the warning level in force, on a day with consistent counts and a resolved datum |
| Negative | Every touched day (D … D+H/24) has all 24 hourly readings observed and good, with no placeholder and no suspect reading; the same datum reference throughout; every reading below warning |
| Unknown | Anything else. Never negative: `training_label()` raises for it |

- Discrete readings only: a crossing between hourly readings cannot be seen, and nothing claims continuous detection.
- A dry-season day with only the 08:00, 13:00 and 18:00 readings is partial, so its windows stay unknown. This is the reported limitation, not a reason to weaken the rule.

## 5. Readiness: four independent assessments

Run by the validator on the published tables. Full detail is in `VALIDATION_REPORT.json → training_readiness` and per station in `CWC_READINESS_BY_STATION.csv`.

| | Occurrence 24 h | Occurrence 48 h | Level 24 h | Level 48 h |
| --- | ---: | ---: | ---: | ---: |
| Status | met, pending review | met, pending review | met, pending review | met, pending review |
| Candidate samples (gauge × issue day) | 865,266 | 865,403 | 865,149 | 865,149 |
| Eligible (positive + negative / usable pairs) | 198,773 | 195,918 | 528,637 | 527,073 |
| Positive / negative | 20,857 / 177,916 | 24,231 / 171,687 | – | – |
| Unknown | 606,463 | 611,276 | – | – |
| Train (1991–2010) | 5,791 + / 4,662 − | 6,769 + / 4,296 − | 146,165 | 145,847 |
| Validation (2011–2015) | 1,595 + / 23,058 − | 1,946 + / 22,408 − | 56,979 | 56,756 |
| Test (2016–2020) | 8,397 + / 86,855 − | 9,649 + / 83,188 − | 180,973 | 180,164 |
| Stations (positive / negative, or usable) | 129 / 130 | 129 / 130 | 134 | 134 |
| Training stations | 28 + / 8 − | 28 + / 8 − | 33 | 33 |
| Independent positive episodes (train) | 978 | 823 | – | – |
| Near-warning samples (val / test) | – | – | 4,583 / 17,948 | 4,572 / 17,888 |

**Exclusions.**

| Reason | Occ 24 h | Occ 48 h | Level 24 h | Level 48 h |
| --- | ---: | ---: | ---: | ---: |
| Missing observations (primary reason of unknown; origin or target missing for level) | 585,237 | 588,735 | 182,683 | 184,666 |
| Quality (suspect / placeholder in window; origin or target not good) | 19,833 | 21,214 | 27,833 | 28,201 |
| Datum (unresolved, mixed, or change in window / between origin and target) | 1,393 | 1,327 | 11 | 21 |
| Source-stream mismatch | 0 by construction (Manual only) | 0 | 3,145 | 3,201 |
| Missing rainfall (labelled or valid, but no IPED for D−2) | 60,030 | 58,209 | 122,840 | 121,987 |

Notes on the counts:
- "Candidate samples" for occurrence includes a few issue days outside a gauge's availability period whose windows contain readings.
- Samples in the 30-day split gaps and outside 1991–2020 are counted but belong to no block. 2021–2023 has rainfall; after 2023 the samples are stage-only.

**Points for the team's review before any approval.** These are included in each entry's `review_notes`.
- **Negative-class bias in the training years.** Training negatives come from only 8 stations (4,662 at 24 h), fewer than the positives (5,791). Complete 24-hour Manual days before 2011 seem to occur mainly during flood watch, so negatives there may be a biased sample. *Inferred, not verified.*
- **Warning-level mismatch suspects:** 617, 370, 626, 97 and 243 (see section 2, point 7).
- **Regression target is one scheduled reading.** A peak between readings is not represented.
- **Unchanged items.** The 11 datum-suspect gauges and 13 regulated stations from the Phase 1 audit are still flagged for separate reporting.

## 6. Leakage and split audit

| Check | Result |
| --- | --- |
| Temporal | Rainfall up to D−2 only; level inputs only from readings at or before 08:00 on D; targets only from D+1 / D+2. Tested |
| Target | The origin reading is an input; the target reading is never an input. `level_max_30d_m` and the other level features use readings ≤ t |
| Station | Aliases 208/294 and 562/636 share a `station_group`. Holdouts and counts use groups. Tested |
| Split rule | **Still valid, unchanged.** The last data any pre-boundary sample touches is its 48 h target on B−29. The oldest rainfall day of the first post-boundary sample is B−1, inside the gap. There are 27 clear days between them. Tested (`test_split_gap_still_separates_blocks_with_0800_issue_and_two_day_rain_lag`) |
| Test set | Not opened. Nothing was trained, tuned or selected |

## 7. API and page

| Endpoint | Change |
| --- | --- |
| `/forecast/meta` | Adds `cwc_coverage` (137 of 155 and the 18 ids), the issue-time status, and the regression and occurrence target definitions. The `training_not_approved` reason replaces `observations_unavailable` once data is validated |
| `/forecast/readiness` | The four entries, with exclusions, by block, by station, coverage and review notes. `training_approved: false` |
| `/forecast/stations/{id}/inputs` | Validates 08:00. Now shows the observed level inputs (the exact 08:00 reading and its time) and rainfall up to D−2 |
| `/forecast/occurrence`, `/forecast/level` | 08:00 only. Still 503 with `prediction: null`: no model exists |

The `/forecast` page has a new section, "How the forecasts are defined":
- issue time 08:00 IST, subject to approval;
- 24 h and 48 h;
- the next scheduled 08:00 reading, not the maximum;
- occurrence labels depend on observed crossings and coverage;
- Manual and Telemetry handled separately;
- the gauge coverage line, "137 of 155 gauges have CWC observations; 18 remain unavailable" (computed from the API);
- "Live operational flood forecasting is not enabled".

The readiness table shows the counts, and "For the team review" lists the review notes. Status reads "Not trained — training not approved."

## 8. Tests (run on the complete repository in the cloud workspace; Windows not run)

These are the final results, after the research-store fix (section 15). Browser tests were run straight after a cold API restart.

| Command | Result |
| --- | --- |
| `python -m pytest tests/unit -q` | **468 passed, 1 skipped** (414 before this work). The skip needs the Member 2 Stage 1 handover folder, as before |
| `TERRASENSE_BASE_URL=http://localhost:3000 python -m pytest tests/e2e -q`, cold API, fake Open-Meteo upstream (clock 17:15 IST) | **61 passed** (forecast 11, weather 9, all other pages) |
| `tests/e2e/test_weather_e2e.py` run first after another cold restart | **9 passed** (it failed before section 15) |
| Integration: research reports security / reports security / proxy modes / acknowledgements / backend down | 17 / 18 / 8 / 10 / 8 passed |
| `python tests/verify_system.py` | passed |
| `python -B research/scripts/data_integrity_check.py <stage6 app>` | 26 checks, DATA INTEGRITY VERIFIED |
| `npx tsc --noEmit`, `next build` | pass |

**New test files:**
- `tests/unit/test_forecast_cwc_0800.py`: 37 tests covering the 15 required cases R1–R15, plus builder, Parquet, extraction-script, split-gap, exact-timestamp and removed-target tests.
- `tests/unit/test_cwc_installed_delivery.py`: 4 tests on the installed real delivery.
- `tests/unit/conftest.py`: the other unit tests run against an empty CWC folder, so they do not depend on whether data is installed.

Existing tests were updated for the 08:00 issue time and the D−2 rainfall lag. The browser tests now check the page against whichever state the API reports.

| Required case | Test |
| --- | --- |
| 1 exact 08:00 Manual | `test_r1_exact_0800_manual_observation_selection` |
| 2 Telemetry 08:30 | `test_r2_telemetry_0830_is_not_an_exact_0800_reading` |
| 3, 4 date joins | `test_r3_24h_…`, `test_r4_48h_…` |
| 5 missing dates | `test_r5_missing_calendar_dates_never_create_pairs` |
| 6 stream switch | `test_r6_manual_to_telemetry_switch_is_rejected` |
| 7 suspect | `test_r7_…`, `test_r7b_…` |
| 8 datum | `test_r8_datum_changes_are_rejected`, `test_r8b_gauge_679_…` |
| 9 aliases | `test_r9_duplicate_physical_stations_are_grouped` |
| 10 IPED after 2023 | `test_r10_no_rainfall_after_2023_is_marked_not_invented` |
| 11, 12 labels | `test_r11_…`, `test_r12_incomplete_windows_never_become_negative` |
| 13 issue time | `test_r13_invalid_issue_timestamps_are_rejected` (8 cases) |
| 14 frozen models | `test_r14_frozen_model_files_are_unchanged` (7 files), `test_r14b_…` |
| 15 four results | `test_r15_four_readiness_results_are_calculated_independently` |

## 9. Frozen-model integrity

The SHA-256 values below are unchanged from the earlier phases; tested by R14. The feature order still has 170 features.

| File | SHA-256 |
| --- | --- |
| `backend/v2/artifacts/xgb_temporal.pkl` | `10c5d9bb…cd57` |
| `backend/v2/artifacts/feature_order.json` | `b98e49ca…1452` |
| `backend/v2/artifacts/v2_meta.json` | `0295cd3f…5d6f` |
| `backend/v2/artifacts/reference_predictions.csv` | `18d3ecc9…72ae` |
| `backend/v2/service.py` | `20fac590…eaf6` |
| `backend/research/data/model/lr_setC_frozen.joblib` | `89222322…94e2` |
| `backend/models/flood_model.joblib` (legacy) | `ffe2404a…56a1` |

- `test_v2_model` reproduces V2's reference predictions.
- `/ml/metrics` returns 410, and `/health` reports the legacy model as quarantined.

## 10. Remaining limitations and blockers

1. **Training is not approved.** The team must review the counts and the review notes in section 5 and record its decision, per task and horizon.
2. **Negatives depend on full hourly coverage.** Dry-season days can never give negatives under the current rule. Whether hourly Manual reading before 2011 was mainly flood-watch driven should be checked with CWC or Member 2.
3. **Warning levels** are single INDOFLOODS values without CWC revision dates. Five gauges look mismatched (section 2).
4. **Issue time and rainfall lag.**
   - The 08:00 issue time is subject to the project guide's approval.
   - The IPED rainfall-day convention is **unresolved**: the supplied IPED material does not state it (section 13.3). D−2 is kept as the conservative choice. The lag may return to 1 day only with documentary evidence that IPED day d ends at 08:30 on d.
5. **Coverage gaps.**
   - IPED ends 2023-12-31, so 2024–2026 pairs are stage-only.
   - The 18 classified-basin gauges need CWC CDRP clearance.
6. **Missing documentation.** The handover's `reports/CWC_COVERAGE_AUDIT/indofloods_cwc_gauge_inventory.csv` was not in the packages. The INDOFLOODS warning levels come from the existing station catalog instead.
7. **Cold start.** Fixed for the forecast page (section 14) and the historical research endpoints (section 15).
8. **Not verified here:** running on Windows, and the installed delivery on Windows (instructions below).

## 11. Transfer to the Windows project

The 32 files to be replaced were checked on 3 December 2026 (`backend/research/service.py` included): they are identical to the versions this work started from. The package also carries them in `_backup_pre_cwc0800\`.

In PowerShell, in `C:\Users\Adarshini\terrasense\terrasense-stage8-work`:

1. **Back up.** `Compress-Archive -Path backend\forecast, backend\research\service.py, components\platform\forecast-view.tsx, lib\forecast-api.ts, tests, docs\forecast, data\cwc -DestinationPath ..\terrasense-before-cwc0800.zip`
2. **Unzip the code package** (overwrite): `Expand-Archive -Path $HOME\Downloads\drive-download-20261203T085309Z-1-001\terrasense-cwc0800.zip -DestinationPath . -Force`
3. **Unzip the data package** (adds `data\cwc\received` and `data\cwc\validated`, about 116 MB). The data package from the first delivery is still valid; the audit pass did not change it: `Expand-Archive -Path $HOME\Downloads\drive-download-20261203T085309Z-1-001\terrasense-cwc0800-data.zip -DestinationPath . -Force`
4. **Check:** `python -m pytest tests\unit -q` should give 468 passed, 1 skipped.
5. **Rebuild the page:** `.\node_modules\.bin\next build`, then start the app as usual. `/forecast` should show "137 of 155 gauges".

**To rebuild the data from the raw files instead of using the data package:**

```
python backend\forecast\cwc\nwdp_extract.py <CWC_PREPROCESSING> <extract folder> 150    (repeat until ALL DONE)
python backend\forecast\cwc\nwdp_extract.py --merge <extract folder>
python -m backend.forecast.cwc.nwdp --extract <extract folder> --handover <CWC_MEMBER2_HANDOVER\data> --matching <addendum\station_matching_audit.csv>
python -m backend.forecast.cwc.validate --write
```

The last two steps need about 5 GB of free memory.

## 12. Files

**New:**
- `backend/forecast/cwc/nwdp_extract.py`, `backend/forecast/cwc/nwdp.py`, `backend/forecast/targets.py`, `backend/forecast/cache.py`
- `tests/unit/test_forecast_cwc_0800.py`, `tests/unit/test_cwc_installed_delivery.py`, `tests/unit/test_forecast_cold_start.py`, `tests/unit/test_research_store_single_flight.py`, `tests/unit/conftest.py`
- `docs/forecast/CWC_0800_INTEGRATION.md`, `docs/forecast/CWC_READINESS_BY_STATION.csv`
- `data/cwc/received/*` (8 files), `data/cwc/validated/*` (9 files)

**Modified (32):** `backend/research/service.py` (section 15) plus the 31 below.
- `backend/forecast/`: `api.py`, `config.py`, `feature_dictionary.py`, `issue_time.py`, `labels.py`, `observations.py`, `readiness.py`, `registry.py`, `service.py`, `cwc/eligibility.py`, `cwc/schema.py`, `cwc/validate.py`, `pipeline/build.py`, `pipeline/levels.py`, `artifacts/feature_dictionary.json`, `artifacts/MANIFEST.json` (only the feature-dictionary hash; other artifacts unchanged)
- `components/platform/forecast-view.tsx`, `lib/forecast-api.ts`, `data/cwc/schema/cwc_contract.schema.json`
- `docs/forecast/`: `API.md`, `CWC_DATA_CONTRACT.md`, `DATA_QUALITY_AND_LABELS.md`, `FEATURE_DICTIONARY.md` (regenerated), `README.md`, `TEST_REPORT.md`, `TRAINING_READINESS.md`
- `tests/e2e/test_forecast_e2e.py`, `tests/unit/test_forecast_cwc_and_api.py`, `test_forecast_data_quality_and_labels.py`, `test_forecast_pipeline.py`, `test_forecast_readiness.py`

**Unchanged:** V2, Stage 8, the legacy model and its quarantine, `backend/main.py`, weather, AI assistant, other pages, `requirements.txt`, the raw CWC files and every existing backup folder.

## 13. Final audit and correction pass (3 December 2026)

Limited to the six points of the review. The dataset, the validated delivery, every model and the readiness results are unchanged.

### 13.1 The old river-level target

**Audited** (every reference in `backend/`, `lib/`, `components/`, `app/`, `tests/` and `docs/`):

| Item | Finding |
| --- | --- |
| `labels.level_target()` and `LevelTargetResult` | Called only by tests (`test_forecast_readiness.py`). No backend module imports `labels`; no API endpoint, pipeline, readiness summary or training entry point called it |
| `readiness.assess_samples()` | Still computed window-maximum columns (`level`, `level_target_m`, from `rel` / `max_rel`). No summary read them |
| `readiness._summarise_level()`, `readiness.assess()` | Use `targets.scheduled_pairs()` only |
| `baselines.Persistence/LinearTrend/ClimatologyBaseline`, `evaluation.regression_metrics()` | Predict and score absolute levels. Consistent with the scheduled-reading target; no window maximum |
| `registry.TASKS["level"]`, `service.meta()` definitions, the page | Already state the next scheduled 08:00 reading, "not the maximum" |
| `pipeline/levels.level_features()` | Inputs only (readings ≤ t); not a target |
| `cwc/eligibility.py` and `readiness.py` docstrings; `DATA_QUALITY_AND_LABELS.md` section 4 | Still named the old function |

**Changed:**
- `level_target()` and `LevelTargetResult` are **removed** from `labels.py`. Its docstring now points to `targets.scheduled_pairs()`, and `labels.py` defines occurrence labels only.
- The window-maximum columns and their computation are removed from `readiness.assess_samples()`, which is occurrence-only.
- The docstrings and `DATA_QUALITY_AND_LABELS.md` section 4 are rewritten.
- New test: `test_window_maximum_target_is_gone_and_nothing_can_train_on_it`. It checks that the function no longer exists, that the readiness sample table has no window-maximum columns, that no backend file calls `level_target(` or uses `water_level_max_m`, and that the registry target is the scheduled reading.
- The distinction between the tasks is preserved: occurrence = labels and readiness flags; river level = `targets.scheduled_pairs()`.

### 13.2 Exact timestamps

- `targets.exact_0800()` now requires hour 8, minute 0, second 0, microsecond 0 and nanosecond 0. Before, it checked hour, minute and second only.
- New test `test_exact_0800_requires_zero_seconds_and_zero_fraction`:
  - `08:00:00.000000+05:30` and `02:30:00Z` are accepted;
  - `08:00:00.000001` and `08:00:01` are rejected.
- The builder's own 08:00 test (`nwdp.py`) now also requires second 0, as a defensive guard. Raw NWDP times have minute resolution, so its output cannot change. A rebuild into a temporary folder reproduced all 8 delivery files byte for byte.
- `issue_time.validate()` already required microsecond 0.

### 13.3 Rainfall D−2

**Checked:** the Member 1 IPED handover. That covers the NetCDF time axis ("days since 1991-01-01", no hour), the inspection, validation, preprocessing and final verification reports, the scripts, `preprocessing_metadata.json`, and every document in this project.

**Result: not established.** The material says IPED is built from IMD station observations, but not when an IPED day begins or ends. The one timing note in the project (Stage 5: rainfall windows ending at about 05:30–08:30 IST) concerns INDOFLOODS event rainfall, not IPED.

| If IPED day d ends at | Is D−1 complete by 08:00 on D? | Is D−2 complete? |
| --- | --- | --- |
| 08:30 IST on d | yes | yes |
| 08:30 IST on d+1 | **no** (ends 08:30 on D) | yes |

**Decision:** `RAIN_LAG_DAYS = 2` is retained and documented in `config.py` as an unresolved conservative assumption. It may change only with documentary evidence (the IPED publication or its authors).

### 13.4 Occurrence-label integrity

Unchanged:
- the full-hourly-coverage requirement for negatives;
- UNKNOWN wherever coverage is insufficient;
- the issue-time, warning-level, quality and datum rules.

The randomised sample-by-sample agreement test between the readiness counts and `occurrence_label()` still passes for both horizons and both quality policies.

### 13.5 Warning-level review flags

Gauges 617, 370, 626, 97 and 243 remain listed in every occurrence entry's `review_notes` in the published `VALIDATION_REPORT.json`. Their thresholds, datum and eligibility were not changed.

### 13.6 Regression and integrity checks

| Check | Result |
| --- | --- |
| Readiness | All four assessments were recomputed from the installed delivery with the corrected code, without publishing. All four are **identical** to the stored report, field by field (counts, exclusions, blocks, stations, coverage, requirements, review notes). Eligibility table: 865,149 rows, as published |
| CWC data | All 17 files in `data/cwc/received` and `data/cwc/validated` match the delivered data package (`DATA_SHA256.txt`). The data package does not need rebuilding |
| Frozen models | All 7 hashes unchanged (section 9) |
| Training and prediction | No model directory exists, so no model was trained. Both prediction endpoints still return 503 with `prediction: null`. `/ml/metrics` returns 410 |

**Open issue found here and fixed afterwards in section 14.** After the API starts, the first station opened on `/forecast` sends three requests at once (occurrence, level, inputs). On a cold start these load the validated readings and IPED and took 9.7 s each here, against the web proxy's 10 s timeout. On a slower machine the first station view can therefore show a timeout message instead of "No prediction"; reselecting the station works, because the data are then cached. This is what made one browser test fail on the first run after each restart. A small fix would be to load the forecasting caches when the API starts, or to give the forecast endpoints a longer proxy timeout. It needs your approval because it changes start-up or proxy behaviour.

### 13.7 Files changed in this pass (11)

| File | Why |
| --- | --- |
| `backend/forecast/labels.py` | Removed `level_target` and `LevelTargetResult`; docstring points to `targets.py` |
| `backend/forecast/readiness.py` | Removed the unused window-maximum columns; docstrings |
| `backend/forecast/targets.py` | Exact-time check includes microsecond and nanosecond |
| `backend/forecast/cwc/nwdp.py` | Defensive second = 0 in the builder's 08:00 test (output unchanged, verified) |
| `backend/forecast/cwc/eligibility.py` | Docstring no longer names the removed function |
| `backend/forecast/config.py` | Rainfall-day convention recorded as unresolved, with the evidence checked |
| `tests/unit/test_forecast_cwc_0800.py` | 2 new tests (exact timestamps; removed target) |
| `tests/unit/test_forecast_readiness.py` | Dropped the comparisons with the removed function; occurrence agreement kept |
| `docs/forecast/DATA_QUALITY_AND_LABELS.md` | Section 4 rewritten |
| `docs/forecast/API.md` | Fixed a leftover "08:30" sentence |
| `docs/forecast/CWC_0800_INTEGRATION.md` | This section; tests; transfer steps |

## 14. Forecast cold-start fix (3 December 2026)

A separate, minimal pass. Forecast calculations, labels, eligibility, readiness, response contracts, data and models are unchanged.

### 14.1 Cause

On a cold API, `observations._load()` took 3.2 s:
- 0.14 s reads the 685,197 exact-08:00 readings;
- **2.9 s** parses their timestamp strings with the general ISO 8601 parser.

It was cached with `functools.lru_cache`, which does not stop simultaneous misses. The page sends occurrence, level and inputs at once; FastAPI runs them in parallel threads; and each thread missed the cache and did the same 3.2 s load. The three loads competed for the Python interpreter lock, so each took about 9.7 s, just under the proxy's 10 s limit.

Per-request re-hashing of the validated files (about 0.24 s) is a minor cost. It was kept, because it is what detects files changed after validation.

### 14.2 Changes

| File | Change |
| --- | --- |
| `backend/forecast/cache.py` (new) | `single_flight(maxsize)`: `lru_cache` plus one lock per argument tuple. The first caller loads; simultaneous callers wait for that result. Failures are not cached; `cache_clear` is kept |
| `backend/forecast/observations.py` | `_load` uses `single_flight`. New `parse_obs_time()`: when every value has the delivery's fixed form `YYYY-MM-DDTHH:MM:SS+05:30`, it parses that exact form (0.19 s instead of 2.7 s); anything else uses the general parser |
| `backend/forecast/service.py` | `_artifacts` and `_iped_for` use `single_flight` instead of `lru_cache` |
| `tests/unit/test_forecast_cold_start.py` (new, 9 tests) | One load per key under concurrency; different keys still in parallel; failures not cached; the fast parser equals the general parser (4 cases, including mixed, fractional and UTC forms); the loaders use the guard; on the real delivery, parsing is identical for all 685,197 rows and three simultaneous `_load` calls read the file once |

**Proxy timeout:** not changed. The fix brought cold, simultaneous requests to about 1.4 s, so the 10 s limit leaves a 7× margin. No other proxy setting was touched.

### 14.3 Verification from a cold API restart

| Check | Before | After |
| --- | --- | --- |
| Occurrence, level and inputs sent together, station 739, through the proxy | 9.6–9.7 s each | 1.32–1.34 s |
| The same for a second station (617) | – | 0.87–0.95 s |
| Real page: open `/forecast`, select Anandapur (739) | first view could time out | both panels and the inputs table shown after 2.2 s; requests 1.35–1.42 s; no timeout message |
| Real page: then select 617 | – | shown after 2.4 s; requests ≤ 1.76 s; no timeout message |

Other checks:
- **Readiness:** `/forecast/readiness` serves all four entries identical to the stored `VALIDATION_REPORT.json`, which is unchanged. No readiness code changed in this pass.
- **Data and models:** all 17 CWC data files match the data package; all 7 frozen-model hashes are unchanged.
- **Training and prediction:** no model directory exists, both prediction endpoints still return 503 with `prediction: null`, and `/ml/metrics` returns 410.

### 14.4 Older issue found: research endpoints on a cold API (fixed in section 15)

The station page (`/stations?station=…`) requests `/api/py/research/meta`, `/research/stations` and `/research/stations/{id}` together. `backend/research/service.py` (`get_store()`; unchanged since before this work) loads its store lazily without a lock. Measured cost on a cold API: 3.2 s for one request; the three together exceeded 10 s and returned 503.

That is why one weather browser test fails after a cold restart. With only the research store loaded first, all 9 pass. The same single-flight guard (or loading the store when the API starts) would fix it. It is outside forecasting, so it was left for your decision.

### 14.5 Files in this pass

New:
- `backend/forecast/cache.py`
- `tests/unit/test_forecast_cold_start.py`

Modified:
- `backend/forecast/observations.py`
- `backend/forecast/service.py`
- this report

## 15. Research-store cold-start fix (3 December 2026)

Limited to the historical research data store and its tests. No research data, forecasting calculation, CWC file, label, readiness rule, model, API response format or proxy timeout changed.

### 15.1 Cause

`backend/research/service.py`, `get_store()`, created the shared `ResearchStore` lazily, with no lock:
- it reads `stations.csv`, `events.csv`, the manifest, the configuration and the frozen Stage 8 model, then warms the station list and eligibility map;
- that takes **2.8 s** on a cold API (the three calls afterwards take 0.03 s together);
- the station page sends `/research/meta`, `/research/stations` and `/research/stations/{id}` at once, so each request found no store and built its own;
- it also published the store *before* warming it, so a request arriving mid-build could get a half-warmed store and compute the station list again.

Three parallel builds took more than 10 s and returned 503 through the proxy.

### 15.2 Change

`get_store()` now builds the store once, under a module lock:
- the first caller builds and warms it; simultaneous callers wait and receive the same object;
- the store is published only after a successful build and warm-up;
- if loading fails, the exception reaches the caller exactly as before, nothing is cached, and the next request tries again.

The cached station list and every response are unchanged. The lock is written in the research module itself, rather than importing the forecasting `single_flight` helper, so research does not depend on forecasting code.

**New tests** (`tests/unit/test_research_store_single_flight.py`, 4):
- six simultaneous callers build the store once and share it, already warmed;
- nothing is published mid-build;
- a failed build is not cached and raises to the caller;
- the research API response shapes and the 404 for an unknown station are unchanged.

### 15.3 Verification from a cold API restart

| Check | Before | After |
| --- | --- | --- |
| `/research/meta`, `/research/stations`, `/research/stations/739` together, through the proxy | > 10 s, 503 | 2.41–2.46 s, all 200 |
| The same with station 617 (after another cold restart) | – | 2.79–2.81 s, all 200 |
| Real page `/stations?station=739` | error until reload | page and weather shown in 3.4 s; research requests 2.36–2.40 s |
| Real page `/stations?station=617` | – | shown in 2.6 s; research requests 2.16–2.22 s |

These times equal one store build (2.8 s), not three. The unit test confirms that one build happens.

Other checks:
- **Readiness and data:** the four forecasting readiness results served by the API are identical to the stored report; all 17 CWC data files are unchanged; all 7 frozen-model hashes are unchanged.
- **Training and prediction:** no model directory exists; both prediction endpoints return `prediction: null` (`model_not_trained`); `/ml/metrics` returns 410.

### 15.4 Files in this pass

New:
- `tests/unit/test_research_store_single_flight.py`

Modified:
- `backend/research/service.py` (only `get_store()` and one import). Its original is in the package's `_backup_pre_cwc0800\` folder.
- this report
