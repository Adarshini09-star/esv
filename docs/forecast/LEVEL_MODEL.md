# 24-hour river-level model

**Version:** `level_24h_v1`, trained 4 December 2026. **Use:** research, past dates only. Not for flood warnings.

For presenting the model (metrics explained, limitations, likely questions): [../MODEL_LIMITATIONS_AND_PRESENTATION_GUIDE.md](../MODEL_LIMITATIONS_AND_PRESENTATION_GUIDE.md).

**What it predicts:** the river level at the next 08:00 IST manual reading, 24 hours after the issue time. One reading, not the highest level of the day.

## Result

Tested once on 2016–2020 (167,921 readings, 124 stations), which played no part in choosing the model.

| Average error (MAE) | Model | Assume no change | Better by |
|---|---:|---:|---:|
| **All stations** | **0.173 m** | 0.182 m | **5.3%** |
| Near or above the warning level | 0.317 m | 0.315 m | −0.5% |
| Datum-consistent stations and days | 0.161 m | 0.172 m | 6.0% |
| Stations never seen in training | 0.160 m | 0.162 m | 1.0% |
| Rivers | 0.170 m | 0.180 m | 6.0% |
| Reservoirs | 0.130 m | 0.128 m | −2.2% |

Also on the test years: RMSE 0.825 m (no change: 0.834 m); continuing the last day's trend: MAE 0.262 m; the usual level for the month: 1.10 m, at the quarter of samples where it exists.

**How to read this**
- The gain is **real but small**, and spread out: 109 of 124 stations improve, and the five worst stations make 11% of the total error.
- **Near the warning level it adds nothing.** That is the main reason it must not be used for warnings.
- R² of the level is 0.99999, which only shows that stations sit at different heights. The model explains about **2.3% of the day-to-day change**.

## Method

| Step | Choice |
|---|---|
| Samples | Valid pairs from `targets.scheduled_pairs`, unchanged. Alias stations 294 and 636 dropped, because they repeat 208 and 562 |
| Target | Change from today's 08:00 reading; the level is that reading plus the change |
| Inputs (25) | Recent level changes, level against the warning level, how volatile the river has been, rain up to two days before, season, and catchment descriptors |
| Never inputs | Station id, coordinates, absolute level, year, reading counts, quality flags |
| Split | 1991–2010 fit, 2011–2015 choose, 2016–2020 test, 30-day gaps |
| Final fit | Refitted on 1991–2015 at the chosen size, excluding datum-suspect stations |

**Choosing the model.** The pass rule was fixed first: at least 5% better than no change on validation, no worse near the warning level, and better at half the stations.
- **Round 1** (8 candidates): failed the near-warning part, 0.330 m against 0.325 m. Kept in `selection_round1.json`.
- **Round 2** (8 candidates, with recent-behaviour inputs): XGBoost passed, 0.322 m against 0.325 m near the warning level and 5.6% better overall. The rule was not changed. Random Forest was worse than no change in every run.

That near-warning margin was thin, and it did not hold on the test years.

**Known weakness.** The 05:00 reading behind one input is missing for 94% of training days but only 55% of validation days, because hourly reading became common later.

## Flood Risk Assessment on the page

The forecast page states what a prediction means against the station's thresholds (`lib/flood-assessment.ts`, `components/platform/flood-risk-assessment.tsx`). It compares the predicted next 08:00 level with the CWC warning and danger levels in force on the issue date:

| Predicted level | Statement |
|---|---|
| below the warning level | No warning-level exceedance indicated by this prediction. |
| at or above warning, below danger | Potential flood condition — the predicted river level is *x* m above the warning threshold and *y* m below the danger threshold. |
| at or above the danger level | Potential severe flood condition — the predicted river level is *x* m above the danger threshold. |

The reading observed at issue time is assessed separately and labelled as observed. The comparison uses the API's numbers unchanged and gives no probability. No category is given when there is no prediction, when no comparable warning level exists, when the level is at or above warning but no danger level is published, or when the danger level is below the warning level. The API returns `danger_level_m` only where the warning level is comparable with the readings. Every assessment carries the notice: "Experimental model assessment based on historical data. This is not a confirmed flood event or an operational flood warning."

Tests: `node --test tests/frontend/flood-assessment.test.mjs` (logic), `test_danger_level_in_force` (API), and the assessment tests in `tests/e2e/test_forecast_e2e.py` (page).

## Refusals

No prediction is returned when: there is no good reading at exactly 08:00 (an older one is never used), the reference-level record for the day is mixed or missing, IPED has no rainfall (after 2023), or the request asks for a scenario or the 48-hour model.

Training and serving build inputs with the same code (`level_model.design_matrix`, `pipeline/level_batch.py`, `pipeline/level_history.py`). A test compares them row by row.

## Reproduce

```powershell
.\.venv\Scripts\python.exe -m backend.forecast.pipeline.level_batch --horizon 24 --out data\derived\level_24h.parquet
.\.venv\Scripts\python.exe -m backend.forecast.training.train_level select
.\.venv\Scripts\python.exe -m backend.forecast.training.train_level final
```

`final` refuses to run while `model_card.json` exists, so the test years are opened once per version. Dataset hashes, library versions and the seed are in `backend/forecast/models/level_24h/model_card.json`.

**Checking a rebuilt table.** Every build stores its build time, so the file's SHA-256 (`table_sha256`) changes each time. The content checksum (`table_content_sha256`) ignores the build time and covers the row count, column names and types, and every value. To check that a rebuilt table is the data the model was trained on:

```powershell
.\.venv\Scripts\python.exe -m backend.forecast.training.train_level verify
```

## Approval

Trained on the project owner's instruction. Project notes also call for the project guide's sign-off, which is not recorded; the API still reports `training_approved: false`.
