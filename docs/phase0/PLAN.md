# Phase 0 — Make it honest: implementation plan

Scope: remove simulated values presented as real, fix field bindings, protect reports, label every value's
source, separate demo mode from operational views. **Out of scope:** Phase 1 (real data ingestion, Karnataka
basin selection and CWC coverage check), new external datasets, a full UI redesign, model retraining.

## 0. Baseline and rollback

| Item | State |
| --- | --- |
| Baseline commit | `132e8a6`, tag `phase0-baseline` — the repository exactly as uploaded |
| Baseline type check | `tsc --noEmit`: 0 errors |
| Baseline build | `next build`: succeeds |
| Baseline runtime | FastAPI `/health` OK; Next.js serves `/` (redirects to `/sign-in`) |
| Baseline security test | 5 passed, 4 failed (anonymous list/read/delete succeed; anonymous create returns 500) |
| Baseline backend-down | `/api/py/risk/*` returns HTTP 500 (rewrite proxy); browser-side fake model still seeds what-if |

Rollback: `git checkout phase0-baseline` (or `git revert` the Phase 0 commits). The database change is additive
(three nullable/defaulted columns), so rolling back the code does not require rolling back the database.

## 1. Design decisions

1. **Data mode is explicit.** Every data endpoint takes `mode`. `mode=demo` serves the hardcoded demo values,
   labelled as demo. Any other request (no mode, or `mode=operational`) returns **503
   `operational_data_unavailable`**, because no operational source exists until Phase 1. Operational views can
   therefore never silently receive simulated data.
2. **Demo mode is a separate route** (`/demo`) with a persistent banner. Guests land there. Signed-in users
   land on the operational view, which states that no operational source is connected and links to the demo.
3. **No substitute numbers.** If FastAPI is unreachable, the proxy returns **503 `backend_unavailable`** and
   the dashboard shows an error state. The browser-side model is deleted.
4. **Water-quality and soil scores are removed** from the response and from the decision. Soil saturation
   remains only as a flood-model input. Water parameters, vegetation cover and compaction are removed from
   the demo readings (no defensible purpose or source).
5. **Decision text names the hazard that triggered it**; heat can no longer produce a flood-barrier directive.
   All decisions in demo mode carry `actionable: false`.
6. **Heat index outside the NWS chart range** (air temperature above 110 °F / 43.3 °C, or heat index above
   137 °F / 58 °C) is returned with `within_valid_range: false`, no score, and is excluded from the decision.
7. **The explanation is relabelled**, not replaced: key renamed `feature_influence`, `method:
   importance_x_deviation`, `is_shap: false`. Real SHAP is Phase 2.
8. **Model output is labelled** as trained on synthetic data; `model_confidence` is removed. Stored
   `metrics.json` is not edited; the API wraps it with provenance.

## 2. File-by-file task list

IDs are referenced in the dependency graph below. "S" marks a security-sensitive change.

### Backend (Python)

| ID | File | Change |
| --- | --- | --- |
| B1 | `backend/main.py` | `mode` handling and 503 for operational; provenance block and per-reading units on every response; `generated_at` replaces `updated_at`; remove `model_confidence`; remove water/soil from response; what-if keeps the 24–72 h antecedent rain instead of `72h = 2.1 × 24h`; alerts without invented timestamps and without the "100% transmission integrity" item; history labelled synthetic; `/ml/metrics` wrapped with provenance; `/health` reports data-mode availability |
| B2 S | `backend/main.py` | CORS restricted to `ALLOWED_ORIGINS` (default localhost:3000), credentials off |
| B3 | `backend/services/environmental_engine.py` | Heat validity flag; AQI labelled as indicative (pre-2024 EPA PM2.5 table, single readings); water and soil functions removed |
| B4 | `backend/services/decision_engine.py` | Composite over Flood, Heat (valid only), Air; hazard-specific decision text; `data_mode` and `actionable`; explanation relabelled |
| B5 | `backend/ml/train_flood_model.py` | Correct the false "time-ordered split" comment only. No retraining |
| B6 | `scripts/build_dataset_pipeline.py` | Remove derived river gauge and soil saturation, hardcoded water and soil values, and false source labels |
| B7 | `scripts/init_db.py` | Add `dataMode`, `inputsJson`, `modelVersion` columns to `saved_reports` |

