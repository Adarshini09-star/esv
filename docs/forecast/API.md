# Forecasting research API (`/forecast`)

**Router:** `backend/forecast/api.py`. The browser reaches it through the existing proxy at `/api/py/forecast/...`.

In Phase 2 **no model is trained**: the two prediction endpoints answer **503** and never return a number. Every response sets `"live_data": false`. The `/v2` and `/weather` routes are unchanged.

## Input kinds (provenance)

Every input value is returned as `{name, value, unit, kind, source, observed_at, retrieved_at, window, warnings}`. A missing value is `null`, with a warning.
- `observed_at` is the time the value refers to; for a window, the end of the window.
- `retrieved_at` is when TerraSense obtained or processed the source.

| `kind` | Meaning | Status |
| --- | --- | --- |
| `observed_level` | CWC river level from a validated delivery | Unavailable (not received) |
| `historical_rainfall_iped` | IPED daily catchment rainfall, days up to D−1 | Available, 1991–2023 |
| `forecast_rainfall` | A rainfall forecast | **Refused** (422) until a compatibility study with IPED is documented |
| `manual_scenario` | Typed in by a person | Accepted in requests, never labelled as an observation |
| `static_catchment` | INDOFLOODS catchment attribute | Available |
| `station_metadata` | Coordinates, station type, thresholds (context) | Available |
| `calendar` | Derived from the issue time | Available |

## Endpoints

### `GET /forecast/meta`

Returns:
- `status` ("Not trained — river-level data required.");
- `tasks`, `horizons_h` ([24, 48]);
- `models`: for each task and horizon, `trained`, `validated`, `calibrated`, `status`, `metrics` (null), `reason`;
- `observations` status;
- `observation_availability` and `training_readiness`: the same two blocks as `GET /forecast/readiness`;
- `datasets` (name, status, coverage, latest data, note);
- `data_as_of` (artifact build time, IPED last day, INDOFLOODS last event, observations validated time);
- `unavailable_reasons` (codes `observations_unavailable`, `training_not_approved`, `model_not_trained`);
- `definitions` (issue time, rainfall window, splits and gaps);
- `event_frequency_label`, `limitations`.

### `GET /forecast/readiness`

Keeps two states apart:
- `observation_availability`: `available`, `reason`, `validated_at`, `meaning`. Whether a real CWC delivery passed validation and its files still match their hashes. It says nothing about training.
- `training_readiness`: four entries, in this order: occurrence 24 h, occurrence 48 h, level 24 h, level 48 h. Each has `status` (`no_observations` | `blocked` | `requirements_met_pending_review`), `status_text`, `counts` (occurrence: `positive`, `negative`, `unknown`; level: `valid_target`, `usable`, `valid_target_without_current_level`, `unknown`), `by_block`, `coverage` (gauges, stations, independent episodes), `requirements` (each with `met` and its justification), `blockers` and `training_approved` (always `false`).
- `training_approved`: always `false`.
- `models`: the registry. A model is reported as trained only if its model card names a model file that exists and matches the recorded SHA-256, and as validated only if the card also records a passed validation. A card without such a file gives `invalid_model_card`.

Rules: [TRAINING_READINESS.md](TRAINING_READINESS.md).

### `GET /forecast/stations`

The 155 gauges. Each carries:
- station type, `is_regulated`, `stage_only`, `datum_suspect`;
- `station_group` (562 and 636 share one) and `sub_basin`;
- IPED coverage, and the latest recorded flood in 1991–2020.

### `GET /forecast/stations/{gauge_id}/observations?from=YYYY-MM-DD&to=YYYY-MM-DD`

**Today:**
```json
{"gauge_id": "739", "available": false, "code": "observations_unavailable",
 "reason": "No CWC river-level delivery has been received and validated. ...", "readings": [], "kind": "observed_level", "live_data": false}
```

**After a validated delivery:** `available: true`, `validated_at`, `source`, and `readings: [{obs_time, level_m, quality, reading_type}]`, up to 5,000 per call. A missing reading has `level_m: null`. A delivery marked as a test fixture is never served. Unknown gauge: **404** `unknown_station`.

### `GET /forecast/stations/{gauge_id}/baseline`

The historical event frequency for each of the 12 months: `record_years`, `events_started`, `years_with_event`, `share_of_years_with_event`, `events_per_year`. The response also carries `label` ("Historical event frequency — not a validated probability of future flooding."), `definition` and `caveats`. A month with no record years has a `null` share, never 0.

### `GET /forecast/stations/{gauge_id}/inputs?issue_time=YYYY-MM-DDT08:00:00+05:30`

