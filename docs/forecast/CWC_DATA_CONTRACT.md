# CWC river-level data contract

This is the dataset both forecasting models depend on. Nothing in it has been received yet.
- **Request:** daily water levels for the 155 INDOFLOODS gauges, **1991-01-01 to 2020-12-31**.
- **Separate question:** whether historical **hourly monsoon** readings can be provided.
- **How the request is made:** the team sends it through the project guide and college ([request text](CWC_DATA_REQUEST.md)).
- **Validation:** the delivery is checked by `backend/forecast/cwc/validate.py` before anything in TerraSense can use it ([receiving guide](CWC_RECEIVING_GUIDE.md)).

The contract is defined in code, in `backend/forecast/cwc/schema.py`. This page, the JSON schema (`data/cwc/schema/cwc_contract.schema.json`) and the header-only templates (`data/cwc/templates/`) are all generated from that file:

```powershell
python -m backend.forecast.cwc.schema --markdown
python -m backend.forecast.cwc.schema --templates
```

## Files in a delivery

| File | Required | One row per |
| --- | --- | --- |
| `delivery.json` | yes | delivery: source, licence, delivery date, period, contact, notes |
| `stations.csv` | yes | gauge: CWC station code, datum, datum changes |
| `observations.csv` | yes | reading (or a missing reading): time with UTC offset, level, quality |
| `availability.csv` | yes | gauge and day: readings expected and received, reason for any gap |
| `thresholds.csv` | yes | gauge and period: warning and danger levels with effective dates |
| `hourly_observations.csv` | no | hourly monsoon reading, if CWC can provide them (same columns, `reading_type = hourly`) |
| `telemetry_observations.csv` | no | reading of a second stream (e.g. CWC Telemetry), same columns, `reading_type = hourly`. Validated and hashed, but **never** used for eligibility, labels, targets or features: streams are never mixed |

**Parquet.** Any of these tables may be delivered as Parquet with the same stem (e.g. `hourly_observations.parquet`), for deliveries with millions of readings. The validator applies the same checks. Publishing copies a validated Parquet file byte for byte, and the derived `gauge_day_eligibility` is then written as Parquet too.

**Optional availability columns** (added 3 December 2026 for the NWDP delivery):
- `datum_reference`: the datum metadata recorded that day, `mixed` if the day has more than one. When `stations.csv` says `datum_changes = recorded per day ...`, the datum is judged per day, and no label window or target pair may span two different values.
- `expected_basis`: who set `readings_expected`. For the NWDP delivery it is a TerraSense completeness rule (24 on-the-hour readings plus any off-hour reading recorded), not a CWC schedule.

**Plausibility.** A good reading more than 60 m from the INDOFLOODS warning level is a validation error ("datum or unit problem"). Readings already marked suspect are exempt. A gauge whose `datum_changes` starts with `UNRESOLVED` gets a warning instead, and gives no warning-threshold labels.

The CWC National Water Data Portal delivery of 3 December 2026 and how it was converted are described in [CWC_0800_INTEGRATION.md](CWC_0800_INTEGRATION.md).

## Data dictionary

### `stations.csv`

| Column | Type | Required | Unit | Description |
| --- | --- | --- | --- | --- |
| `gauge_id` | string | yes | - | INDOFLOODS gauge number (e.g. 739). Must be one of the 155 INDOFLOODS gauges. |
| `cwc_station_code` | string | yes | - | CWC's own station code (as used on India-WRIS or in CWC registers). |
| `station_name` | string | yes | - | Station name as given by CWC. |
| `river` | string | no | - | River / tributary. |
| `latitude` | float | no | degrees N | Station latitude as given by CWC (used to cross-check the INDOFLOODS coordinates). |
| `longitude` | float | no | degrees E | Station longitude as given by CWC. |
| `datum` | string | yes | - | Gauge datum the levels refer to (e.g. 'GTS', 'local gauge zero 245.00 m above MSL'). |
| `datum_changes` | string | no | - | Any datum change with its date, or 'none known'. |
| `station_type` | string | no | - | River gauge, dam, barrage or reservoir, if CWC records it. |

### `observations.csv`

