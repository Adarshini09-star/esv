# Training readiness

**Status (3 December 2026):** the CWC NWDP Manual stream (137 of 155 gauges) is validated. All four tasks reach `requirements_met_pending_review`. That status means only that the documented minimums are met; it does not approve training. Nothing has been trained and no prediction is made. The counts and the points for the team's review are in [CWC_0800_INTEGRATION.md](CWC_0800_INTEGRATION.md) and in each entry's `review_notes`.

## Two states, kept apart

| State | Question | Where |
| --- | --- | --- |
| A. Observation availability | Did a real CWC delivery pass the structural and data-quality checks, and do its files still match their recorded hashes? | `observations.status()`, `VALIDATION_REPORT.json` → `passed`, `observation_availability` |
| B. Training readiness | Do the validated observations support this task at this horizon? | `readiness.py`, `observations.training_readiness()`, `VALIDATION_REPORT.json` → `training_readiness`, `GET /forecast/readiness` |

A yes to A does not mean a yes to B. B is assessed separately for:
- occurrence classification, 24 h;
- occurrence classification, 48 h;
- river-level regression, 24 h;
- river-level regression, 48 h.

A dataset can meet one task's requirements and not the other's. For example, a series with only the scheduled 08:00 reading gives valid river-level pairs, but it can never give a negative occurrence label, because the hours in between were not observed.

## Statuses

| Status | Meaning |
| --- | --- |
| `no_observations` | No validated, hash-intact, real delivery (or a report from an older validator that was never assessed per task) |
| `blocked` | At least one requirement below is not met; `blockers` lists them. A test fixture is always blocked |
| `requirements_met_pending_review` | Every documented minimum is met. The team must still review the counts and coverage and record its decision |

`training_approved` is always `false`. Code never approves training.

## How samples are counted

- The sample unit is (gauge, issue day D): issue time 08:00 IST on D, window (t, t + H].
- **Occurrence:** positive, negative or unknown by exactly the rules in `labels.occurrence_label` ([DATA_QUALITY_AND_LABELS.md](DATA_QUALITY_AND_LABELS.md)). Unknown is reported as its own count. It is never counted as either class.
- **River level:** the scheduled 08:00 pair from `targets.scheduled_pairs`. Origin: the good Manual reading at exactly 08:00 on D. Target: the good Manual reading at exactly 08:00 on D + H/24. Both are in the same stream, with the same `datum_reference`, joined on the exact calendar date and never by row shifting, and IPED rainfall must exist for D − 2. Each excluded candidate keeps its first failing reason: `origin_missing`, `origin_quality`, `target_missing`, `target_quality`, `stream_mismatch`, `datum` or `rainfall_unavailable`.
- **Rainfall:** an occurrence label whose issue day has no IPED rainfall (after 2023) is counted as `labelled_but_no_rainfall`, never as a class.
- `readiness.assess_samples` is a vectorised version of those functions. Tests compare the two sample by sample on randomised fixtures, for both horizons and both quality policies.
- **Independent episodes:** positive samples at one physical station (`station_group`, so gauges 562 and 636 count once) whose windows overlap or touch (issue days at most H/24 days apart) share observations, so they form one episode.
- **Blocks:** the split framework's train (1991–2010), validation (2011–2015) and test (2016–2020) blocks. Samples in the 30-day gaps are reported as `gap`.

## Requirements and why

No number is used without a reason. The only numbers below are 1, the minimum for a class or block to exist, and 2, the smallest count at which "across gauges" or "across episodes" means anything. Whether the real counts are adequate beyond these minimums is a scientific judgement. The team makes it from the reported counts; it is not hidden in a threshold.

### Occurrence classification

| Requirement | Why |
| --- | --- |
| A real CWC delivery passed validation and its hashes match | Labels come only from validated observations; fixtures never count |
| At least 1 eligible positive | A classifier cannot be trained or evaluated without the positive class. A positive needs a good reading at or above that day's warning level, on a day with consistent counts, an unambiguous threshold and a resolved datum |
| At least 1 eligible negative | Negatives need every touched gauge-day complete and clean; unknown is never negative |
| Positives and negatives in each of train, validation and test | Model selection uses validation and the final report uses test; precision, recall and PR-AUC are undefined in a block without a class |
| Training positives from at least 2 independent episodes and 2 physical stations | With 1, every positive shares one hydrograph, so there is no representation across episodes or gauges |
| Training negatives from at least 2 physical stations | Same reasoning |

### River-level regression

| Requirement | Why |
| --- | --- |
| A real CWC delivery passed validation and its hashes match | Same as above |
| At least 1 sample with a valid target and a current-level input | The target is the next scheduled 08:00 reading and the current level is the exact 08:00 reading on D; persistence and the model need both |
| Usable samples in each of train, validation and test | Fitting, selection and the final report each need data |
| Training samples from at least 2 physical stations | Representation across gauges |
| Validation and test each have at least 1 usable sample whose target is no more than 1 m below the warning level (or above it) | The registered "near-warning MAE" (`evaluation.regression_metrics`, `near_warning_m = 1.0`) is undefined without them |

## What is reported

Each entry in `training_readiness` reports:
- `counts`: for occurrence, positive, negative and unknown; for level, valid targets, usable samples, valid targets without a current level, and unknown;
- `by_block`: counts per block, including positive episodes per block;
- `coverage`: gauges, physical stations and independent episodes for each class, plus the training-block diversity;
- `requirements`: each requirement, its justification, and whether it is met;
- `blockers`.

## Remaining data requirements before any training

1. A real CWC delivery (daily levels for the 155 gauges, 1991–2020, with availability, dated thresholds and station records) that passes `python -m backend.forecast.cwc.validate --write`.
2. For each task and horizon to be trained, its entry reaching `requirements_met_pending_review`.
3. A team review of the reported class counts, coverage across gauges and independent episodes, and the unknown share, recorded with the decision.
4. A decision on the 11 datum-suspect gauges and the regulated stations.
