# Change log: V2 exceedance estimator integration (30 November 2026)

**Baseline.** The baseline is the team's working folder `terrasense-stage8-work`, as it stood before this work.
- A full backup was taken before any edit.
- Nothing was deleted. No dataset, trained model or `.env` file was modified.
- `app/.env` was not read.

## New files

| File | Purpose |
| --- | --- |
| `backend/v2/__init__.py` | Package marker |
| `backend/v2/build_artifacts.py` | Builds `backend/v2/artifacts/` from the Member 2 handover. Copies the model unchanged, checks its hash, and writes the station profiles, historical events, reference predictions and manifest |
| `backend/v2/artifacts/*` | `xgb_temporal.pkl` (unmodified, SHA-256 `10c5d9bb…`), `v2_meta.json`, `v2_metrics.json`, `feature_order.json`, `station_profiles.csv`, `historical_events.csv`, `reference_predictions.csv`, `MANIFEST.json` |
| `backend/v2/service.py` | `V2Model`: the exact training preprocessing, validation, historical and scenario prediction, cautions, model card |
| `backend/v2/api.py` | FastAPI router: `GET /v2/meta`, `GET /v2/stations`, `GET /v2/events`, `POST /v2/predict` |
| `lib/v2-api.ts` | Typed browser client (through the existing `/api/py` proxy) |
| `components/platform/predict-view.tsx` | The Exceedance estimator page: model card, station picker, replay and scenario modes, result |
| `app/predict/page.tsx` | Route `/predict` |
| `lib/assistant-api.ts` | The assistant's fetch call, moved out of the view. Fixes a pre-existing failing unit test that forbids direct `fetch` in views |
| `tests/unit/test_v2_model.py` | 37 tests: model loading, schema, reproduction, validation, cautions, API |
| `tests/e2e/test_v2_predict_e2e.py` | 7 browser tests for `/predict` |
| `docs/v2_prediction/README.md`, `AUDIT.md`, `CHANGELOG.md`, `TEST_REPORT.md` | Documentation |

## Modified files

| File | Change |
| --- | --- |
| `backend/main.py` | Added two lines: import the V2 router, then `app.include_router(v2_router)` |
| `requirements.txt` | Added `xgboost==3.4.1`, the version the model was pickled with |
| `components/platform/shell.tsx` | Navigation item "Exceedance estimator" (`/predict`). Fixed a pre-existing mis-encoded en dash ("â€“") in the footer |
| `components/platform/assistant-view.tsx` | Uses `askAssistant()` from `lib/assistant-api.ts`; the behaviour is unchanged |
| `components/platform/landing-view.tsx` | "not live flood alerts." became "not live alerts.", which fixes a pre-existing failing unit test (forbidden phrase). Three small green labels were darkened, with a lighter dark-mode shade: #607d61 / #78966d → #4f6b50 (light) and #9fbf9a (dark). They failed WCAG AA contrast, at 3.68:1 and 2.96:1, and now pass at 4.78:1 or better. No layout or copy changes |
| `tests/e2e/test_platform_e2e.py` | The overview checks moved from `/` to `/overview`, because the team made `/` a landing page. `/`, `/overview` and `/predict` are added to the accessibility pages. After sign-out, the test checks the landing page, then `/overview` |
| `tests/e2e/test_research_e2e.py` | The legacy "Back to the TerraSense platform" link now goes to the landing page. The test checks that, then `/overview` |
| `tests/integration/test_proxy_modes.py` | `/` is checked as the landing page (including "not live alerts"); `/overview` as the platform overview |

No assertion was removed or weakened. Tests that targeted `/` now target the page that moved, and the new landing page has its own checks.

## Not changed

- Stage 8 data, model and calculations. `research/scripts/data_integrity_check.py` still reports **DATA INTEGRITY VERIFIED**.
- The homepage layout, station explorer, analytics, model insights, reports, the AI assistant backend and the legacy archive.

## Rollback

1. Delete `backend/v2/`, `app/predict/`, `components/platform/predict-view.tsx`, `lib/v2-api.ts` and the two new test files.
2. Restore the modified files from the backup.
3. Remove the router lines from `backend/main.py`.