| Column | Type | Required | Unit | Description |
| --- | --- | --- | --- | --- |
| `gauge_id` | string | yes | - | INDOFLOODS gauge number. |
| `cwc_station_code` | string | yes | - | CWC station code (must match stations.csv). |
| `obs_time` | datetime_tz | yes | ISO 8601 with UTC offset | Time of the reading, e.g. 2005-08-10T08:00:00+05:30. For a daily summary: the end of the day it summarises. |
| `obs_date` | date | yes | YYYY-MM-DD (IST) | The date of the reading in IST (redundant check on obs_time). |
| `level_m` | float | no | m above the gauge datum | Water level. Empty only when quality is 'missing'. |
| `reading_type` | enum | yes | - | What the value is. Allowed: `single_reading`, `daily_mean`, `daily_max`, `hourly`. |
| `quality` | enum | yes | - | Data-quality indicator from CWC, mapped to these four values (keep CWC's original code in quality_source). Allowed: `good`, `estimated`, `suspect`, `missing`. |
| `quality_source` | string | no | - | CWC's original quality code or remark, unchanged. |
| `remark` | string | no | - | Free text from CWC (e.g. gauge washed away). |

### `availability.csv`

| Column | Type | Required | Unit | Description |
| --- | --- | --- | --- | --- |
| `gauge_id` | string | yes | - | INDOFLOODS gauge number. |
| `date` | date | yes | YYYY-MM-DD (IST) | One row per day in the requested period. |
| `readings_expected` | int | yes | count | Readings CWC normally takes that day (e.g. 1, 3, or 24 in monsoon). |
| `readings_received` | int | yes | count | OBSERVED readings delivered for that day: rows with a numeric level_m and quality good, estimated or suspect. Do NOT count placeholder rows with quality = missing; they record expected readings that were not observed. |
| `missing_reason` | string | no | - | Why readings are missing (not observed, instrument fault, not digitised...). |

#### Meaning of the two counts

- `readings_expected`: the readings CWC schedules for that gauge-day.
- `readings_received`: the readings actually **observed**, i.e. rows in the observations file(s) with a numeric `level_m` and quality `good`, `estimated` or `suspect`.
- A placeholder row (`quality = missing`, empty `level_m`) records an expected reading that was **not** observed. It is optional, and it is **never** counted in `readings_received`.

Example: 3 readings expected; 2 observed; 1 lost and sent as a placeholder row. The correct row is `readings_expected = 3, readings_received = 2`. If the placeholder is counted (`readings_received = 3`), the validator detects it (`count_check = placeholder_counted`) and quarantines the day. A placeholder can never make a day complete.

### `thresholds.csv`

| Column | Type | Required | Unit | Description |
| --- | --- | --- | --- | --- |
| `gauge_id` | string | yes | - | INDOFLOODS gauge number. |
| `cwc_station_code` | string | yes | - | CWC station code. |
| `warning_level_m` | float | yes | m above the gauge datum | Warning level in force during the period below. |
| `danger_level_m` | float | no | m above the gauge datum | Danger level in force during the period below. |
| `highest_flood_level_m` | float | no | m above the gauge datum | Highest flood level on record, with its date in remark if known. |
| `datum` | string | yes | - | Datum of these levels (must match the observations). |
| `effective_from` | date | yes | YYYY-MM-DD | First day these levels applied. |
| `effective_to` | date | no | YYYY-MM-DD | Last day they applied; empty if still in force. |
| `remark` | string | no | - | Reason for a revision, if known. |

### `delivery.json`

| Field | Meaning |
| --- | --- |
| `source` | Organisation and system the data came from (e.g. 'Central Water Commission, India-WRIS download'). |
| `licence` | Terms of use as stated by the provider, including any redistribution limits. |
| `provided_to` | Who received it (project guide / college). |
| `delivered_on` | Date received (YYYY-MM-DD). |
| `period` | Period covered, e.g. '1991-01-01 to 2020-12-31'. |
| `contact` | Provider contact or request reference number. |
| `notes` | Anything the provider said about methods, units, datums or gaps. |

## Validation rules

A delivery is published to `data/cwc/validated/` only if there are **no errors**. Warnings are recorded and published with the data. Received files are never modified.

| Check | Result if it fails |
| --- | --- |
| All required files and columns present; required values non-empty | error |
| `delivery.json` has source, licence, delivery date and period | error |
| `delivery.json` mentions test, synthetic, simulated, dummy, fake, example or fixture data | error (only real observations pass) |
| `gauge_id` is one of the 155 INDOFLOODS gauges, and is unique in `stations.csv` | error |
| `cwc_station_code` matches `stations.csv` on every row | error |
| `obs_time` is ISO 8601 **with a UTC offset** (e.g. `+05:30`), and `obs_date` is its IST date | error |
| No readings dated in the future | error |
| `level_m` is a finite number, or empty only when `quality = missing` | error |
| `quality` is one of good, estimated, suspect, missing; `reading_type` is one of the four allowed values | error |
| No duplicated (gauge, time, reading type) | error |
| Level within 60 m of the INDOFLOODS warning level (catches datum or unit errors) | error |
| Threshold periods: `effective_from` is a date, no `effective_to` before `effective_from`, no overlapping periods per gauge | error |
| Threshold datum matches the gauge datum in `stations.csv` | error |
| Readings outside 1991–2020 | warning (kept) |
| CWC coordinates more than 0.05° from INDOFLOODS | warning |
| Latest warning level differs from INDOFLOODS | warning (reported by gauge) |
| Every gauge in observations, availability and thresholds has a record in `stations.csv` | error |
| `availability.csv` lists **every day** from each gauge's first to last observation date (unobserved days with `readings_received = 0`) | error |
| Every gauge-day with readings has an availability row; `date` is YYYY-MM-DD; no duplicated (gauge, date) | error |
| `readings_expected` and `readings_received` are whole numbers ≥ 0, and received ≤ expected | error |
| `readings_received` differs from the observed readings present | **quarantine**: the gauge-day is excluded from labels and features (`coverage_status = quarantined_count_mismatch`, `count_check = mismatch`), and listed in the report |
| `readings_received` equals observed readings plus `missing` placeholder rows (placeholders counted as received) | **quarantine** (`count_check = placeholder_counted`), with a warning to correct `availability.csv` |
| Observed readings plus placeholder rows exceed `readings_expected` | **quarantine** (`count_check = rows_exceed_expected`) |
| A gap (received < expected) with no `missing_reason` | warning; recorded as "not given" |
| A gauge-day with no warning level in force, or more than one | warning; the day cannot be labelled (`threshold_status`) |
| `datum_changes` reports a change that has not been reconciled | warning; the gauge's days cannot be labelled (`datum_status = unresolved`) |
| Gauges missing from the delivery | listed in the report |

## Gauge-day eligibility

The validator builds `gauge_day_eligibility.csv` (`backend/forecast/cwc/eligibility.py`), one row per gauge and IST date. It holds:
- the expected, declared and present reading counts;
- counts by quality;
- the missing reason;
- `count_check`, `coverage_status`, `threshold_status` (with the warning level in force that day) and `datum_status`;
- `eligible_negative`, `eligible_positive_evidence` and `exclusion_reasons`.

A day is eligible for **negative labels** only if all of the following hold (one rule, `negative_day_reasons` in `eligibility.py`, used by the table, the labels, the level targets and the readiness counts):
- coverage is `complete` and `count_check` is `consistent`;
- there is no `missing` placeholder row (`n_missing_rows = 0`);
- the observed readings equal `readings_expected` (at least one reading was expected);
- no reading is suspect;
- no reading is estimated (under the primary policy);
- every expected reading is usable under the quality policy (good; good or estimated in the separate analysis);
- exactly one warning level is in force;
- the datum is resolved.

Nothing assumes that every day of 1991–2020 was observed: only the days in the delivery are judged. Labels and training read eligibility from this table only, through `backend/forecast/observations.py`, `eligibility()`.

**Observation availability is not training readiness.** `VALIDATION_REPORT.json` keeps them apart:
- `passed` and `observation_availability`: the delivery passed the structural and data-quality checks (and, once published, its hashes are checked on every read);
- `training_readiness`: four entries (occurrence classification and river-level regression, 24 h and 48 h), each with class or target counts, coverage by gauge, station, independent episode and split block, the documented requirements and whether each is met (`backend/forecast/readiness.py`, `docs/forecast/TRAINING_READINESS.md`);
- `training_approved`: always `false`. Code never approves training; the team reviews the counts.

A test fixture is always `blocked`.

After publication, `VALIDATION_REPORT.json` records the SHA-256 of every received and validated file. If a validated file is later edited, the application stops serving the data until the delivery is validated again.
