# TerraSense V2: exceedance estimator

**Status:** integrated on 30 November 2026 as an *experimental* research feature. Page: `/predict` ("Exceedance estimator"). API: `/v2/*`.

The V2 model estimates **how far above its warning level a river rose** during a flood event that has already crossed that warning level:

```
Exceedance (m) = Peak Flood Level (m) - Warning Level (m)
```

It is **not** a live system, a forecast or a flood warning. It does not say whether a flood will happen. It uses historical INDOFLOODS records or rainfall figures that a person types in. No live gauge, rainfall or river-level feed is connected.

Related files in this folder:
- [`AUDIT.md`](AUDIT.md): the Phase A audit, written before any change was made;
- [`CHANGELOG.md`](CHANGELOG.md): every new and modified file;
- [`TEST_REPORT.md`](TEST_REPORT.md): commands, results, and what could not be tested.

---

## 1. System architecture

```
Browser (Next.js 15, /predict)
  └─ components/platform/predict-view.tsx ── lib/v2-api.ts ── fetch('/api/py/v2/...')
        │
Next.js route /api/py/[...path]  (existing proxy, unchanged; keeps the backend private)
        │
FastAPI backend/main.py ── include_router(backend/v2/api.py)    prefix /v2
        │
backend/v2/service.py  V2Model  (loaded once, lru_cache)
   ├─ artifacts/xgb_temporal.pkl          unmodified V2 model (SHA-256 10c5d9bb…)
   ├─ artifacts/v2_meta.json              train medians, one-hot categories, excluded columns
   ├─ artifacts/feature_order.json        the 170 training columns, in training order
   ├─ artifacts/station_profiles.csv      155 gauges: static catchment/climate/socio-economic features
   ├─ artifacts/historical_events.csv     4,538 events: date, rainfall T1d–T10d, flag, split, observed values
   ├─ artifacts/reference_predictions.csv saved predictions for 1,289 val+test events (used in tests)
   └─ artifacts/MANIFEST.json             source paths + SHA-256, output hashes, build checks
```

- The artifacts are produced by `python -m backend.v2.build_artifacts <Member-2 handover folder>`. The script copies the model without changing it, checks its hash, and asserts that every static feature is constant for each gauge.
- The existing Stage 8 features are unchanged: the overview, station explorer, analytics, model insights (with the frozen logistic-regression model), reports, the AI assistant and the legacy archive. The V2 code does not import or call the Stage 8 model, and the two models' artifacts stay in separate folders.
- **Station weather** (Open-Meteo, `backend/weather/`, added 1 December 2026) is a separate module. It is shown on `/predict` in its own panel, is never passed to this model, and has no code path into `backend/v2/`. See [`docs/weather/README.md`](../weather/README.md).
- **API keys.** The V2 feature uses no external API and no keys. The AI assistant's Groq key stays in the backend environment and is never sent to the browser.

## 2. Dataset

- **Source.** INDOFLOODS (published flood-event records for Indian gauging stations, 1965–2020). It is joined by Member 1 with catchment morphometry, climate (WorldClim-style bioclimatic variables), land cover, soil, lithology and socio-economic attributes per gauge. Rainfall totals before each event come from EM-Earth, which ends in 2019.
- **Modelling table.** `indofloods_model_ready.parquet`: 4,538 events at 155 gauges. This is the INDOFLOODS 4,548 events minus Member 1's 10 documented exclusions.
- **Partitions (temporal split A, used by the served model).**

  | Split | Years | Events |
  | --- | --- | --- |
  | Train | before 2010 | 3,249 |
  | Validation | 2010–2015 | 692 |
  | Test | 2016 onward | 597 |

- **Split B (gauge-out).** A random 20% of gauges are held out (992 events; 3,546 for training). It is used only to measure performance on unseen gauges.
- **Data-quality issue.** The target is contaminated by gauge datum problems. At 11 gauges, every recorded peak sits more than 2 m above the warning level, and some events are more than 20 m above it. These values are not physically plausible exceedances. There are 170 such "datum-suspect" events in total. See section 7 and `AUDIT.md`.

## 3. Preprocessing

This section reproduces `phase_v2_train.py` exactly. The rebuilt matrices equal the saved `X_train_a / X_val_a / X_test_a` with a maximum absolute difference of 0.0 across all 4,538 rows. The served predictions equal the saved `xgb_pred` values exactly.

1. **Derived date features**
   - `flood_month` and `flood_year` come from the event start date.
   - `flood_season` is derived from the month:
     - Dec, Jan and Feb → Winter;
     - Mar–May → PreMonsoon;
     - Jun–Sep → Monsoon;
     - Oct–Nov → PostMonsoon.
   - `gauge_data_age_days` = event date − the gauge's `Start_date` in `metadata_indofloods.csv`.
