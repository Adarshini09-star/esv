# Technical pre-training status

**Date:** 3 December 2026

**Final status: Technical preparation completed – awaiting data-owner verification and team approval.**

The project is **not** ready for model training. The scientific blockers in `PRE_TRAINING_READINESS_AUDIT.md` remain open, and they need CWC and project-guide decisions (sections 8–10). No model was trained, no prediction was generated, and training is not approved.

**Labels used throughout:**
- **[Confirmed]**: a measured fact, or code behaviour verified by a test.
- **[Suspected]**: a statistical or physical signal that needs review.
- **[Assumption]**: believed, not verified.
- **[Recommendation]**: proposed, not applied.
- **[Unresolved]**: an open question.

## 1. Work completed

| Task | Result |
|---|---|
| A. River-level batch feature builder | `backend/forecast/pipeline/level_batch.py`, with 15 unit tests. Run on the full validated delivery for both horizons; results in section 3 |
| B. Datum-shift screening | `backend/forecast/cwc/datum_screen.py`, with 8 tests. All 136 gauges with enough data were screened. Report in `DATUM_SHIFT_SCREENING.md`, CSVs in `datum_screen/` |
| C. Station aliases | `backend/forecast/cwc/aliases.py` (opt-in; applies nothing until approved), `STATION_ALIAS_REVIEW.md` and `CANONICAL_STATION_MAP_PROPOSAL.csv` (all rows `proposed`) |
| D. Episodes across split boundaries | `backend/forecast/cwc/episode_review.py` (report only) and `FLOOD_EPISODE_BOUNDARY_REVIEW.md` |
| E. 24 h classifier feature inventory | Section 7, with missingness measured on the 198,773 labelled 24 h samples |
| F. This summary | This file |

Constraints that were held:
- the 08:00 IST issue time;
- the D−2 rainfall lag;
- the labels, targets, thresholds and eligibility rules;
- the temporal blocks and the 30-day gaps;
- the frozen models and the CWC data files.

All of these are unchanged. **[Confirmed]** in section 11.

## 2. Files created or modified

**New code** (none of it is called by the API, the readiness assessment or the labels):
- `backend/forecast/pipeline/level_batch.py`
- `backend/forecast/cwc/datum_screen.py`
- `backend/forecast/cwc/aliases.py`
- `backend/forecast/cwc/episode_review.py`

**New tests:**
- `tests/unit/test_level_batch_features.py` (15)
- `tests/unit/test_datum_screen.py` (8)
- `tests/unit/test_alias_and_episode_review.py` (5)

**New documents:**
- `docs/forecast/DATUM_SHIFT_SCREENING.md`
- `docs/forecast/STATION_ALIAS_REVIEW.md`
- `docs/forecast/FLOOD_EPISODE_BOUNDARY_REVIEW.md`
- `docs/forecast/TECHNICAL_PRE_TRAINING_STATUS.md`
- `docs/forecast/CANONICAL_STATION_MAP_PROPOSAL.csv`
- `docs/forecast/datum_screen/datum_screen_shifts.csv`, `_spikes.csv`, `_flat_lines.csv`, `_coverage.csv`

**Modified: none.** No existing code, test, document, data or model file was changed in this phase. The two stale docstrings found by the audit are listed in section 8 instead of being edited:
- `pipeline/rainfall.py` still says "newest IPED day used is D−1";
- the alias description in `splits.py`.

## 3. Batch feature builder: implementation and results

### 3.1 Design [Confirmed by tests]

**Functions:**
- `level_features_batch(manual, keys, thresholds, eligibility)` returns the 12 dictionary columns (`LEVEL_COLUMNS`) plus 8 QC columns for any (gauge_id, issue_date) keys.
- `regression_table(...)` returns, for each horizon, every candidate of `targets.scheduled_pairs` (target, status and exclusion reason unchanged), with the level features and the D−2 rainfall features joined on the exact key.
- `feature_table(...)` returns `build.assemble()` (rainfall, calendar, static, station; checked against the feature dictionary) with the level columns filled.
- `build_from_validated(h)` adds source SHA-256 values and a summary.
- CLI: `python -m backend.forecast.pipeline.level_batch --horizon 24 --out <file>`.

**Rules and the tests that check them:**