The inputs that exist for that gauge at the issue time, each with provenance. The response's `issue_time` is the validated timestamp, which the page displays. The inputs are:
- 13 rainfall and rainfall-quality values, computed from IPED on request;
- 5 calendar values;
- 24 static values;
- 7 station values;
- 12 river-level values (all `null`, "unavailable").

Rainfall inputs use IPED days up to D−2. With a validated CWC delivery, the river-level inputs are the observed Manual readings at or before t (the exact 08:00 reading of D when it exists), each with its observation time; `level_minus_warning_m` is left empty at a gauge whose datum is unresolved (679). It also returns `warnings`: outside IPED coverage, levels unavailable, datum-suspect or datum-unresolved gauge, regulated station. Rainfall needs the IPED file and `pyarrow`; without them, the values are `null` with the reason. The issue time must be exactly 08:00 IST with an offset (see the issue-time rule below; 422 `invalid_issue_time` otherwise), and its date must fall between 1965 and today.

### `POST /forecast/occurrence` and `POST /forecast/level`

Request (extra fields refused):

```json
{"gauge_id": "739", "issue_time": "2014-08-05T08:00:00+05:30", "horizon_h": 24,
 "mode": "historical_replay", "inputs": []}
```

| Field | Rules |
| --- | --- |
| `gauge_id` | Digits, one of the 155 gauges (404 otherwise) |
| `issue_time` | ISO 8601 **with offset**, equal to **exactly 08:00:00 IST**, not in the future. Otherwise 422 `invalid_issue_time` |
| `horizon_h` | 24 or 48 (422 otherwise) |
| `mode` | `historical_replay` or `scenario`. `current` is refused (422): there is no real-time mode |
| `inputs[]` | Optional `{name, value, unit, kind, source, observed_at}`. `forecast_rainfall` gives 422 `input_kind_not_supported`; `observed_level` gives 422 while no validated delivery exists; in `scenario` mode, typed levels must be `manual_scenario` |

Response today: **503** (`Retry-After: 86400`):

```json
{"detail": "No prediction: river-level observations are unavailable, so this model cannot be trained or run. TerraSense does not invent predictions.",
 "code": "observations_unavailable", "task": "occurrence", "horizon_h": 24, "gauge_id": "739",
 "issue_time": "2014-08-05T08:00:00+05:30", "prediction": null,
 "model": {"status": "not_trained", "trained": false, "validated": false, "calibrated": false, "...": "..."},
 "inputs": ["... the same records as /inputs ..."], "missing_inputs": ["level_m", "..."],
 "warnings": ["River-level inputs are unavailable: no validated CWC observations."],
 "baselines": [{"name": "Historical event frequency (gauge x month)", "available": true, "label": "...", "endpoint": "/forecast/stations/739/baseline"},
               {"name": "Persistence (level above warning at t)", "available": false, "reason": "..."}],
 "live_data": false}
```

The code becomes `model_not_trained` once observations are validated but no model has been trained and validated.

**Later rule for occurrence models:** when a model exists, an occurrence output must be called a `score` until calibration on the validation years passes (`backend/forecast/evaluation.py`, `calibrated()`). Only then may it be returned or shown as a `probability`.

## Issue-time rule

Every request names its issue time, and it must be exactly 08:00:00 IST. This is the working decision of 3 December 2026 (it was 08:30 IST before) and is subject to project-guide approval:

| Example | Result |
| --- | --- |
| `2014-08-05T08:00:00+05:30` | accepted |
| `2014-08-05T02:30:00Z` or `…+00:00` | accepted: the same instant |
| `2014-08-05T08:30:00+05:30` (the old issue time) | 422 |
| `2014-08-05T08:00:00` (no offset) | 422 |
| `2014-08-05` (date only) | 422 |
| `2014-08-05T08:00:00+00:00` (= 13:30 IST) | 422 |
| `2014-08-05T08:00:01+05:30` | 422 |

The validated timestamp is returned as `issue_time` (in +05:30). The rainfall window, the label window (t, t + H] and the page all use it. The check lives in one function, `backend/forecast/issue_time.py`.

## Errors

The errors use the weather API's shape: `{"detail": "<message>", "code": "<code>"}`.
- **Codes:** `unknown_station` (404); `invalid_issue_time`, `invalid_input`, `input_kind_not_supported`, `observations_unavailable` (422); `observations_unavailable`, `model_not_trained` (503).
- **Schema violations:** an extra field, a wrong horizon or an unknown kind return FastAPI's standard 422 list.