2. **Flags**
   - `flag_age_negative` is set when the age is below 0.
   - `flag_precip_zero_T1d` is set when T1d = 0.
   - `flag_precip_extreme_T10d` is set when T10d > 2000 mm.
   - `flag_precip_non_monotonic` is set when any T(i+1) < T(i) − 0.01.
   - `flag_target_extreme` is described in section 4.
3. **Numeric missing values** are imputed with the training medians from `v2_meta.json`. This applies only to static gauge attributes. **Rainfall entered by a user is never imputed.**
4. **Categoricals** (8 columns: Köppen-Geiger climate, land cover, soil, lithology, basin, state, flood season, reliability) are one-hot encoded with the training categories.
   - A missing value becomes "Unknown".
   - An unseen category becomes all zeros (`handle_unknown="ignore"`).
5. **Column order** follows `feature_order.json`, which is the training column order. The service checks the order before every prediction.

## 4. Features

There are 170 model inputs: 119 numeric and 51 one-hot.

| Group | Count | Source at prediction time |
| --- | --- | --- |
| Rainfall before the event, cumulative T1d … T10d (mm) | 10 | The historical record, or **typed in by the user** (scenario mode) |
| Catchment morphometry (stream order, drainage area, relief, stream counts and lengths, ratios …) | 56 | Gauge profile (static) |
| Climate (bioclimatic temperature and precipitation variables) | 19 | Gauge profile (static) |
| Socio-economic (GDP PPP, GDP per capita, HDI by year, night light, road density, urban %, population count and density) | 23 | Gauge profile (static) |
| Location (latitude, longitude, catchment area) | 3 | Gauge profile (static) |
| `flood_month`, `flood_year`, `gauge_data_age_days` | 3 | Event date |
| Flags (5) | 5 | Event date and rainfall; `flag_target_extreme` as below |
| One-hot: climate, land cover, soil, lithology, basin, state, season, reliability | 51 | Gauge profile, plus the season from the date |

**Excluded from the inputs:** EventID, Start Date, GaugeID, split, **Peak Flood Level (m)**, **Warning Level**, Danger Level, river name, Privacy and the target. The API rejects any request that tries to supply a peak or warning level: every request model forbids extra fields.

**`flag_target_extreme`** is derived from the observed target, so it leaks target information. The model was trained with it, so it has to be supplied.
- Historical replay uses the recorded value.
- Scenario mode uses the gauge's value, which is constant at 152 of 155 gauges.
- At the 3 gauges where it varies (372, 852 and 97), the service runs the model with both values and returns the range.
- Its measured effect on any prediction is at most 0.04 m.

## 5. Target

- **Target:** `Exceedance (m)` = Peak Flood Level (m) − Warning Level (m), in metres. It is a regression target. The model is not a classifier and does not output a probability.
- **Distribution:** heavily skewed. On the test set, 305 events fall in 0–1 m, 204 in 1–5 m, 61 in 5–20 m and 27 in 20–141.5 m. The largest values are mostly datum artefacts.
- **Implied peak.** The page also shows an implied peak: warning level + estimate. The warning level is used **only after** the model has run, to put the estimate in context. It is never a model input.

## 6. Model selection and training

These steps were done by the training team (Member 1 / Member 2). They are not retrained here.

- **Candidates:** a constant (dummy) baseline, a Random Forest and XGBoost, all with seed 42.
- **Selection:** on validation MAE. XGBoost scored 4.76 m against 4.89 m for the Random Forest.
- **Served model:** `XGBRegressor` with 300 trees, maximum depth 4 and learning rate 0.05, trained on split A's training years (before 2010). Pickled with xgboost 3.4.1, which is now pinned in `requirements.txt`.
- **Integration choice.** The model is served unchanged. The audit found serious limitations (section 7), but the model is not *unusable*: it loads, its inputs are reproducible, and it reproduces its reported results. Retraining was therefore not justified under the brief.

## 7. Evaluation

**Reported results** (`v2_metrics.json`, recomputed live by `GET /v2/meta` and in `tests/unit/test_v2_model.py`):

| Model | Evaluation | MAE (m) | RMSE (m) | R² | N |
| --- | --- | --- | --- | --- | --- |
| XGBoost (served) | Temporal validation 2010–2015 | 4.7595 | 16.2816 | 0.3888 | 692 |
| XGBoost (served) | **Temporal test 2016+** | **4.1041** | 12.1168 | **0.5438** | 597 |
| Random Forest | Temporal test | 6.0443 | 13.2120 | 0.4576 | 597 |
| Dummy (constant) | Temporal test | 5.6882 | 18.0328 | −0.0103 | 597 |
| XGBoost, gauge-out model (split B) | **Unseen gauges** | **1.8402** | 5.3050 | **−0.1044** | 992 |

