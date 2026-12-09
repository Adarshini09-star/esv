# Flood Forecasting Research: Phase 2 infrastructure

**Date:** 1 December 2026, updated 3 December 2026. **Status:** infrastructure built and tested; the CWC NWDP river levels (Manual stream, 137 of 155 gauges) are integrated and validated ([CWC_0800_INTEGRATION.md](CWC_0800_INTEGRATION.md)). **No model is trained**: every task meets its minimum data requirements but awaits the team's review, and code never approves training.

This phase builds everything the two future models need except the data that defines them:

| Task | Target |
| --- | --- |
| **Flood occurrence** | Does any observed Manual reading reach the warning level within 24 or 48 hours of 08:00 IST? (unknown unless every hour was observed when the answer is no) |
| **River level** | The level at the next scheduled 08:00 IST Manual reading, 24 or 48 hours later (not the maximum during the window) |

Everything here follows the team's decisions:
- horizons are 24 and 48 hours only;
- the synthetic legacy model is quarantined;
- the CWC request goes through the project guide;
- V2 is unchanged.

## What exists now

| Part | Where | State |
| --- | --- | --- |
| Legacy model quarantine | `backend/legacy/quarantine.py`, [LEGACY_QUARANTINE.md](LEGACY_QUARANTINE.md) | Done: no endpoint returns a number from the synthetic model |
| Feature dictionary | `backend/forecast/feature_dictionary.py`, [FEATURE_DICTIONARY.md](FEATURE_DICTIONARY.md) | 61 features with source, unit, time definition and missing-value rule |
| Shared feature pipeline | `backend/forecast/pipeline/` | Rainfall, calendar, static and station features for any (gauge, issue time); the river-level features as a tested contract |
| CWC data contract | `backend/forecast/cwc/`, `data/cwc/`, [CWC_DATA_CONTRACT.md](CWC_DATA_CONTRACT.md), [CWC_DATA_REQUEST.md](CWC_DATA_REQUEST.md), [CWC_RECEIVING_GUIDE.md](CWC_RECEIVING_GUIDE.md) | Schema, dictionary, validator, header-only templates, request draft, guide |
| Split framework | `backend/forecast/splits.py` | Time blocks with 30-day gaps, episodes, gauge and sub-basin holdouts, datum and regulation flags, training-only statistics |
| Quality policy, eligibility and labels | `backend/forecast/quality.py`, `cwc/eligibility.py`, `labels.py`, [DATA_QUALITY_AND_LABELS.md](DATA_QUALITY_AND_LABELS.md) | Rules fixed and tested; nothing labelled (no data) |
| Training readiness | `backend/forecast/readiness.py`, [TRAINING_READINESS.md](TRAINING_READINESS.md) | Per task and horizon, separate from observation availability; documented minimums; never approves training |
| Baselines and evaluation | `backend/forecast/baselines.py`, `evaluation.py` | Event-frequency table; persistence, linear-trend and climatology interfaces (unavailable until levels exist); metrics and calibration gate |
| API | `backend/forecast/api.py`, [API.md](API.md) | `/forecast/meta`, `readiness`, `stations`, `observations`, `baseline`, `inputs`; prediction endpoints return 503 |
| Page | `/forecast` ("Flood Forecasting Research") | Readiness interface; navigation separates it from "Historical event estimator (V2)" |

## Architecture

```
Sources (read-only)                      backend/forecast/                                  API (/forecast)            Page (/forecast)
IPED daily catchment parquet ──────────▶ pipeline/rainfall.py ─┐                            /meta                       status, controls,
INDOFLOODS catchment + metadata CSV ──▶ build_artifacts.py ──▶ artifacts/ (static, station, /stations                   occurrence and level
stations.csv, events.csv (app) ───────▶                        catalog, event frequency,   /stations/{id}/baseline     panels ("No prediction"),
V2 profiles/events (read-only flags) ─▶                        coverage, MANIFEST)         /stations/{id}/inputs       inputs with provenance,
                                         pipeline/build.py ◀───┘ (gauge_id, issue_time)     /stations/{id}/observations data freshness, models,
CWC NWDP raw CSVs ─▶ cwc/nwdp_extract.py ─▶ cwc/nwdp.py ─▶ data/cwc/received/ ─▶ cwc/validate.py ─▶ data/cwc/validated/ ─▶ observations.py ─▶ pipeline/levels.py   /occurrence, /level → 503   limitations
                                         splits.py · baselines.py · evaluation.py · registry.py (models/: empty)
V2 (backend/v2) and weather (backend/weather): unchanged, separate, never imported by backend/forecast
```

