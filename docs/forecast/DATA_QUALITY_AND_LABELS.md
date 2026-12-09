# Data quality policy, gauge-day eligibility and occurrence labels

**Status (2 December 2026):** these rules are implemented and tested, but **no label exists** and nothing has been trained, because no real CWC delivery has been validated.

**Requirements before training starts (per task and horizon):**
1. A real delivery passes `python -m backend.forecast.cwc.validate --write` (observation availability).
2. That task's and horizon's entry in `training_readiness` reaches `requirements_met_pending_review` (see [TRAINING_READINESS.md](TRAINING_READINESS.md)). Occurrence classification and river-level regression are assessed separately.
3. The team has reviewed the reported class or target counts and coverage, and recorded its decision. Code never sets `training_approved`.
4. The team has decided on the 11 datum-suspect gauges.

## 1. Reading quality (`backend/forecast/quality.py`)

| Quality | Primary features and targets | `including_estimated` (separate analysis) |
| --- | --- | --- |
| good | used | used |
| estimated | not used | used; `level_uses_estimated = 1` |
| suspect | not used | not used |
| missing | not used | not used |
| any other code | not used | not used |

Excluded readings are never replaced:
- no interpolation, and no carrying the last value forward;
- a feature that would need an excluded reading is missing (NaN);
- the current level falls back only to an earlier eligible reading within 36 hours;
- a "1 day ago" comparison reading must itself be eligible, and within 12 hours of t − 24 h;
- the 30-day maximum and reading count use eligible readings only;
- `level_readings_excluded_30d` counts the others;
- `level_quality_worst_30d` reports the worst quality seen.

## 2. Gauge-day eligibility (`backend/forecast/cwc/eligibility.py`)

| Field | Values | Meaning |
| --- | --- | --- |
| `coverage_status` | complete / partial / none / quarantined_count_mismatch / no_availability_row | Whether every expected reading arrived, and whether the declared count matches the observed readings present |
| `count_check` | consistent / mismatch / placeholder_counted / rows_exceed_expected / exceeds_expected | Anything but consistent quarantines the day |
| `n_missing_rows` | count | `missing` placeholder rows: expected readings that were not observed. Never counted as received; any placeholder blocks a negative |
| `n_good_at_or_above_warning` | count | Good readings at or above that day's warning level (exceedance evidence) |
| `threshold_status` | ok / missing / ambiguous / no_value | The warning level in force **on that date** (dated thresholds; never the latest value) |
| `datum_status` | ok / unresolved / no_station_record | Whether a reported datum change is still open |
| `eligible_negative` | True / False | Complete, consistent, no placeholder, observed = expected, every reading good, threshold ok, datum ok (`negative_day_reasons`) |
| `eligible_positive_evidence` | True / False | A good reading, consistent counts, threshold ok, datum ok |
| `exclusion_reasons` | text | Why the day is not eligible for negative labels |

`missing_reason` is kept from `availability.csv`; a gap without one is recorded as "not given".

**Counts.** `readings_received` counts observed readings only (numeric level, quality good, estimated or suspect). A `missing` placeholder row is not an observation. The eligibility builder counts `readings_present` the same way, so a placeholder can never make the counts match. If a delivery counts placeholders as received, the day is quarantined as `placeholder_counted`.

| Case | Eligibility | Negative label possible? |
| --- | --- | --- |
| Complete day, all good readings | complete, consistent | yes, if the rest of the window is also clean and below warning |
| Missing placeholder with an availability row (received = observed) | partial, or none if nothing was observed that day | no: unknown |
| Missing placeholder counted as received | quarantined (`placeholder_counted`) | no: unknown |
| Missing observation, no placeholder row | partial, or none if nothing was observed that day | no: unknown |
| Partial coverage | partial | no: unknown |
| Suspect reading | complete, but excluded | no: unknown |
| Estimated reading | complete, but excluded under the primary policy | no under the primary policy; separate analysis only |
| Count mismatch | quarantined (`mismatch`) | no: unknown |
| No availability record | `no_availability_row` (and a validation error) | no: unknown |

## 3. Occurrence labels (`backend/forecast/labels.py`)

For gauge g, issue time t (exactly 08:00 IST) and horizon H (24 or 48), the window is (t, t + H]. No negative may span a change of the day's `datum_reference`.

| Result | Rule |
| --- | --- |
| **Positive (1)** | A reading in the window that is eligible under the policy reaches or exceeds the warning level in force on its date, on a day with consistent counts, an unambiguous threshold and a resolved datum |
| **Negative (0)** | Every IST date the window touches (from D to the window's end date) is eligible for negative labels; the window holds at least one eligible reading; all are below their date's warning level; and no reading in the window was excluded |
| **Unknown (no label)** | Anything else: partial, empty or quarantined coverage; a missing or ambiguous threshold; a suspect, missing or (primary policy) estimated reading; an unresolved datum; a day absent from the eligibility table; or no eligible reading in the window |

Unknown is never negative:
- `training_label()` raises an error for an unknown result;
- `label_many()` drops unknown rows and returns their count;
- tests cover each route to unknown.

Two rules are deliberately conservative:
- **Issue day must be complete.** Day D must be complete even when its 08:00 reading comes before t, because a partial day D can hide a reading inside the window.
- **A suspect exceedance is not a positive.** A suspect reading above warning gives unknown; a good reading above warning gives positive, even next to suspect readings.

## 4. River-level regression is defined elsewhere

This document covers occurrence labels only. The river-level regression target is the next scheduled 08:00 IST Manual reading on D+1 or D+2, same gauge and stream, joined on the exact calendar date (`backend/forecast/targets.py`, `scheduled_pairs`; [CWC_0800_INTEGRATION.md](CWC_0800_INTEGRATION.md)).

The earlier window-maximum target (`labels.level_target`, "maximum level in (t, t + H] minus warning") was **removed** on 3 December 2026, together with the window-maximum columns of the readiness sample table. No pipeline, readiness calculation, API endpoint or training entry point can use it. `test_window_maximum_target_is_gone_and_nothing_can_train_on_it` checks this.

## Tests

`tests/unit/test_forecast_data_quality_and_labels.py` has 58 tests, covering:
- **availability:** coverage gaps, readings without a row, count fields, quarantined mismatches, kept reasons, partial days, partial history, the published table and its hash;
- **thresholds and stations:** station records, threshold gaps, overlaps, datum mismatch, unresolved datum changes, thresholds by date;
- **quality:** every category, and mixed windows;
- **issue time:** the validator, the API (GET and POST) and the UI contract;
- **labels:** positive, negative, eight routes to unknown, excluded readings, suspect exceedances, dated thresholds, the estimated policy, the window edges, and dropping unknowns in batches.

`tests/unit/test_forecast_readiness.py` (52 tests) adds the missing-record cases (each checked so that unknown cannot become negative), the sample-by-sample agreement between the readiness counts and the occurrence label rules, both-class readiness, and the separation of observation availability from training readiness.