The unseen-gauge row comes from a separate model with the same configuration, trained on split B. It measures how the approach generalises to gauges not seen in training. **The served model is the temporal one**, and every one of the 155 gauges appears in its training years.

**Audit findings** (reproduced; details in `AUDIT.md`):
- **R² 0.54 is driven by a few datum-suspect events.** On the 539 datum-consistent test events, R² is **−7.06**.
- **A constant beats the model on plausible events.** On datum-consistent validation events, predicting 0.84 m every time (the median of datum-consistent training events) gives an MAE of **1.12 m**, against the model's **1.46 m**.
- **Segment results.** Within segments, R² is negative: −781 for 0–1 m, −49 for 1–5 m and −3.2 for 5–20 m.
- **Rainfall has little influence.** It accounts for 0.3% of the gain. Moving all rainfall windows from the 10th to the 90th percentile shifts a prediction by a median of +1.05 m.
- **What drives predictions.** They depend mostly on which gauge is chosen, through its static features. This is consistent with the datum effects.

The page shows the headline figure together with these qualifications (the model card on `/predict`).

## 8. Prediction workflow

1. Choose a gauging station: search by name, river or ID. The page shows its warning and danger levels, gauge start date, number of recorded events and any cautions.
2. Choose a mode:
   - **Replay a recorded event.** Pick one of the station's INDOFLOODS events. Its recorded date and rainfall are used. The result shows the observed exceedance, the error and the split (train, validation or test). Training events carry an in-sample warning.
   - **Enter a scenario manually.** Type a start date and all ten cumulative rainfall windows. The inputs are labelled *"Manually entered scenario (not live data, not a measurement)"*. Nothing is pre-filled, and missing values are not filled in.
3. **Validation**, both in the form and on the server:
   - all ten windows are required;
   - values must be finite numbers from 0 to 5,000 mm;
   - windows must be cumulative (non-decreasing);
   - the date must fall in the years 1900–2100;
   - the gauge must exist.
4. **The result shows:**
   - the estimate in metres above the warning level;
   - the implied peak;
   - the constant baseline (0.84 m);
   - the inputs used;
   - warnings, for example:
     - a reservoir or barrage station;
     - datum caution ("not physically meaningful");
     - a year outside 1965–2009, which the model cannot extrapolate;
     - rainfall above the training maximum;
     - a varying `flag_target_extreme`, with the range given;
   - the statement "Not live data. Not a forecast or a flood warning."

## 9. API documentation

All routes are under the FastAPI app, reached through the Next.js proxy at `/api/py/v2/...`. Every response includes `"live_data": false`.

| Method and path | Purpose |
| --- | --- |
| `GET /v2/meta` | Model card: target, inputs and non-inputs, reported metrics, recomputed metrics, baseline, limitations, provenance hashes |
| `GET /v2/stations` | `{stations:[…], count: 155, live_data:false}`, with each station's warning and danger levels, type, cautions and number of events |
| `GET /v2/events?gauge_id=739` | Recorded events at a gauge: event ID, date, split, observed exceedance |
| `POST /v2/predict` | Run the model (body below) |

**Historical replay**

```json
POST /v2/predict
{"mode": "historical_event", "event_id": "739-75"}
```

Abridged response:

```json
{"mode":"historical_event","event_id":"739-75",
 "station":{"gauge_id":"739","station_name":"Anandapur","warning_level_m":37.44,"danger_level_m":38.36,"datum_caution":false,...},
 "inputs":{"start_date":"2014-08-05","rainfall_mm":{"T1d":187.88,...,"T10d":446.6},"source":"INDOFLOODS historical record (antecedent rainfall from EM-Earth via INDOFLOODS)","is_live":false},
 "prediction":{"exceedance_m":1.8264,"implied_peak_level_m":39.266,"units":"metres above the warning level"},
 "observed":{"exceedance_m":3.48,"peak_flood_level_m":40.92,"error_m":-1.6536,"split":"val"},
 "baseline":{"constant_median_exceedance_m":0.84,...},
 "warnings":["Year 2014 is outside the training period (1965-2009); ...", "..."],
 "live_data":false}
```

**Manual scenario**

```json
POST /v2/predict
{"mode": "scenario", "gauge_id": "739", "start_date": "2005-08-10",
 "rainfall_mm": {"T1d":12,"T2d":24,"T3d":36,"T4d":48,"T5d":60,"T6d":72,"T7d":84,"T8d":96,"T9d":108,"T10d":120}}
```