| Rule | Test |
|---|---|
| Manual only: any other stream is refused | `test_telemetry_rows_are_refused_and_never_fill_a_manual_gap` |
| Exact 08:00:00 readings (`targets.exact_0800`) | `test_exact_0800_issue_reading_is_selected_and_0830_or_0759_never_is` |
| Missing issue reading gives NaN, never an older reading | `test_missing_issue_reading_gives_nan_not_an_older_reading` |
| Missing past readings give NaN changes; fewer than 15 days gives a NaN 30-day maximum | `test_missing_past_reading_gives_nan_change_and_short_history_gives_nan_max` |
| Rainfall from IPED day D−2; missing rainfall stays NaN and the pair is marked `rainfall_unavailable` | `test_rainfall_uses_day_d_minus_2_and_missing_rain_stays_missing` |
| No change or maximum across a datum_reference change; no level-minus-warning when the datum status is not ok | `test_change_and_max_never_cross_a_datum_change` |
| Suspect and estimated readings excluded (primary policy) | `test_suspect_and_estimated_readings_are_never_used_under_the_primary_policy` |
| Future readings never change a feature | `test_future_readings_never_change_a_feature` |
| 24 h and 48 h pairs (D → D+1, D+2), identical to `scheduled_pairs` | `test_24h_and_48h_samples_pair_d_with_d_plus_1_and_d_plus_2_and_keep_scheduled_pairs_unchanged` |
| Duplicate exact-08:00 records raise | `test_duplicate_exact_0800_records_are_refused` |
| Calendar-date joins, not row shifts | `test_changes_use_calendar_dates_not_previous_rows` |
| Valid zero stays 0.0, missing stays NaN; key order preserved | `test_valid_zero_change_is_zero_not_missing_and_keys_keep_their_order_and_index` |
| Equal to the per-sample `levels.level_features` when the exact readings exist | `test_matches_the_per_sample_level_features_when_exact_readings_exist` |
| Reproducible, including with shuffled input | `test_output_is_reproducible` |
| Shared feature table filled | `test_feature_table_fills_the_level_columns_of_the_shared_feature_table` |

### 3.2 Run on the validated delivery [Confirmed]

Both horizons built in about 2 minutes. The builder asserts that every valid pair's `origin_level_m` equals `level_m`, and the assertion passed.

| | 24 h | 48 h |
|---|---|---|
| Candidate rows (all gauge-days) | 865,149 | 865,149 |
| Valid pairs (unchanged from readiness) | 528,637 | 527,073 |
| Missing among valid pairs: `level_m` | 0 % | 0 % |
| `level_minus_warning_m` | 0.46 % (datum status not ok on D) | 0.46 % |
| `level_change_1d_m` / `3d` / `7d` | 1.19 % / 1.75 % / 2.53 % | 1.18 % / 1.73 % / 2.49 % |
| `level_max_30d_m` | 2.46 % | 2.42 % |
| Pairs where a change was withheld because of a datum break (1 d / 7 d) | 5 / 41 | 5 / 41 |

**Spot check against the per-sample function.** 400 random valid samples were compared with `levels.level_features`. They agree on every column except three values, each explained by a deliberate difference:
- **Gauge 679** (datum unresolved): the batch builder withholds `level_minus_warning_m`, as `targets.scheduled_pairs` does. The per-sample function returns +116.35 m.
- **Gauge 585** on 2021-01-08: a recorded datum change 8 days earlier. The batch builder uses only the 8 same-datum days, so `level_max_30d_m` is NaN. The per-sample function mixes both datums (30 days, maximum 81.43 m).

**[Confirmed]** This shows that **`levels.level_features`, the function the API uses, does not check datum consistency** across its look-back. See the blocker in section 8.

## 4. Datum-shift screening findings

Full details are in `DATUM_SHIFT_SCREENING.md`. In summary:

**[Suspected]** 53 shifts at 25 gauges; 51 are not documented in the metadata. Sustained, undocumented shifts occur at 16 gauges:

| Type | Gauges |
|---|---|
| River | 97, 324, 372, 648, 650, 656, 668, 852 |
| Unknown | 162, 370, 421 |
| Reservoir | 175, 485, 913, 916, 939 |

**The three named gauges:**
- **372:** −9.70 m at 2005-07 (score 18.3, sustained).
- **370:** −12.10 m at 2021-07 (score 45.3), then +5.36 m at 2023-08.
- **97:** alternating about ±5 m in 2019, 2020 and 2021.

