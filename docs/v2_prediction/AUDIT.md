# TerraSense: Phase A audit (V2 exceedance model integration)

**Date:** 2026-11-30.
**Mode:** read-only. No file in the project or the handovers was modified.
**Project:** `C:\Users\Adarshini\terrasense\terrasense-stage8-work`, which is not a git repository.

## 1. What the project is

The project is the committed Stage 8 build (`ff59e39`) plus your team's later additions. The file-by-file comparison:

| Area | Status |
|---|---|
| Research data, frozen LR model, configs, Stage 8 pages, reports, archive | **Identical** to Stage 8 (same SHA-256) |
| AI Research Assistant | **New**: `backend/ai/api.py` (Groq, `POST /ai/chat`, reads only the research store, `live_data: false`), `app/assistant`, `components/platform/assistant-view.tsx` |
| Home page | **Changed**: `/` is now `landing-view.tsx`; the overview moved to `app/overview` |
| `backend/main.py` | **Changed**: mounts `ai_router`. The research router import is duplicated (line 13 and 14), which is harmless. |
| `components/platform/shell.tsx`, `app/globals.css`, `package.json` (+react-markdown, remark-gfm), `requirements.txt` (+groq) | Changed |
| `scripts/build_dataset_pipeline.py` | **New; uses fictional locations ("Riverbend District" …)**. This is a synthetic-data generator and is not used by the app. Flagged so it is not mistaken for real data. |
| `scripts/inspect_data.py`, `inspect_groq.py`, `test_groq.py`, `test_terrasense_groq.py` | Developer scripts. `inspect_data.py` prints user emails from the database, so do not ship it. |
| `app/.env` | **A second `.env` inside `app/`.** Contents not read. Make sure it is git-ignored and not shared. |

**Routes:**
- Web: `/` (landing), `/overview`, `/stations`, `/analytics`, `/model`, `/reports`, `/assistant`, `/about`, `/sign-in`, `/sign-up`, `/legacy`.
- FastAPI: `/research/*` (8), `/ai/chat`, plus the archived Phase 0 endpoints.

**Data stores:**
- PostgreSQL (Better Auth, `research_reports`, archived `saved_reports` and acknowledgements);
- research CSVs and the frozen LR model in `backend/research/data`.

**Python environment** (`.venv`, Python 3.12.6): fastapi 0.165, scikit-learn 1.5.2, pandas 3.1.1, numpy 2.5.5, joblib, groq. **xgboost and pyarrow are not installed.**

## 2. Prediction implementations found (duplicates and conflicts)

| # | Model | Task | Where | Status |
|---|---|---|---|---|
| 1 | Random forest on 5,000 synthetic rows | Binary "flood" classifier | `backend/models/flood_model.joblib` (archive) | Synthetic. Archived. Must not be used. |
| 2 | Same file, byte-identical | | `TRAINING_ARTIFACTS/models/flood_model.joblib` | **Duplicate of #1** (the handover README wrongly calls it the "application deployment model") |
| 3 | Frozen logistic regression, set C | Probability that a past event reached the danger level | `backend/research` | In use (Model insights). It is **not** the V2 model and is not a substitute for it. |
| 4 | Phase 5 `xgb_best.pkl`, `rf_best.pkl`, dummy | Absolute peak level (leaky: Warning Level is an input) | Member 2 handover | **Obsolete.** Not used. |
| 5 | **V2** `xgb_temporal`, `rf_temporal`, `xgb_gaugeout`, `rf_gaugeout` | **Exceedance = Peak − Warning (m)** | Member 2 handover `TRAINING_ARTIFACTS/models/v2` | **Not integrated anywhere yet** |
| 6 | Groq assistant | Text answers | `backend/ai` | Not a prediction model |

**Note on the handovers.**
- The V2 artifacts are in **TERRASENSE_MEMBER2_STAGE1_HANDOVER** (written by Member 1 for Member 2), under `TRAINING_ARTIFACTS/`.
- The **Member 1 final handover** holds the data, the Phase 5 splits, IPED, CWC and recent-flood material. It holds no V2 model.

## 3. The exact V2 model (verified, not assumed)

| Question | Answer | How it was verified |
|---|---|---|
| 1. Exact model | `models/v2/xgb_temporal.pkl`: XGBRegressor (300 trees, depth 4, learning rate 0.05, seed 42), trained on the temporal **train** split only. Selected over RF on validation MAE (4.76 vs 4.89). | `phase_v2_train.py`; `v2_metrics.json` |
| 2. Features and order | **170 columns**: 119 numeric + 51 one-hot, in the exact order of `X_train_a.parquet`. The booster's `feature_names` match exactly. | Compared programmatically |
| 3. Preprocessing | Numeric columns: median imputation with the **train** medians (`v2_meta.json`). 8 categoricals: one-hot with the train categories, `handle_unknown="ignore"`, missing values become "Unknown". Derived features: `flood_month`, `flood_season` (from the month), `gauge_data_age_days` (event date − gauge start date), and the flags `flag_age_negative`, `flag_precip_zero_T1d` (T1d = 0), `flag_precip_extreme_T10d` (T10d > 2000 mm), `flag_precip_non_monotonic`, plus `flag_target_extreme` | Rebuilt from `v2_meta.json`: **identical (max difference 0.0)** to the saved X train/val/test matrices, all 4,538 rows |
| 4. Missing values | Train-median imputation. The training rows have **no** missing rainfall. | Code plus data |
| 5. Saved preprocessing objects? | The fitted OHE and imputer objects were **not** saved. Their parameters (medians, categories, column order) **were** saved and are sufficient: see row 3. | — |
| 6. Prediction method | `model.predict(X_170)` gives exceedance in metres | Reproduces the saved `predictions_test_a` **exactly (difference 0.0)** |
| 7. Target and units | `Exceedance (m) = Peak Flood Level (m) − Warning Level (m)`. Warning, Peak and Danger levels are **excluded** from the features. | `v2_meta.json` `excluded_from_features` |
| 8. Partitions | Temporal split A: train < 2010 (3,249), validation 2010–2015 (692), test ≥ 2016 (597). Split B: a random 20% of gauges held out (the gauge-out models). 4,538 events after Member 1's 10 exclusions. | `v2_meta.json`, `phase2_preprocess.py` |

