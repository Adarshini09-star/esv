# Station alias review

**Date:** 3 December 2026
**Scope:** review and proposal only. No gauge id was deleted. No dataset, label, grouping, split or readiness result was changed.
**Tools:** `backend/forecast/cwc/aliases.py`, report-only and opt-in, with tests in `tests/unit/test_alias_and_episode_review.py`.
**Proposal file:** `docs/forecast/CANONICAL_STATION_MAP_PROPOSAL.csv`. Every row has status `proposed`.

**Labels used below:**
- **[Confirmed]**: a fact in the data.
- **[Assumption]**: not yet verified.
- **[Recommendation]**: a proposed action, not applied.

## 1. What was compared

**Metadata:**
- `backend/forecast/artifacts/station_catalog.csv`: station_group, type, record period, thresholds;
- `backend/research/data/stations.csv`: names, coordinates, Stage 6 typing;
- `data/cwc/validated/stations.csv` and `thresholds.csv`: CWC code, datum, thresholds;
- `backend/forecast/artifacts/static_features.csv`: catchment attributes.

**Data:**
- validated Manual 08:00 readings (`observations.parquet`), hourly Manual readings (`hourly_observations.parquet`) and Telemetry (`telemetry_observations.parquet`);
- the gauge-day eligibility table;
- the IPED catchment rainfall.

**Samples:**
- the 24 h and 48 h occurrence samples, recomputed exactly as `readiness.assess_samples` does;
- the river-level pairs from `targets.scheduled_pairs`, via the new batch builder.

A data-wide check (`aliases.identical_series` over all 08:00 Manual series) finds **exactly two** identical pairs: 208/294 (3,790 readings) and 562/636 (3,707 readings).

## 2. Findings per pair

### 2.1 208 / 294: Nanipalsan, Damanganga (Gujarat)

| Question | Finding |
|---|---|
| Same physical station? | **[Confirmed] Yes, on all delivered evidence.** Same CWC code (`NWDP:nanipalsan`), identical coordinates (20.2028 N, 73.2811 E), same river and basin. The name is spelt "Nanipalsan" for 208 and "Nanipalson" for 294 |
| Observations identical? | **[Confirmed] Identical.** 3,790 of 3,790 Manual 08:00 rows and 50,721 of 50,721 hourly rows (2014-06-01 to 2026-12-01) match in time, level, quality, datum reference and source file. Neither id has Telemetry. The eligibility tables (4,567 days) are identical |
| Thresholds and metadata agree? | **Thresholds yes:** warning 101.0 m, danger 102.0 m, effective from 2014-06-01. Static attributes and IPED rainfall are identical. **Metadata differs in two places:** the catalog type is `river` for 208 and `unknown` for 294, and the INDOFLOODS record periods differ (208: 1983-10-01 to 2019-08-20; 294: 2019-02-05 to 2020-05-27). Both carry the documented datum change `rl_zero 0 → 95` |
| Duplicate samples? | **[Confirmed] Yes.** Occurrence 24 h: 1,312 issue days labelled at both ids (validation 302, test 634, outside 376). Level 24 h: 2,816 valid pairs duplicated (validation 305, test 1,443, outside 1,068). There are none in the training block, because the CWC series starts in 2014 |
| INDOFLOODS events | They differ: 208 has 22 events and 294 has 1 (`event_frequency.csv`). INDOFLOODS kept the two ids as separate records |

### 2.2 562 / 636: Gopalkheda, Purna (Tapi basin, Maharashtra)