**[Confirmed]** 2 shifts are documented (879 at 2025-11; 943 at 2014-06). The label rules already treat these as unresolved datum days.

**Notable other findings:**
- [Suspected] **324**, which supplies 37 % of training negatives: +3.77 m at 2010-10, sustained. Its labels are probably unaffected; its level features are affected.
- [Suspected] **836:** a 14 m offset for one year (2016-08 to 2017-08).
- [Suspected] Readings marked "good" that are 18–64 m off the local median, at 243, 885, 877, 319, 922 and 617 (191 in total).
- [Suspected] Flat-line periods at 49 gauges (25,022 days), for example 345 at exactly 452.000 m for 652 days. 8,006 labelled 24 h samples fall inside them, mostly negatives.

## 5. Station alias findings

**[Confirmed]** 208/294 and 562/636 are each **one physical CWC series**: the same CWC code and coordinates, and identical 08:00 and hourly readings, eligibility, thresholds, static attributes and IPED rainfall. A data-wide check finds no other identical series.

**Effect on populations:**
- Duplicated 24 h occurrence labels: 600 in validation and 1,370 in test. None in training.
- Duplicated valid 24 h level pairs: 610 in validation and 2,866 in test.
- Splits already keep each pair together (`station_group`), so there is no leakage across splits; the effect is double weighting.

**INDOFLOODS keeps separate event records** for each id: 208 has 22 events and 294 has 1; 562 has 47 and 636 has 50.

The three other catalog groups have no CWC data.

**Proposal** (pending): keep both ids, and add a canonical id (294 → 208, 636 → 562) used to deduplicate training and evaluation populations (`aliases.dedupe_samples`, which applies only rows marked `approved`).

## 6. Flood-episode boundary findings

**[Confirmed]** Six 24 h episodes cross block labels (seven at 48 h).
- Only **617#2207** crosses between two *used* blocks: validation 73, gap 60, test 5, a continuous 138-day run.
- Four cross from test into 2021+ (`outside`, unused).
- One crosses train and gap (852, 5 days).
- None involves an alias pair.

**[Suspected]** Five of the six are not floods. They are long exceedance runs at reservoir-like or datum-suspect gauges:
- 617 (two episodes)
- 370 (461 days, every reading 5 m or more above warning)
- 97 (371 days)
- 243 (135 days)

**[Confirmed]** The 30-day gap is adequate for the feature windows. It cannot separate exceedances longer than 30 days.

**Options:** keep and report; episode-consistent blocks limited to the used blocks (5 test samples dropped); drop the crossing episode; or settle the gauge questions first, which is the recommendation.

## 7. 24-hour classifier feature inventory

**Population:** the 198,773 labelled 24 h samples (positive or negative, with IPED available), built with `level_batch.feature_table`.

**Missingness:** percentage over all labelled samples, with train / validation / test and positive / negative shown where it is not 0.

**Availability:** "Yes" means the value is known at 08:00 IST on D under the current assumptions.

**Leakage risk scale:**
- none or low;
- medium: it can make validation misleading;
- high: it encodes the label process or the outcome.

### 7.1 Rainfall (IPED, D−2), from `pipeline/rainfall.py`

| Feature | Description | Source | Available at 08:00 | Missing % | Leakage risk | Status |
|---|---|---|---|---|---|---|
| `rain_1d_mm`, `rain_3d_mm`, `rain_5d_mm`, `rain_7d_mm`, `rain_10d_mm`, `rain_30d_mm` | Catchment rainfall sums ending on IPED day D−2 | IPED daily catchment rainfall | Yes (D−2 is safe under either rainfall-day convention) | 0.00 (samples without rainfall are excluded before labelling) | Low. Conservative lag; no leakage found | Existing, ready |
| `api_k085_mm`, `api_k090_mm` | Antecedent precipitation index over 10 days, newest D−2 | IPED | Yes | 0.00 | Low | Existing, ready |
| `rain_spread_1d_mm`, `rain_spread_mean_10d_mm` | IPED ensemble spread | IPED | Yes | 0.00 | Low | Existing, ready |
| `rain_missing_days_10d`, `rain_missing_days_30d`, `rain_missing_area_fraction_10d` | Rainfall data-quality indicators | IPED | Yes | 0.00 | Low | Existing; quality controls rather than predictors |

### 7.2 Seasonal and calendar, from `pipeline/calendar.py`

