# Project takeover audit

**Date:** 4 December 2026. This describes the project **as it was found**, before any change. What was done afterwards is in [PROJECT_COMPLETION_REPORT.md](PROJECT_COMPLETION_REPORT.md).

**Short version:** the historical platform worked. The river data was validated. No forecasting model existed. There was no flood replay, and the batch feature builder needed for training had been written but never installed.

## 1. Architecture

| Part | What it is |
|---|---|
| Web app | Next.js 16, React 19, in `app/`, `components/platform/`, `lib/`. Browsers reach the API only through `/api/py/*` |
| API | FastAPI in `backend/main.py`, with routers for research, AI assistant, V2 estimator, weather and forecasting |
| Database | PostgreSQL, for accounts and saved reports only |
| Data | CSV and Parquet files in `backend/` and `data/`. Nothing is live except Open-Meteo weather |

**Git:** the only Git repository is the home folder (`C:\Users\Adarshini`), on `master`. It tracks none of TerraSense. Creating a branch there would have affected the whole home folder, so a source backup was taken instead.

## 2. What worked

- Overview, station explorer, analytics, model insights, reports, about, AI assistant, and the V2 estimator (`/predict`, which is also the scenario explorer).
- All unit tests passed in UTF-8 mode (one documented skip).
- All 17 CWC data files matched their recorded hashes.

## 3. Incomplete

- **Forecasting page:** it explained readiness but could not predict.
- **Batch feature builder, datum screening and alias tools:** in `terrasense-techprep.zip` in Downloads, not installed.
- **AI assistant:** knew flood events, but not river readings, rainfall by date, or model results.
- **River-level trends** were not shown anywhere.
- **Tutorial video:** made, not embedded.

## 4. Broken

| Problem | Effect |
|---|---|
| Tests read source files without saying UTF-8 | On Windows the whole unit suite stopped before running |
| `.env.example` missing | `start.bat` and the README copy it on first run |
| Prediction inputs accepted readings up to 36 hours old and ignored reference-level changes | They differed from the planned training features |
| File hashes were recomputed on every request | Slow forecast and data pages |

## 5. Models found

| Model | Status |
|---|---|
| Logistic regression, set C (`backend/research`) | Frozen, working, for past events |
| V2 XGBoost exceedance (`backend/v2`) | Frozen, working, with documented weak reliability. Not a forecast |
| Synthetic Random Forest (`backend/models`) | Quarantined. Left quarantined |
| Forecasting models (occurrence and level, 24 h and 48 h) | None trained |

## 6. Data

| Dataset | Coverage |
|---|---|
| INDOFLOODS events | 4,548 events, 155 stations, 1965–2020 |
| CWC Manual river levels | 8.1 million readings, 137 stations, 1991–2026. 18 stations are in basins CWC does not publish |
| IPED rainfall | 155 catchments, daily, 1991–2023 |
| CWC Telemetry | Present, kept separate, never used |

## 7. Integration, tests and deployment

- **Frontend and backend:** connected for every existing page.
- **Browser tests:** exist, but need Playwright, which is not installed here.
- **Deployment:** never tested. `vercel.json` is unverified and conflicts with the app's own `/api` routes.

## 8. Missing deliverables

A trained model, flood replay, container files, a deployment guide, and this audit.

## 9. Blockers

1. **Training approval.** Project notes say the team and the project guide must approve training. The project owner ordered training on 4 December 2026. No guide sign-off is recorded, and code still reports `training_approved: false`.
2. **Flood-occurrence labels** are badly unbalanced between periods. See [forecast/FLOOD_OCCURRENCE_REVIEW.md](forecast/FLOOD_OCCURRENCE_REVIEW.md).
3. **Undocumented reference-level steps** at 25 stations, which only CWC can explain.
4. **Single, undated warning levels** per station.

## 10. Order chosen

Feature pipeline → 24-hour model → API and page → occurrence decision → replay → dashboard and assistant → tests → deployment files.