The response has the same shape, with `inputs.source = "Manually entered scenario (not live data, not a measurement)"` and no `observed` block. At gauges 372, 852 and 97, `prediction.range_m` is added.

**Errors.** Every error returns a readable `detail` field. For schema errors (such as an extra field), FastAPI's standard list of field errors is returned, for example `extra_forbidden` on `peak_flood_level_m`.

| Status | When | Example `detail` |
| --- | --- | --- |
| 422 | Invalid or missing input, unknown mode, extra field (such as a peak level) | `All ten rainfall windows are required; missing: T2d, … Missing rainfall is not filled in.` |
| 404 | Unknown gauge or event | `Gauge 99999 is not one of the 155 INDOFLOODS gauges the V2 model was trained on.` |
| 503 | Model artifacts missing, unreadable or with a mismatched feature order | `V2 model artifacts could not be loaded: …` |

## 10. Limitations

- **Not live, not a forecast.**
  - No real-time data source is connected. EM-Earth rainfall ends in 2019, and Central Water Commission (CWC) live data was never obtained.
  - A scenario is a "what if" on typed-in numbers.
  - The tool cannot tell whether a flood will occur. It assumes the warning level has already been crossed.
- **Accuracy is weak on plausible events.**
  - On datum-consistent events, the model is worse than predicting a constant 0.84 m.
  - The reported R² of 0.54 depends on datum-suspect extremes.
- **Datum artefacts.** Some recorded exceedances (above 20 m, or every event above 2 m at 11 gauges) reflect gauge datum differences, not real water depth. The page warns at those gauges.
- **Rainfall sensitivity is small.** Estimates are driven mainly by the station, so changing the rainfall moves them only slightly.
- **Extrapolation.**
  - Trees do not extrapolate. Years after 2009 are treated like the last training years.
  - Rainfall above the training maximum is flagged.
- **In-sample events.** Replaying a training event (before 2010) is in-sample, and the page says so.
- **Target leakage.** `flag_target_extreme` is derived from the observed peak. Its effect is at most 0.04 m.
- **Station types.** At reservoir and barrage gauges, levels are regulated, and the page warns at those gauges.
- **Coverage.** Only the 155 INDOFLOODS gauges are covered. The model does not apply to other locations.

## 11. Future work

- Correct or exclude datum-suspect gauges and events, then retrain and re-evaluate. Report results on datum-consistent events as the headline figures.
- Remove `flag_target_extreme` (it leaks the target) and retrain.
- Evaluate against simple baselines per gauge, such as the gauge's median exceedance.
- Add uncertainty: quantile models or conformal intervals.
- Connect a real, documented rainfall or river-level source (such as IMD gridded rainfall or CWC), with provenance and freshness shown. Only then could any data be called "current". It would still not be live forecasting without further validation.
- Add a monitoring hook that recomputes the reported metrics on each deployment. This is already done in the tests.

## 12. Demo instructions

**Windows** (the team's machine, in `C:\Users\Adarshini\terrasense\terrasense-stage8-work`):

```bat
.venv\Scripts\activate
pip install xgboost==3.4.1          & rem new dependency; start.bat also installs requirements.txt
start.bat                            & rem FastAPI on 127.0.0.1:8000, web app on localhost:3000
```

Then follow this walkthrough (about 3 minutes):

1. Open `http://localhost:3000/predict`, or choose **Exceedance estimator** in the top navigation.
2. Point out the model card. It shows the headline R² 0.54 and MAE 4.10 m, then the honest figures: R² −7.06 on datum-consistent events, 1.46 m against 1.12 m for a constant, and R² −0.10 at unseen gauges.
3. Search **Anandapur** and choose it (gauge 739). Choose **Replay a recorded event**, then event **739-75**, then **Run estimate**.
   - Expected result: **1.83 m** above the warning level, against **3.48 m** observed. It is a validation event, with a warning that the year is outside the training period.
4. Choose **Enter a scenario manually**. Type a date, such as 2005-08-10, and ten cumulative rainfall values, such as 12, 24, …, 120. Then choose **Run estimate**.
   - The result is labelled *manually entered, not live data*.
   - Try a negative value or a decreasing total to show the validation.
5. Choose **Yelli** (gauge 679) to show a datum-caution warning.

Quick API check: `curl -X POST localhost:8000/v2/predict -H "content-type: application/json" -d "{\"mode\":\"historical_event\",\"event_id\":\"739-75\"}"`

**To rebuild the artifacts from the handover** (not needed for the demo): `python -m backend.v2.build_artifacts <path to TERRASENSE_MEMBER2_STAGE1_HANDOVER>`. This needs pyarrow, to read the parquet files.
