# Change log: Phase 2 forecasting infrastructure and legacy quarantine (1 December 2026)

**Backup.** The 18 modified files are copied, at their pre-change state, to `_backup_pre_phase2/` in the project folder. The working copy's pre-change snapshot was also kept.

**Nothing deleted.** No dataset or model artifact was modified, including `backend/v2/artifacts/*`, `lr_setC_frozen.joblib` and `flood_model.joblib`, whose hashes were checked before and after.

## New files

| Path | Purpose |
| --- | --- |
| `backend/legacy/__init__.py`, `backend/legacy/quarantine.py` | Quarantine switch and notice for the synthetic model |
| `backend/forecast/__init__.py`, `config.py`, `provenance.py`, `feature_dictionary.py` | Paths and definitions, input kinds, the feature dictionary |
| `backend/forecast/pipeline/__init__.py`, `rainfall.py`, `calendar.py`, `static.py`, `station.py`, `levels.py`, `build.py` | Shared feature pipeline |
| `backend/forecast/cwc/__init__.py`, `schema.py`, `validate.py` | CWC data contract and validator |
| `backend/forecast/observations.py` | The only access path to validated levels |
| `backend/forecast/splits.py`, `baselines.py`, `evaluation.py`, `registry.py` | Splits, baselines, metrics, model registry |
| `backend/forecast/service.py`, `api.py` | `/forecast` API |
| `backend/forecast/build_artifacts.py`, `backend/forecast/artifacts/*` (9 files) | Artifact builder and its outputs (static, station, catalog, datum-suspect events, event frequency, IPED coverage, feature dictionary, manifest) |
| `data/cwc/README.md`, `data/cwc/templates/*` (6, headers only), `data/cwc/schema/cwc_contract.schema.json` | CWC templates and schema |
| `data/external/iped/iped_daily_catchment.parquet` | IPED daily rainfall, copied unchanged from the Member 1 handover (SHA-256 `07cc6eb9…`) |
| `lib/forecast-api.ts`, `components/platform/forecast-view.tsx`, `app/forecast/page.tsx` | The /forecast page |
| `components/ts/quarantine-note.tsx` | Quarantine notice for the legacy UI |
| `tests/unit/test_forecast_pipeline.py` (14), `test_forecast_splits_baselines.py` (17), `test_forecast_cwc_and_api.py` (35), `test_legacy_quarantine.py` (10) | Unit tests |
| `tests/e2e/test_forecast_e2e.py` (9) | Browser tests |
| `tests/fixtures/forecast/` (README, real IPED excerpt, IPED event-feature excerpt) | Test fixtures (real rainfall rows; no river levels) |
| `docs/forecast/*` | This documentation |

## Modified files

| Path | Change |
| --- | --- |
| `backend/main.py` | Imports `forecast_router` and `quarantine`; includes the router. Synthetic model loaded only with the override. Legacy responses get `X-TerraSense-Legacy` and `Deprecation` headers. `run_ml_flood_prediction` returns null fields and `status: quarantined`. `/ml/metrics` returns 410. `/health` reports the quarantine. What-if delta is null |
| `backend/services/decision_engine.py` | Accepts a null probability: rule index only, weights 1.0/0.0 with a note, no probability in reasons or recommendations; reports `synthetic_model_status` |
| `backend/services/alert_rules.py` | `MODEL-ELEVATED` rule text says it is inactive while the model is quarantined |
| `components/ts/pages/overview.tsx`, `forecasts.tsx`, `scenario.tsx`, `reports.tsx`, `methodology.tsx` | Show the quarantine note instead of a probability; the override branch is labelled "Developer override" |
| `components/ts/legacy-labels.ts` | Disclaimer says the model is quarantined |
| `lib/api.ts` | Nullable probability types; 410 mapped to `legacy_model_quarantined` |
| `components/platform/shell.tsx` | Navigation: "Historical event estimator (V2)" (was "Exceedance estimator") and the new "Flood forecasting research" |
| `components/platform/predict-view.tsx`, `app/predict/page.tsx` | Heading and title: "Historical event estimator (V2)". No logic change |
| `requirements.txt` | Added `pyarrow==26.0.1` (to read the IPED parquet) |
| `tests/unit/test_api_phase0.py` (4 tests), `tests/verify_system.py` | Assert the quarantined behaviour instead of the synthetic model's output; the old checks moved to the override test |
| `tests/e2e/test_platform_e2e.py` | `/forecast` added to the accessibility pages |
| `README.md` | Pointer to `docs/forecast/` |

## Not changed

- the V2 model, its artifacts and the `/v2` routes;
- the Stage 8 model and `/research`;
- the weather service (`/weather`);
- the AI assistant;
- reports, the station explorer and analytics;
- the proxy.

## Rollback

1. Copy the files back from `_backup_pre_phase2/`.
2. Delete `backend/forecast/`, `backend/legacy/`, `app/forecast/`, `components/platform/forecast-view.tsx`, `lib/forecast-api.ts`, `components/ts/quarantine-note.tsx`, `data/` and the new test files.
