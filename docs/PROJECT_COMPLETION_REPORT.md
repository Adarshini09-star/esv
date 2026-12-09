# Project completion report

**Date:** 4 December 2026. The starting point is in [PROJECT_TAKEOVER_AUDIT.md](PROJECT_TAKEOVER_AUDIT.md).

## Summary

TerraSense now has one real, tested forecasting model: the river level at 08:00 the next day. It is **about 5% more accurate than assuming nothing changes, and no better near the warning level**, so it is a research result, not a warning tool. The flood replay, the dashboard additions and the AI assistant work. The flood-occurrence model was not trained, because the data would make it misleading. The app is ready to deploy but **has not been deployed**.

## Status

| Feature | Status |
|---|---|
| 24-hour river-level model, API and page | COMPLETE AND TESTED (weak near the warning level) |
| Flood event replay | COMPLETE AND TESTED |
| Overview, stations, analytics, model insights, home page | COMPLETE AND TESTED |
| AI assistant | IMPLEMENTED BUT NOT FULLY VALIDATED (two live questions checked) |
| Tutorial video on the About page | COMPLETE AND TESTED (version 2, from `tutorial-video-v2/`, covers flood replay and the 24-hour model; the original file is kept in `public/tutorial/`) |
| Scenario explorer (`/predict`) | COMPLETE AND TESTED before this work; unchanged |
| 48-hour river-level model | NOT IMPLEMENTED |
| Flood-occurrence models | BLOCKED BY DATA OR SCIENTIFIC LIMITATIONS |
| Deployment files | IMPLEMENTED BUT NOT FULLY VALIDATED (containers never built) |
| Hosted deployment | NOT IMPLEMENTED |

## The model

Chosen on 2011–2015, tested once on 2016–2020. Full detail: [forecast/LEVEL_MODEL.md](forecast/LEVEL_MODEL.md).

| Test years, 2016–2020 | Count | Model MAE | No change MAE | Better by |
|---|---:|---:|---:|---:|
| **All stations** | 167,921 | **0.173 m** | 0.182 m | **5.3%** |
| Near the warning level | 15,995 | 0.317 m | 0.315 m | −0.5% |
| Stations never seen in training | 15,154 | 0.160 m | 0.162 m | 1.0% |

RMSE 0.825 m (no change: 0.834 m). Other baselines did worse: last day's trend 0.262 m, usual level for the month 1.10 m. Random Forest lost to "no change" on validation. The first of two selection rounds failed the pass rule, which was not changed.

**Models trained:** `level_24h_v1` (XGBoost). Nothing else.

## Tests

| Check | Result |
|---|---|
| Unit tests | 513 passed, 1 skipped (needs an old handover folder) |
| Integration tests, on a temporary database since removed | 61 passed |
| TypeScript and production build | Passed |
| API started from only the container's files | Ready; same prediction |
| Pages driven in a browser: replay, forecast, stations, overview, analytics, about, home, and mobile width | No errors |
| **Browser test suite (`tests/e2e`)** | **Not run.** Playwright is not installed. Updated for the new pages, not executed |
| **Data integrity script** | **Not run.** It needs the old Stage 6 app folder. Frozen model files were checked by hash instead, and are unchanged |

## What was kept

Every existing page, the frozen V2 and logistic-regression models, the quarantined synthetic model, all source data, the label rules, the time split and the CWC files. `training_approved` still reports `false`.

## What was added or changed

**New**
- `backend/forecast/`: `level_model.py`, `pipeline/level_batch.py`, `pipeline/level_history.py`, `training/`, `models/level_24h/`, `cwc/` (datum screening, aliases, episode review)
- `backend/replay/`, `backend/ai/evidence.py`
- `app/replay/`; `components/platform/`: `replay-view`, `replay-charts`, `river-scene`, `station-levels`, `level-evaluation`, `tutorial-video`; `lib/replay-api.ts`; `public/tutorial/`
- `Dockerfile.api`, `Dockerfile.web`, `docker-compose.yml`, `.dockerignore`, `.env.example`, `requirements.lock`
- Documents in `docs/`, and tests in `tests/unit/` and `tests/e2e/`

`level_batch.py`, the `cwc/` tools, their tests and their documents came from your own `terrasense-techprep.zip`, read and hash-checked before installing.

**Changed**
- `backend/main.py` (replay, `/ready`, preloading), `backend/ai/api.py`, `backend/legacy/quarantine.py` (one line of text), and `api`, `service`, `registry` and `observations` in `backend/forecast/`
- The forecast, model, overview, analytics, about, home and station pages, and the menu
- `lib/forecast-api.ts`, `app/globals.css`, `README.md`
- Tests: files are now read as UTF-8 (the suite could not start on Windows), and the assertions that no model exists now allow exactly this one

**Backup taken first:** `terrasense-before-takeover-2026-12-04.tar.gz`, beside the project folder. No Git branch or commit was made, because the only Git repository is your whole home folder.

## Not resolved

1. **Project-guide approval** of training and of the 08:00 issue time is not recorded.
2. **Flood-occurrence labels** are unusable for training. See [forecast/FLOOD_OCCURRENCE_REVIEW.md](forecast/FLOOD_OCCURRENCE_REVIEW.md).
3. **Reference-level steps** at 25 stations, and **undated warning levels**, need CWC.
4. **Deployment** needs Docker running, or a hosting account.
5. **`app/.env`** is a second settings file inside the source folder. Git and Docker ignore it; delete it if you don't need it.

## Run it

```powershell
.\start.bat
```

**Restart any API window that was already open.** An older API does not have the new pages' data. Needs Python 3.12, Node 20+, and PostgreSQL for accounts.

To reproduce the model, see the commands in [forecast/LEVEL_MODEL.md](forecast/LEVEL_MODEL.md). To deploy, see [DEPLOYMENT.md](DEPLOYMENT.md). To run the tests:

```powershell
.\.venv\Scripts\python.exe -m pytest tests\unit -q
```