| Feature | Description | Source | Available | Missing % | Leakage risk | Status |
|---|---|---|---|---|---|---|
| `issue_month`, `month_sin`, `month_cos`, `is_monsoon` | Season of the issue date | Issue date | Yes | 0.00 | **Medium.** Training has 511 positives and 0 negatives in December–May (audit, risk L4), so a model can learn "dry season means flood" | Existing. Ready only with a June–November population or season-stratified reporting |
| `issue_year` | Calendar year | Issue date | Yes | 0.00 | **High.** It encodes the observation regime (55 % training positives against 7–9 % later) and trends | Existing, `analysis_only`. Not a model input |

### 7.3 Catchment characteristics, from `pipeline/static.py` and `artifacts/static_features.csv`

| Feature | Description | Source | Available | Missing % | Leakage risk | Status |
|---|---|---|---|---|---|---|
| `catchment_area_km2`, `drainage_area`, `stream_order`, `catchment_relief`, `relief_ratio`, `drainage_density`, `form_factor`, `circularity_ratio`, `compactness_coefficient`, `sinuosity_index`, `maximal_flow_length`, `catchment_length`, `basin_magnitude`, `channel_frequency`, `ruggedness_number` | Static morphometry | INDOFLOODS catchment characteristics and metadata | Yes (static) | 0.00 | **Medium (identity).** 3 numeric attributes alone distinguish 133 of 135 labelled gauges. With 8 negative stations in training, the model can learn station identity. Units of several attributes are not stated in INDOFLOODS | Existing. Ready only with grouped-station validation and an ablation without static features |
| `annual_precipitation_mm`, `precip_wettest_month_mm`, `precip_wettest_quarter_mm`, `precip_seasonality_cv`, `annual_mean_temperature_c` | Climate normals (WorldClim) | INDOFLOODS | Yes | 0.00 | Medium (identity), as above | Existing, as above |
| `climate_class`, `land_cover`, `soil_type`, `lithology` | Categorical descriptors | INDOFLOODS | Yes; land cover is a 2015 snapshot | 0.00 | Medium (identity, high cardinality per gauge). `land_cover` (2015) is a mild anachronism for 1991–2010 | Existing. Not recommended for the first experiment |

### 7.4 Station metadata and regulation, from `pipeline/station.py`

| Feature | Description | Source | Available | Missing % | Leakage risk | Status |
|---|---|---|---|---|---|---|
| `latitude`, `longitude` | Location | Research `stations.csv` | Yes | 0.00 | **Medium.** A direct gauge identifier | Existing. Not recommended as an input |
| `station_type` | river / reservoir / barrage / unknown | Stage 6 typing | Yes | 0.00, but 15.1 % of samples are `unknown` | Low leakage; **validity issue**: 617 is `unknown` but behaves like a reservoir | Existing. **Needs data-owner confirmation** |
| `is_regulated` | 1 if reservoir or barrage | Derived from `station_type` | Yes | 0.00 | Low; it inherits the typing gaps (unknown counts as 0) | Existing, incomplete |
| `stage_only` | No streamflow record | INDOFLOODS | Yes | 0.00 | Low | Existing, ready |

### 7.5 Warning-level information

| Feature | Description | Source | Available | Missing % | Leakage risk | Status |
|---|---|---|---|---|---|---|
| `warning_level_m`, `danger_level_m` | Published thresholds, one value per gauge for all years | `stations.csv` / CWC `thresholds.csv` (INDOFLOODS values) | Yes; revision history unknown | Warning 0.00; danger 1.41 | **Medium.** The thresholds define the label, so as raw inputs they identify the gauge | Existing; context only by the dictionary's own rule. **Dated thresholds need the data owner** |
| `level_minus_warning_m` | 08:00 level on D minus the warning level in force | CWC Manual and thresholds (`level_batch`) | Yes **[Assumption]**: the 08:00 reading is available at 08:00 | 0.89 overall (train 6.66, validation 1.45, test 0.57); **positives 8.45, negatives 0.00** | **High as missingness.** Negatives need complete day-D coverage, so a missing value means positive. The value itself has medium risk: about 72 % of positives are continuations, it is affected by datum steps, and it is wrong where the threshold is wrong. About 72 % of training positives are continuations | **Implemented this phase (batch).** Ready only if missing values are not used as information (section 8) |

### 7.6 Current and historical river level, from `pipeline/level_batch.py`

