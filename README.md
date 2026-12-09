# TerraSense — Historical Flood Intelligence and Decision-Support Platform

An interactive platform for analysing historical flood events, station-level severity patterns and rainfall
characteristics across India.

TerraSense works from published **INDOFLOODS** records (1965–2020) for 155 gauging stations. It shows observed records,
values derived from them, and, for eligible past events at river stations, an **experimental** estimate from a frozen
research model. It is **not an operational flood-warning system**: it has no live flood monitoring, issues no flood alerts and makes
no operational flood forecasts, and it does not predict whether or when a future flood will occur. The only prediction is an experimental **24-hour river-level model** that runs on past dates
(see [`docs/forecast/LEVEL_MODEL.md`](docs/forecast/LEVEL_MODEL.md)): about 5% better than assuming no change, and no better near the warning level. Each station page also shows
current weather, recent rainfall and a short weather forecast from [Open-Meteo](https://open-meteo.com/) for context only
(weather-model data, not river levels, never used by any model; see [`docs/weather/`](docs/weather/README.md)).

> **Latest handover (4 December 2026): [`docs/PROJECT_COMPLETION_REPORT.md`](docs/PROJECT_COMPLETION_REPORT.md).** Deployment: [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md).
>
> **Status: Stage 8 final build (29 November 2026).** Judge walkthrough, implementation report, test report,
> change log and rollback procedure: [`docs/stage8/`](docs/stage8/README.md). Research documentation (Stages 1–7):
> [`docs/research/`](docs/research/README.md).

## Platform

| Page | What it shows | Sign-in |
| --- | --- | --- |
| `/` Overview | Application-wide figures, station map (by type), rate distribution, seasonality, decades, states | No |
| `/stations` Station explorer | Search; filters (type, state, basin, has estimates); sorting; map; each station's historical severe-flood rate, thresholds, classification and event history; event detail with rainfall context and the experimental estimate; station weather from Open-Meteo (separate panel) | No |
| `/analytics` Historical analytics | Duration, peak level against the danger level, rainfall around events, seasonality, years, basins, station types; compare 2–4 stations | No |
| `/replay` Flood replay | One recorded flood, reading by reading: river level, rainfall, thresholds and an illustration that follows the recorded level | No |
| `/forecast` Flood Forecasting Research | 24-hour river-level predictions for past dates, beside the baselines and the recorded level. The 48 h and flood-occurrence models are not trained, and the page says why. See [`docs/forecast/`](docs/forecast/README.md) | No |
| `/predict` Historical event estimator (V2, experimental) | Estimated metres above the warning level for a recorded event or a manually entered rainfall scenario, with the model's limits shown beside it. Not live data, not a forecast. See [`docs/v2_prediction/`](docs/v2_prediction/README.md) | No |
| `/model` Model insights | Every eligible past event's experimental estimate (in-sample / held-out) beside the historical rate; approved evaluation; full methodology and limitations | No |
| `/reports` Reports | Save station or event snapshots; open, print or save as PDF, export CSV / JSON, delete | **Yes** |
| `/about` About & sources | Scope, sources, data versions and SHA-256 hashes, full disclaimer, labelled archive link | No |
| `/legacy` Archive | Phase 0 interface study (fictional sites, simulated values), unchanged in function, not linked from the platform | Demo: no; dashboard shell: yes |

Earlier addresses still work: `/research` → `/stations` (query kept), `/research/limitations` → `/model#limitations`, `/demo` → `/legacy/demo`.

## Four kinds of value, always labelled

| Kind | Example | Label on screen |
| --- | --- | --- |
| Historical observation | Peak level, dates, thresholds (INDOFLOODS) | Observed / Historical observation / Station metadata |
| Derived from records | Station historical severe-flood rate; national average 33.6% (1,424 of 4,239) | Derived from records |
| Experimental estimate | Frozen logistic-regression estimate for an eligible past event | Experimental model estimate, with an in-sample or held-out statement |
| Missing / unavailable | No danger level, missing rainfall | "Not available" with a reason, never zero |

Simulated values exist only in the `/legacy` archive. Every statistic uses the approved definitions:
- included events pass the classification v4 review and have a published danger level;
- severe means the peak level reached the danger level;
- every rate is conditional on the warning level already having been reached.

## Data and model (unchanged in Stage 8)

| Item | Version | SHA-256 |
| --- | --- | --- |
| Flood events `backend/research/data/events.csv` (4,548) | classification v4 (approved 2026-11-28) | `6f4b4e49…` |
| Stations `backend/research/data/stations.csv` (155) | station metadata v2 (approved 2026-11-27) | `3251c028…` |
| Frozen model `backend/research/data/model/lr_setC_frozen.joblib` | LR set C, 16 features, trained before 2016 | `89222322…` |
| Presentation configuration | v1.2 (Stage 8: "prototype" → "platform" in the disclaimer only; v1.1 kept) | `22b28d8a…` |

`python -B research/scripts/data_integrity_check.py <stage6-app>` verifies:
- the hashes and approvals;
- that every calculation function's source is identical to Stage 6;
- that all 155 station rates and 4,548 event eligibilities and probabilities are identical.

## Setup

Requirements:
- Python 3.10 or later;
- Node.js 20 or later (pnpm through corepack, or npm);
- PostgreSQL 14 or later. The database is only needed for accounts and saved reports; browsing works without it.

**macOS / Linux**

```bash
cp .env.example .env              # set DATABASE_URL and BETTER_AUTH_SECRET (openssl rand -hex 32)
./start.sh                        # dev servers;  ./start.sh --prod  for a production build
```

**Windows (Command Prompt)**

```bat
copy .env.example .env            & rem set DATABASE_URL and BETTER_AUTH_SECRET
start.bat                         & rem dev servers;  start.bat --prod  for a production build
```

The launchers do the following:
- install the Python and Node dependencies (from `pnpm-lock.yaml`);
- run `scripts/init_db.py`, which is additive and idempotent and creates the Stage 8 `research_reports` table;
- start FastAPI on `127.0.0.1:8000` and the web app on `localhost:3000`.

The manual equivalent:

```bash
pip install -r requirements.txt && corepack pnpm install --frozen-lockfile
python scripts/init_db.py
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
./node_modules/.bin/next build && ./node_modules/.bin/next start
```

**Deployment.** A hosted deployment has **not** been tested. See `docs/DEPLOYMENT.md`.

## Tests

```bash
python -m pytest tests/unit -v                                  # no servers needed
# with Postgres, FastAPI and the web app running:
TERRASENSE_BASE_URL=http://localhost:3000 python -m pytest tests/integration/test_research_reports_security.py tests/integration/test_reports_security.py tests/integration/test_proxy_modes.py -v
TERRASENSE_BASE_URL=http://localhost:3000 python -m pytest tests/integration/test_acknowledgements.py -v   # separately (sign-up rate limit)
TERRASENSE_BASE_URL=http://localhost:3000 python -m pytest tests/e2e -v                                     # Chrome via Playwright; axe-core for accessibility
TERRASENSE_BASE_URL=http://localhost:3000 python -m pytest tests/integration/test_backend_down.py -v        # stop FastAPI first
PYTHONDONTWRITEBYTECODE=1 python -B research/scripts/data_integrity_check.py <path-to-stage6-app>
```

Results and exact commands: `docs/stage8/test_report.md`. V2 estimator tests: `tests/unit/test_v2_model.py`, `tests/e2e/test_v2_predict_e2e.py` (results in `docs/v2_prediction/TEST_REPORT.md`).
Forecasting infrastructure tests: `tests/unit/test_forecast_*.py`, `tests/unit/test_legacy_quarantine.py`, `tests/e2e/test_forecast_e2e.py` (results in `docs/forecast/TEST_REPORT.md`). The legacy synthetic model is quarantined (`docs/forecast/LEGACY_QUARANTINE.md`).
Station weather tests: `tests/unit/test_weather.py`, and `tests/e2e/test_weather_e2e.py`, which needs the fake Open-Meteo (`python -m tests.support.open_meteo_fake`) and FastAPI started with `OPEN_METEO_BASE_URL=http://127.0.0.1:8765 OPEN_METEO_TIMEOUT_S=2 WEATHER_CACHE_TTL_S=0`; see `docs/weather/README.md`.

## Limits

The research limitations are in `docs/research/limitations.md` and on the Model insights page:
- the probabilities are conditional and associational;
- most of them are in-sample;
- the rainfall timing caveat applies;
- there are no real-time inputs;
- danger levels are administrative thresholds.

The limits of the archived Phase 0 study, which uses a synthetic-data model and uncalibrated rules, are in `docs/phase0/`.

## License

MIT