### Frontend (TypeScript)

| ID | File | Change |
| --- | --- | --- |
| F1 | `app/api/py/[...slug]/route.ts` | Pure proxy: forward status and body; 503 `backend_unavailable` on connection failure or timeout; no data of its own |
| F2 | `next.config.mjs` | Remove the conflicting rewrite and `ignoreBuildErrors` |
| F3 | `lib/simulation-engine.ts` | Delete |
| F4 | `components/intelligence-dashboard.tsx` | `mode` prop; demo fetches use `mode=demo`; error and unavailable states; no default numbers; saving disabled without a session; report payload includes mode, inputs, model version |
| F5 | `components/dashboard/source-tag.tsx` (new) | Small tag showing source type and source |
| F6 | `components/dashboard/overview-tab.tsx` | Correct fields; Flood, Heat, Air only; source tags; remove "98% Acc", "128m", static text |
| F7 | `components/dashboard/environment-tab.tsx` | Readings from `sensor_readings`; remove water and soil sub-tabs and static thresholds/claims |
| F8 | `components/dashboard/predictions-tab.tsx` | `predicted_flood`; synthetic-data notice on metrics; remove "Audited cross-validation", latency claim; relabel explanation |
| F9 | `components/dashboard/decision-engine-tab.tsx` | Correct 40/60 weights; remove stations/frequency/latency/"Live pipeline" text |
| F10 | `components/dashboard/what-if-tab.tsx` | Server result only; remove "Real-time live inference" badge; scenario label |
| F11 | `components/dashboard/alerts-tab.tsx`, `history-tab.tsx`, `locations-tab.tsx`, `reports-tab.tsx`, `save-report-modal.tsx` | Read `message`; demo/synthetic labels; remove "cryptographically timestamped", "Neon" claims; show report mode |
| F12 | `app/page.tsx`, `app/demo/page.tsx` (new) | `?guest=true` → `/demo`; signed-in → operational view; database error → error, never silent guest fallback |
| F13 | `app/sign-in/page.tsx`, `app/sign-up/page.tsx`, `app/layout.tsx` | Remove "98% Acc" and "real-time"/"autonomous" claims; demo link to `/demo` |
| F14 S | `components/auth-form.tsx` | Remove "Fill demo credentials" (a shared, publicly known account) |
| F15 S | `app/api/reports/route.ts`, `app/api/reports/[id]/route.ts` | 401 without a session; every query scoped to the session user; input validation; store mode, inputs, model version |
| F16 S | `lib/auth.ts` | No hardcoded secret: required in production (start-up error), random per-process secret with a warning in development |
| F17 | `lib/db/schema.ts` | Same three columns as B7 |

### Tests, docs, config

| ID | File | Change |
| --- | --- | --- |
| T1 | `tests/unit/test_api_phase0.py` (new) | Mode enforcement, labels, no fabricated fields, heat validity, decision fixes, what-if rain |
| T2 | `tests/unit/test_frontend_static_claims.py` (new) | No banned claims or hardcoded measurements in UI source; no import of the deleted simulation engine |
| T3 | `tests/unit/test_frontend_contract.py` (new) | Every API field the dashboard reads exists in a real demo response |
| T4 S | `tests/integration/test_reports_security.py` (new) | Two users plus anonymous: list, read, create, delete |
| T5 | `tests/integration/test_backend_down.py` (new) | FastAPI stopped → 503 and no numeric output; operational → 503 |
| T6 | `tests/verify_system.py` | Updated to the new API; no accuracy-threshold assertion |
| D1 | `README.md` | Rewritten: what exists, data status, limits |
| D2 | `.env.example` | `ALLOWED_ORIGINS`; secret marked required |

## 3. Dependencies between changes

- B3 → B4 → B1: the engine and decision changes define the response shape that B1 returns.
- B1 → F6–F11 and T1/T3: the frontend reads the new fields; the contract test pins them.
- F3 (delete) requires F4 and F10 first, which are its only importers (plus F1).
- F1 and F2 together: removing the rewrite (F2) makes the route handler (F1) the only path, so both land together.
- B7 + F17 → F15: report routes write columns that must exist. Run `scripts/init_db.py` before starting the app.
- F12 → F4 (mode prop) and F13 (links).
- F16 needs `BETTER_AUTH_SECRET` in `.env` for production builds and runs.
- T4 needs F15 + a running app + Postgres; T5 needs F1 + B1.