| Feature | Description | Source | Available | Missing % | Leakage risk | Status |
|---|---|---|---|---|---|---|
| `level_m` | Exact 08:00 Manual reading on D | CWC `observations.parquet` | Yes [Assumption: available at 08:00] | 0.89 (positives 8.45, negatives 0) | **High as missingness**, as above. As a value: medium, because it is absolute and datum-specific, so it identifies the gauge | Implemented. Prefer `level_minus_warning_m` |
| `level_obs_time` | Time of that reading | Same | Yes | 0.89 | Provenance only | Not an input |
| `level_age_hours` | t minus reading time | Same | Yes | 0.89 | Constant 0 under the exact-08:00 rule | Not useful under the exact rule |
| `level_change_1d_m`, `level_change_3d_m`, `level_change_7d_m` | Change from the exact 08:00 reading on D−1, D−3 and D−7, same datum only | Same | Yes | 1.75 / 2.30 / 3.20 (train 8.25–9.91; positives 10.25–11.11, negatives 0.76–2.27) | Medium. Missingness differs by class; undocumented datum steps corrupt values at the 16 gauges in section 4 | Implemented. Ready with the missingness rule |
| `level_max_30d_m` | Maximum good 08:00 reading on D−29 to D, same datum, at least 15 days | Same | Yes | 3.48 (train 8.89, validation 8.19) | Medium. Absolute, so it identifies the gauge; datum steps. Express relative to warning | Implemented. A relative version is *proposed* |
| `level_readings_30d` | Days with a good 08:00 reading in the window | Same | Yes | 0.00 | **Medium.** Partly reflects observation completeness (train mean 27.8 for negatives against 26.7 for positives) | Implemented. Not recommended as an input |
| `level_readings_excluded_30d`, `level_quality_worst_30d` | Excluded readings and worst quality flag in the window | Same | Yes | 0.00 | **Medium.** Day D must be clean for every negative but not for positives, so quality flags carry label-process information | Implemented. Not recommended as inputs |
| `level_uses_estimated` | Estimated readings used | Same | Yes | 0.00 | Constant 0 under the primary policy | Not useful under the primary policy |

### 7.7 Proposed features (not implemented; need data or approval)

| Proposed feature | Why | What it needs |
|---|---|---|
| `level_max_30d_minus_warning_m` | Removes gauge identity from the 30-day maximum | Approval (a derivation from existing columns) |
| Rainfall on D−1 | Most recent rain | The IPED rainfall-day convention (**[Unresolved]**). Blocked by the D−2 rule |
| Intra-day level trend from hourly readings, 00:00–08:00 on D | Rising-limb signal | Hourly data exists mainly where labels can be negative, so its missingness is tied to the label: **high risk**. Approval and a design are needed |
| Upstream gauge levels, reservoir storage or releases | Routing and regulation | Data not delivered |
| Forecast rainfall (for example IMD) | Real forecasting skill | Data not delivered; a new source would need approval |
| Dated warning levels | Correct historical thresholds | Revision history from CWC |

### 7.8 Ready for an experiment, or needing data or approval

**Ready**, subject to the population decisions in section 10:
- rainfall and API features;
- `month_sin`, `month_cos` with a June–November population;
- `stage_only`;
- `level_minus_warning_m` and the `level_change_*` features, with an approved missing-value rule.

**Need approval:**
- the missing-value rule;
- whether the exact-08:00 or the API's 36-hour fallback definition is used, for both training and serving;
- static features (identity risk);
- `level_max_30d` relative to warning;
- excluding the count and quality features.

**Need the data owner:**
- `station_type` and `is_regulated` for unknown gauges;
- dated thresholds;
- datum history for the gauges in section 4;
- confirmation of the spikes and flat lines.

## 8. Remaining technical blockers