**Reported metrics, reproduced exactly:**
- temporal XGBoost test R² **0.5438**, MAE **4.1041 m**;
- unseen-gauge XGBoost R² **−0.1044**, MAE **1.8402 m**.

## 4. Scientific findings that must be disclosed (blocking only if hidden)

1. **Weak skill on plausible events.** This is our approved Stage 1 audit addendum, re-confirmed here.
   - The positive test R² comes from the ~4% of datum-suspect events (exceedances of 20–141 m).
   - On the 539 datum-consistent test events, R² is −7.06.
   - On validation, a **constant 0.84 m** (the train median exceedance) beats V2 XGBoost: MAE 1.12 m against 1.46 m.
   - The model must be shown as an **experimental estimate with no demonstrated skill over a constant baseline**. Both numbers are shown.
2. **`flag_target_extreme` is target-derived leakage**: the 1st/99th percentile of the absolute peak level, computed on the whole table.
   - It cannot be known before an event.
   - Measured effect on the V2 prediction: **at most 0.04 m** (mean 0.003 m), so it is effectively inert.
   - It is constant across all events at 152 of the 155 gauges.
   - **Safe handling:** take it from the station's recorded history. For the 3 gauges where it varies (372, 852, 97), compute both values and report the range.
3. **Station identity dominates.** The top features are static catchment attributes (stream lengths, diurnal range, perimeter, stream order). Rainfall T1d–T10d carries only 0.3% of the gain, yet moving all ten windows from the 10th to the 90th percentile changes the prediction by a median of +1.05 m (interquartile range 0.16–1.84 m). The estimate responds to rainfall, but is anchored to the station.
4. **Unseen gauges.** R² is −0.10, so prediction is offered **only for the 155 INDOFLOODS gauges** (all of which appear in training).
5. **Datum-suspect gauges.** At 11 gauges the smallest event is already more than 2 m above warning. Predictions there inherit inconsistent levels and must carry a caution.
6. **Extrapolation.** The model was trained on events from 1965 to 2009. For scenario years after that, the year feature is outside the training range; trees hold the last value, and the result must be labelled.

## 5. Data availability for prediction inputs

| Input | Source | Available for prediction? |
|---|---|---|
| 108 static catchment, climate and socio-economic attributes; Basin; State; land cover etc. | INDOFLOODS metadata and catchment tables (constant per gauge; verified for all 108) | **Yes**, for the 155 gauges |
| Gauge start date (for data age) | `metadata_indofloods.csv` | Yes |
| T1d–T10d antecedent rainfall (mm) | INDOFLOODS precipitation variables (**EM-Earth**, which ends in 2019) | **Historical events only.** There is no live source. IPED (1991–2023) is a different product (Stage 5R found systematic differences), so it must **not** be substituted as model input. |
| Current rainfall | None connected | **No** |
| Current river level (CWC) | Member 1 CWC audit: inventory and coverage only, nothing downloaded | **No.** River level is not a V2 feature and will not be added. |

## 6. Proposed implementation (smallest reliable)

**Before any change:** back up the project (excluding `node_modules`, `.next` and `.venv`).

| Layer | Files | What |
|---|---|---|
| Artifacts | `backend/v2/artifacts/` (new) | **Unmodified** `xgb_temporal.pkl` (hash recorded); `v2_meta.json`; `feature_order.json`; `station_profiles.csv` (the 155 gauges' training-schema static values, gauge start date, station flag and caution); `historical_events.csv` (the 4,538 events' inputs, split, actual exceedance); `MANIFEST.json` with source paths and hashes; built by `backend/v2/build_artifacts.py` |
| Backend | `backend/v2/service.py`, `backend/v2/api.py` (new); `backend/main.py` (+2 lines: mount the router); `requirements.txt` (+`xgboost==3.4.1`) | Exact preprocessing; strict validation (no imputation of user inputs; rejects negative or non-finite rainfall, invalid dates and unknown gauges); out-of-range warnings. Endpoints: `GET /v2/meta`, `GET /v2/stations`, `GET /v2/events?gauge=`, `POST /v2/predict` (modes `historical_event` and `scenario`). Returns exceedance in m, the baseline and limitations. |
| Frontend | `app/predict/page.tsx`, `components/platform/predict-view.tsx`, `lib/v2-api.ts` (new); `components/platform/shell.tsx` (+1 navigation item) | Station → historical event replay (INDOFLOODS inputs; actual vs estimate) or **manually entered scenario** (labelled; never "live"). Includes loading, validation, error and limitation panels. |
| Tests | `tests/unit/test_v2_model.py`, `tests/e2e/test_v2_predict_e2e.py` (new) | Loading, exact reconstruction (all 4,538 rows) and prediction equality, validation, extremes, API, page |
| Docs | `docs/v2_prediction/` | The 12 required sections |

The existing modules (overview, stations, analytics, LR model insights, reports, assistant, archive) are **not** changed, apart from one navigation entry and the router mount.

**Testing.** All implementation is tested in an isolated Linux copy, using the same tests as before, then written back to your folder. **It cannot be run on Windows from here.** Your final check is `start.bat`, after `pip install xgboost==3.4.1` in `.venv`.