## 4. Security-sensitive changes and how they are tested

| Change | Risk addressed | Test |
| --- | --- | --- |
| F15 report routes require a session and scope to it | Anonymous list/read/delete of all reports (confirmed at baseline) | T4: anonymous list, read, create, delete → 401; user B list excludes A's report, read and delete → 404; A's report survives both attempts; owner create/read/delete works |
| F16 no hardcoded auth secret | Forged sessions using the public fallback secret | Start the production server without the variable and confirm it refuses to run; grep test that the old literal is gone |
| F14 remove shared demo credentials | Shared account exposes every demo user's reports to each other | T2 grep: the credential strings are absent |
| B2 CORS allow-list | Any website can call the API from a browser | T1: a disallowed origin gets no `access-control-allow-origin`; the allowed origin does |
| F12 no silent guest fallback on database error | Auth failure silently granting access | Manual check: stop Postgres, `/` returns an error page, not the dashboard |

## 5. Expected behaviour of each modified endpoint

FastAPI (reached through the Next.js proxy at `/api/py/...`):

| Endpoint | `mode=demo` | No mode / `mode=operational` | Other |
| --- | --- | --- | --- |
| `GET /health` | — | — | 200; `data_modes.demo = "available"`, `data_modes.operational = "not_configured"`; model training data `synthetic` |
| `GET /locations` | 200; four demo sites, each `data_mode: "demo"`; `provenance.source_type = "demo"` | 503 `operational_data_unavailable` | invalid mode → 422 |
| `GET /environmental/{id}` | 200; `sensor_readings`, `readings` with units, `provenance`, `generated_at`, `observed_at: null` | 503 | unknown id → 404 |
| `GET /risk/{id}` | 200; flood (rule score, model probability labelled synthetic), heat (with validity), air (indicative), decision (`actionable: false`), `feature_influence` (`is_shap: false`); no water or soil | 503 | unknown id → 404 |
| `POST /risk/{id}/what-if` | 200; baseline vs scenario, `data_mode: "demo"`, `scenario: true`, `assumptions` list | 503 | input out of range → 422 |
| `GET /history/{id}` | 200; points plus `series_type: "synthetic"` | 503 | — |
| `GET /alerts/{id}` | 200; alerts computed from demo values, `triggered_at: null`, `data_mode: "demo"`; no system-integrity alert | 503 | — |
| `GET /ml/metrics` | — | — | 200; stored metrics plus `provenance.training_data = "synthetic"` and a warning |

Next.js:

| Endpoint | Behaviour |
| --- | --- |
| `ANY /api/py/*` | Forwards method, query and body to FastAPI; returns FastAPI's status and JSON unchanged. Connection failure or 10 s timeout → 503 `{"error":"backend_unavailable"}`. Never returns data of its own |
| `GET /api/reports` | 401 without session; 200 with only the caller's reports (optional `location` filter) |
| `POST /api/reports` | 401 without session; 400 if title/location/summary missing or `dataMode` not `demo`/`operational`; 201 with the created report owned by the caller |
| `GET /api/reports/{id}` | 401 without session; 400 bad id; 404 if missing or owned by someone else; 200 otherwise |
| `DELETE /api/reports/{id}` | 401 without session; 400 bad id; 404 if missing or owned by someone else (nothing deleted); 200 otherwise |
| `GET /` | Signed in → operational view; signed out → `/sign-in`; `?guest=true` → `/demo`; auth check error → error message |
| `GET /demo` | Demo dashboard with banner; works signed in or out; saving reports requires sign-in |

## 6. Working functionality preserved

Sign-in and sign-up; report create, list, view, delete for signed-in users (now also tagged with mode); all
FastAPI endpoints (now explicit about mode); the what-if mechanism (server-side); the trained model and its
inference (unchanged artifact); heat index and AQI calculations; theme toggle; location switching.

Behaviour that changes on purpose: signed-in users no longer see demo numbers on the main view without
choosing demo mode; water and soil scores are gone; guests use `/demo` instead of `/?guest=true` (which
redirects).