| # | Blocker | Affected | Options and consequences | Decision |
|---|---|---|---|---|
| T1 | **Missingness of level features encodes the class:** issue-time level is missing for 8.45 % of positives and 0 % of negatives | `level_batch`; any model; the occurrence population | (a) Restrict the population to samples with an eligible 08:00 reading on D. Removes 1,763 positives (8.5 %) and no negatives, but changes the population. (b) Keep NaN but forbid missing indicators and native NaN handling (XGBoost), and impute. LR, RF and XGBoost become comparable, but the remaining NaN pattern may still leak. (c) Report results with and without these samples | Team |
| T2 | **Training and serving definitions differ.** The API `levels.level_features` falls back to a reading up to 36 h old and does not check datum consistency (gauges 585 and 679 in section 3.2). The batch builder uses exact readings and checks datum | `pipeline/levels.py`, `forecast/service.py`, `pipeline/level_batch.py` | (a) Serve with `level_features_batch`: consistent and datum-safe, but no fallback when the 08:00 reading is late. (b) Train with the fallback rule: more coverage, but older readings and datum-unsafe until fixed. (c) Add a datum check to `level_features`: a code change to the serving path, which needs approval | Project guide |
| T3 | Unrecorded datum steps, spikes and flat lines (section 4) | 16 + 9 + 49 gauges; labels and features | Options a–d in `DATUM_SHIFT_SCREENING.md`, section 4 | Data owner, then team |
| T4 | Alias duplicates | 208/294, 562/636 | Deduplicate, weight by 0.5, or keep (`STATION_ALIAS_REVIEW.md`) | Team |
| T5 | Episode crossing at 617 | 5 test samples | `FLOOD_EPISODE_BOUNDARY_REVIEW.md`, section 4 | Team |
| T6 | Stale docstrings (rainfall "D−1"; the alias description in `splits.py`) | Documentation only | Edit once approved; no behaviour changes | Development |

**Already resolved this phase:** the batch level-feature builder that the audit listed as missing now exists and is tested.

## 9. Items requiring data-owner (CWC) confirmation

1. Datum and re-zeroing history for 372 (2005), 370 (2021, 2023), 97 (2019–2021), 836 (2016–2017), 324 (2010), 648, 656, 668, 852, 162 and 421.
2. Dated warning and danger level history for all 137 gauges, starting with 617, 370, 626, 97, 243, 175, 372 and 394. Also whether 243 and 175 really share 126.18 m.
3. Station type and measurement point (pool or river) for 617, 626, 243, 175, 485, 877, 913, 916, 939 and the 41 `unknown` gauges.
4. Confirmation or correction of the readings 243 (2016-01-23, 185.75 m), 617 (2020-11-26, 241.05 m; 2021-12-12, 231.97 m), 885, 877, 319 and 922.
5. Whether the flat-line values (for example 345 at 452.000 m) are readings or placeholders.
6. Whether hourly Manual data before 2014 exists outside this delivery.
7. Why INDOFLOODS has separate ids for 208/294 and 562/636.
8. When the 08:00 reading becomes available operationally.

## 10. Items requiring project-guide or team approval

1. Treatment of the flagged gauges (audit, section 4.4): retain, evaluate separately or temporarily exclude.
2. Training-period option A, B or C (audit, section 6.6).
3. The missing-value rule (T1) and the training/serving feature definition (T2).
4. Canonical station deduplication (T4).
5. Episode-consistent blocks limited to the used blocks (T5).
6. The primary population, June–November.
7. The first-experiment feature set (audit, section 7.2, as revised by section 7.8 here).
8. The issue time (08:00 IST, a working decision) and the IPED rainfall-day convention (D−2 kept).

## 11. Verification

| Check | Result |
|---|---|
| Unit suite | **496 passed, 1 skipped** (468 before this phase, plus 28 new tests). The skip needs the Member 2 Stage 1 handover folder, as before |
| New and related tests (7 files, including the installed-delivery tests) | 134 passed |
| Data integrity check | 26 checks, DATA INTEGRITY VERIFIED |
| `tests/verify_system.py` | **Failed on the first run** because the sandbox Postgres server had stopped (`connection refused` on port 5432). This was an environment problem, not a code failure. After restarting Postgres it **passed** ("ALL AUDIT & END-TO-END VERIFICATION CHECKS PASSED 100%") |
| `npx tsc --noEmit` | 0 errors |
| `next build` | Success |
| Readiness | All 4 results served by the API are identical to the stored `VALIDATION_REPORT.json`; `training_approved` is false |
| Frozen-model hashes (7) | Unchanged: 10c5d9bb, b98e49ca, 0295cd3f, 18d3ecc9, 20fac590, 89222322, ffe2404a |
| CWC data files (17) | 17 of 17 match |
| Models trained, predictions generated | None. `backend/forecast/models` does not exist; both forecast endpoints return `prediction: null` (`model_not_trained`) |
| Labels and targets | Unchanged: no label or target code was edited, and readiness counts are identical |

**Final status: Technical preparation completed – awaiting data-owner verification and team approval.**