### Key definitions

| Definition | Value |
| --- | --- |
| Issue time t | Exactly 08:00 IST on the issue date D (working decision of 3 December 2026, subject to project-guide approval; it was 08:30). The API refuses any other time, and any timestamp without an offset (422) |
| Rainfall window | IPED days up to D−2 only. Conservative: an IPED day may run to 08:30 IST the following day, so IPED day D−1 may still be accumulating at 08:00 on D. To verify against the IPED publication before training |
| Splits | Train 1991–2010, validation 2011–2015, test 2016–2020. Each boundary has a 30-day gap on both sides; samples in a gap are dropped. The test block is opened once per model version |
| Groups | `station_group` (562/636 and 208/294 are one station each, plus other duplicates and 8 neighbouring stations); `sub_basin` = basin + first tributary (a proxy, since no river network is available) |
| Holdouts | Unseen gauges: 34 stations. Unseen sub-basins: 27 stations. Deterministic (seed 42) |
| Flags | 11 datum-suspect gauges and 170 datum-suspect events (from the Phase 1 audit); 13 regulated stations (12 reservoirs, 1 barrage) |

### Verification

- **Equivalence with the existing extractor.** The generalised rainfall features reproduce M1's IPED event extractor for all 3,082 covered events, to floating-point rounding (largest difference 3e-13). They also agree on every missing value.
- **Full build.** 155 gauges × every day 1991-01-02 to 2023-12-31 gives 1,868,060 rows × 68 columns in 13 s. The 10-day rainfall is missing for 0.075% of rows, mostly the first days of 1991.

## Blocked by CWC data

| Task | Needs |
| --- | --- |
| Build occurrence labels (positives and true negatives) | Daily levels, an availability mask and dated thresholds |
| Compute river-level features (current level, changes, 30-day maximum) | Validated daily levels |
| Train and compare logistic regression, Random Forest and XGBoost classifiers at 24 and 48 h | The labels above |
| Calibrate occurrence models; show "probability" | A trained model and the validation block |
| Train and compare XGBoost and Random Forest regressors against persistence at 24 and 48 h | Daily levels |
| Persistence, linear-trend and climatology level baselines (values) | Daily levels |
| Decide on the datum-suspect gauges | Received levels at the 11 gauges |
| 6 and 12-hour horizons (out of scope) | Hourly levels and sub-daily rainfall |
| Any forecast-rainfall input (for example Open-Meteo) | A documented compatibility study with IPED, and archived forecasts |
| Any real-time mode | A connected, tested level feed and a validated model |

## Running on Windows (PowerShell)

```powershell
cd C:\Users\Adarshini\terrasense\terrasense-stage8-work
.venv\Scripts\Activate.ps1                       # if blocked: Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
pip install -r requirements.txt                  # adds pyarrow (needed to read the IPED file)

# IPED rainfall for the inputs table (30 MB, delivered in data\external\iped\; or copy it from the Member 1 handover):
Test-Path data\external\iped\iped_daily_catchment.parquet

.\start.bat                                      # FastAPI on 127.0.0.1:8000, web app on http://localhost:3000
# open http://localhost:3000/forecast
```

Checks:

```powershell
python -m pytest tests\unit -q                   # 304 passed, 1 skipped in the test environment
Invoke-RestMethod http://127.0.0.1:8000/forecast/meta | Select-Object status
python -m backend.forecast.cwc.validate          # "No delivery found" until CWC data is placed in data\cwc\received
```

Optional (not needed to run the app):

```powershell
# rebuild the artifacts from the handovers
python -m backend.forecast.build_artifacts --catchment <M2>\ORIGINAL_INDOFLOODS\raw\catchment_characteristics_indofloods.csv `
  --metadata <M2>\ORIGINAL_INDOFLOODS\raw\metadata_indofloods.csv --iped data\external\iped\iped_daily_catchment.parquet
# build the full feature table (about 140 MB)
python -m backend.forecast.pipeline.build --out data\derived\forecast_features.parquet
```

If the IPED file or pyarrow is missing, the app still runs. The inputs table then shows rainfall as unavailable, with the reason.

Other documents: [CHANGELOG.md](CHANGELOG.md) · [TEST_REPORT.md](TEST_REPORT.md)