| Question | Finding |
|---|---|
| Same physical station? | **[Confirmed] Yes, on all delivered evidence.** Same CWC code (`NWDP:gopalkheda`), identical coordinates (20.8742 N, 76.9897 E), same river. The catalog name is "Purna at gopalkheda" for 562 and "Gopalkheda" for 636 |
| Observations identical? | **[Confirmed] Identical.** 3,707 of 3,707 Manual 08:00 rows and 51,655 of 51,655 hourly rows (2014-06-01 to 2026-11-13). There is no Telemetry. The eligibility tables (4,549 days) are identical |
| Thresholds and metadata agree? | **Yes:** warning 245.0 m; danger level missing for both, a known gap in the source. Both have the same type (`river`), static attributes and IPED rainfall. INDOFLOODS record periods: 562 runs 1977-06-01 to 2020-05-27, 636 runs 1977-06-01 to 2019-08-20 |
| Duplicate samples? | **[Confirmed] Yes.** Occurrence 24 h: 1,405 duplicated issue days (validation 298, test 736, outside 371). Level 24 h: 2,791 valid pairs duplicated (validation 305, test 1,423, outside 1,063) |
| INDOFLOODS events | They differ: 562 has 47 events and 636 has 50 |
| Screening | Both ids show the same suspected, non-sustained shifts (2022-09 and 2023-12) and the same 6 spikes (`DATUM_SHIFT_SCREENING.md`). These are one finding, not two |

### 2.3 The other three catalog groups

| Group | Ids | Finding |
|---|---|---|
| 1013 | 1013, 1042 (Mathabhanga, West Bengal) | Same coordinates and thresholds. **No CWC readings delivered** for either id, so there are no samples |
| 1056 | 1056, 1100 (Katwa) | Same. No CWC readings |
| 1085 | 1020, 1085 (Harinkhola / Mundeswari) | Same. No CWC readings |

`splits.py` describes the grouping as "562 and 636 are one station; 4 other duplicate pairs and 8 neighbouring stations". The catalog actually contains these 5 two-gauge groups. **[Recommendation]** Correct the docstring once the team confirms the intended grouping. It is not changed here.

## 3. Effects on the current populations

**Grouping:**
- Every split helper uses `station_group`, so the two ids of an alias pair always land in the same block and the same holdout. This is **[Confirmed]** by the code (`splits.holdout_groups` and `readiness` grouping).
- There is no leakage across splits from aliases.

**Weighting:**
- Each alias sample appears twice, which doubles the weight of two stations in fitting and in the metrics.
- They make up 2.4 % of validation occurrence labels (600 of 24,653) and 1.4 % of test labels (1,370 of 95,252).
- For level regression the share is 1.1 % of validation usable pairs (610 of 56,979) and 1.6 % of test (2,866 of 180,973).

**Readiness counts:**
- Sample counts include both copies. Station counts (`stations` = station_group) already count each pair once. For example, positive "gauges" 131 against "stations" 129.

**Episodes:**
- `readiness._episodes` groups by station_group, so a flood at Gopalkheda is one episode across 562 and 636. **[Confirmed]** by the unit test `test_aliases_in_one_station_group_form_one_episode`.

## 4. Proposed representation of physical-station identity

**[Recommendation]** For team approval:
1. **Keep both original ids everywhere they appear.** INDOFLOODS events, V2 data and the API all use them.
2. **Add one canonical id per physical CWC series** (`CANONICAL_STATION_MAP_PROPOSAL.csv`):
   - 294 → 208, chosen for the longer INDOFLOODS record and its `river` type;
   - 636 → 562, chosen for the longer INDOFLOODS end date.
   - For the three groups without CWC data, the catalog's station_group is kept as the canonical id.
3. **In training and evaluation populations, keep one row per (canonical id, issue date)**, using `aliases.dedupe_samples(samples, mapping)`. It applies only rows marked `approved` and returns a new frame, so it changes nothing today.
4. **Keep `station_group` as the grouping key** for splits, holdouts and episodes. It already equals the canonical id for these pairs.

**Options:**

| Option | Consequence |
|---|---|
| A. Deduplicate to the canonical id (recommended) | Removes double counting. Readiness sample counts would fall by the duplicates: for example, 24 h occurrence validation by 600 and test by 1,370. The readiness assessment would need re-running and the counts re-recording. Station counts are unchanged |
| B. Keep both rows and weight each by 0.5 | The same effect on fitting. Every metric must apply the weights, and duplicates remain easy to mishandle |
| C. Keep as is | No change, with a small but systematic double weighting of two stations |

**Data-owner questions:**
- Why do INDOFLOODS ids 208/294 and 562/636 exist separately? A re-sited gauge or a renumbering?
- Is the 294 type "unknown" an INDOFLOODS artefact?

The decision is pending. Nothing has been applied.
