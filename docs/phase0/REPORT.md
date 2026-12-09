# Phase 0 — Implementation report

Phase 0 is implemented. No Phase 1 work was started: no external datasets were added, the flood model
was not retrained, and the UI was not redesigned. Every result below comes from tests that were run;
the raw output is in `test-results.txt` and the screenshots are in `screenshots/`.

- Baseline: commit `132e8a6`, tag `phase0-baseline`.
- Phase 0: one commit on top of it (`git diff phase0-baseline` shows every change).
- Rollback: `git checkout phase0-baseline`. The database change only adds columns, so rolling back the
  code does not require undoing it.

## 1. Results at a glance

| Requirement | Result | Evidence |
| --- | --- | --- |
| Simulated values are labelled | Every API response carries `data_mode` and `provenance`. Every value on screen carries a source tag, and each demo page shows a banner | Unit tests `test_demo_responses_are_labelled`, `test_risk_response_labels_and_no_fabricated_fields`; browser check: 6 tags on Overview, 16 on Readings; screenshots 01–07 |
| Operational views never use simulated data | Requests without `mode=demo` get 503 `operational_data_unavailable`; the signed-in main view shows "No operational data source connected", with no values and no demo banner | `test_operational_or_missing_mode_is_refused` (10 cases), `test_operational_view_gets_no_demo_data` (4); screenshot 08 |
| A failed backend produces no predictions | Proxy returns 503 `backend_unavailable` with no numbers in the body; dashboard shows "Analysis backend unavailable" on every tab; if the backend fails mid-session, the what-if panel clears its last result | `test_backend_down.py` (8 passed); browser checks: 0 values on screen; screenshots 11–12 |
| Users cannot access or delete other users' reports | Requests without a session get 401; a different user gets 404 and the report survives; an owner id sent in the request body is ignored | `test_reports_security.py`: **18 passed** (baseline: 4 of the original 9 failed) |
| The application builds and runs | `next build` passes with type checking now on (the baseline skipped it); FastAPI and Next.js run; every route returns the expected status | `test-results.txt`; smoke test in section 5 |

Test totals on the final code: **78 unit + 26 integration (backend up) + 8 integration (backend down) = 112 passed, 0 failed.**
The verification script `tests/verify_system.py` also passed against local PostgreSQL.

## 2. What changed, file by file, and why

### Backend

| File | What changed | Why |
| --- | --- | --- |
| `backend/main.py` | Rewritten around explicit modes. `mode=demo` serves demo values tagged with `data_mode`, `provenance` and per-reading units; anything else gets 503. `updated_at` (request time presented as the observation time) replaced by `generated_at`, with `observed_at: null`. `model_confidence` removed; model output labelled `training_data: synthetic`, `calibrated: false`. Water-quality, vegetation and compaction values removed from the demo data. What-if keeps the rain that fell 24–72 h ago (it no longer sets 72 h rain to 2.1 × 24 h rain) and rejects 72 h rain below 24 h rain. Alerts: no invented timestamps, and the "100% transmission integrity" message is gone. History labelled `series_type: synthetic`. `/ml/metrics` wrapped with provenance. CORS limited to `ALLOWED_ORIGINS`, credentials off. The model no longer falls back to a formula when the artifact is missing; it returns 503 | Labelling, separating the modes, removing invented values, security |
| `backend/services/environmental_engine.py` | Water and soil score functions deleted. Heat index above the NWS chart range (air above 43.3 °C or index above about 58 °C) is returned unscored with `within_valid_range: false`. AQI and flood rule index carry `method` text stating their limits | Water and soil methods were not recognised; the heat index cannot be trusted outside its valid range; honest labelling |
| `backend/services/decision_engine.py` | Combined score now covers only flood, heat (when within the valid range) and air. Directive text depends on the hazard that triggered it. Adds `data_mode`, `actionable` (false in demo) and the actual 40/60 weights. `explain_prediction` renamed in the output to `feature_influence`, with `is_shap: false` and an explanatory note | Harbor Coastline was rated Critical because of water quality, and East Valley got a flood-barrier directive because of heat. The explanation was presented as SHAP |
| `backend/ml/train_flood_model.py` | Comment only: the "time-ordered split prevents leakage" claim is corrected | The rows have no time order |
| `scripts/build_dataset_pipeline.py` | No longer derives river stage or soil saturation from formulas, no longer hardcodes water or soil values, and no longer substitutes defaults for missing values. False source labels ("calibrated with IMD / NOAA", "CPCB & WHO", "Live Environmental Observations") replaced with accurate ones | The metadata attributed synthetic data to real agencies |
| `scripts/init_db.py` | Adds `dataMode` (default `unknown` for older reports), `inputsJson` and `modelVersion` columns, plus an index on `userId` | Reports record what produced them |
| `requirements.txt` | `scikit-learn==1.5.2` | The model was saved with 1.5.2; newer versions warn that results may be invalid. Pinning this version reproduces the stored metrics without warnings |

### Frontend

| File | What changed | Why |
| --- | --- | --- |
| `app/api/py/[...slug]/route.ts` | Now a pure proxy: forwards status and body; returns 503 `backend_unavailable` on connection failure or a 10-second timeout; path allow-list | It used to serve its own constants and an imitation model |
| `next.config.mjs` | Rewrite and `ignoreBuildErrors` removed | The rewrite overrode the route handler; type errors were being ignored |
| `lib/simulation-engine.ts` | **Deleted** | It imitated the model in the browser, showed its result first on every load, and kept it on screen when the server failed |
| `lib/api.ts` (new) | Typed API client and response types; maps 503 and 404 to explicit error states | Ends field-name drift between the API and the UI |
| `lib/session.ts` (new) | `requireUserId()`: 401 without a session, 503 if the session cannot be checked; strict report-id parsing | One shared rule for all report routes |
| `lib/auth.ts` | Hardcoded secret removed. Production: an error if the secret is missing or shorter than 32 characters. Development: a random secret for each server process, with a warning. Build step: a throwaway value | Anyone could have used the public secret to forge sessions |
| `lib/db/schema.ts` | Same three columns as `init_db.py` | Keeps the schema in step |
| `app/api/reports/route.ts`, `app/api/reports/[id]/route.ts` | Session required; every query is limited to the session user; owner always taken from the session; input validation (lengths, JSON, `dataMode`); another user's report gets the same 404 as a missing one | Requests without a session could list, read and delete all reports |
| `app/page.tsx` | Operational view (`mode="operational"`). `?guest=true` redirects to `/demo`. A failed session check shows an error page instead of opening the dashboard as a guest | Operational views must never show simulated data silently |
| `app/demo/page.tsx` (new) | Separate demo mode, open to everyone; signing in is needed only to save reports | Clearly labelled demo mode |
| `app/sign-in/page.tsx`, `app/sign-up/page.tsx`, `app/layout.tsx` | Removed "ML Random Forest (98% Acc)", "real-time", "autonomous"; demo link goes to `/demo` | Unsupported claims |
| `components/auth-form.tsx` | "Fill demo credentials" removed | It filled in a shared, publicly known account, so everyone using it could see each other's reports |
| `components/intelligence-dashboard.tsx` | `mode` prop; no default numbers; loading, error and unavailable states; what-if results come only from the server (debounced; a newer request supersedes an older one); saving disabled without a session; reports store the data mode, inputs and model version | No fabricated values; correct report records |
| `components/dashboard/source-tag.tsx` (new) | `SourceTag` (Demo value, Synthetic series, Scenario, Model trained on synthetic data), `DemoBanner`, `DataUnavailable` | One visible way to show where a value comes from |
| `overview-tab.tsx` | Flood, heat and air only, with correct fields and tags; trend chart shows river stage and rainfall, labelled synthetic | Fixed the 78% saturation and 7.2 mg/L dissolved oxygen shown for every site; removed "98% Acc" and "128m" |
| `environment-tab.tsx` (now "Readings") | Values read from `sensor_readings`; water and soil sections removed; units and notes shown | Fixed 4.15 m and 45 mm being shown for every site |
| `predictions-tab.tsx` (now "Model") | Uses `predicted_flood`; synthetic-data warning; base rate shown beside the metrics; "Audited cross-validation" and latency claims removed; explanation relabelled as not SHAP | It always said "No imminent flood", and its claims were false |
| `decision-engine-tab.tsx` | Shows the actual 40/60 weights (the old tab showed them reversed); removed "12 stations", "Every 60 seconds", "< 120 ms", "Live pipeline synced" | Static text presented as system state |
| `what-if-tab.tsx` | Server results only; labelled as a scenario; shows the assumptions used; heat shown as "not scored" when out of range; the "Real-time live inference" badge and emojis removed | No browser-side imitation |
| `alerts-tab.tsx`, `history-tab.tsx`, `locations-tab.tsx` | Read `message` (it used to read a field that did not exist); labelled demo or synthetic; no invented times | Field fix and labelling |
| `reports-tab.tsx`, `save-report-modal.tsx` | Data-mode column and label; removed "cryptographically timestamped" and "Neon" claims; error state; save disabled without data | Honest labels; traceable reports |

### Tests and documentation

| File | Purpose |
| --- | --- |
| `tests/unit/test_api_phase0.py` (45 tests) | Modes, labels, removed fields, decision fixes, heat validity, what-if, CORS |
| `tests/unit/test_frontend_static_claims.py` (26) | Banned claims, credentials and secret absent from UI source; no numeric fallbacks; simulation engine and proxy data gone |
| `tests/unit/test_frontend_contract.py` (7) | Every `riskData.…` field the components read exists in a real response for every site. Run against the original code, it flags exactly the mismatches found in the audit |
| `tests/integration/test_reports_security.py` (18) | Two users plus anonymous requests: list, read, create, delete, owner spoofing, malformed ids, data mode |
| `tests/integration/test_proxy_modes.py` (8) | Operational refusal through the proxy, labels, status pass-through, path injection, page redirects |
| `tests/integration/test_backend_down.py` (8) | 503 and no numbers with FastAPI stopped |
| `tests/verify_system.py` | Updated to the new API; accuracy-threshold assertion removed |
| `README.md`, `.env.example` | Rewritten to describe what exists and its limits; secret marked required; `ALLOWED_ORIGINS` added |

## 3. Demonstrations

**Simulated values are labelled.** On `/demo` the banner reads "Demo mode — not real data …". The Overview shows six
source tags (demo, model-synthetic, synthetic), the Readings tab 16 (one per value), and the what-if panel a
"Scenario" tag. No "98%" appears anywhere (screenshots 01–07).

**A failed backend does not produce predictions.**
- With FastAPI stopped, `GET /api/py/risk/east-valley?mode=demo` returns `503 {"error":"backend_unavailable", …}`.
  The baseline returned a 500 error here, but its browser-side imitation model still produced a probability.
- The page shows "Analysis backend unavailable" with no values (screenshot 11).
- With the backend stopped mid-session, moving a what-if preset replaces the 33.6% result with the error (screenshot 12).

**Users cannot reach other users' reports.** In the baseline, requests without a session could read and delete any report
(4 of 9 security tests failed). After Phase 0, all 18 pass. User B gets 404 on A's report, and A's report survives B's
delete attempt and an anonymous one.

**Builds and runs.** `next build` succeeds with type checking on, also when `BETTER_AUTH_SECRET` is empty at build time.
Smoke test on the running app: `/` 307 → sign-in, `/sign-in` 200, `/sign-up` 200, `/demo` 200, `/?guest=true` 307 → demo,
`/api/py/health` 200, `/api/py/risk/riverbend?mode=demo` 200, `/api/py/risk/riverbend` 503, `/api/reports` 401.

## 4. Other security checks run

| Check | Result |
| --- | --- |
| Production server with an empty `BETTER_AUTH_SECRET` | The process starts, but every route that uses authentication returns 500 and logs "BETTER_AUTH_SECRET is missing or too short". No request is served with a guessable secret. Note: this is per request, not a refusal to start |
| Database stopped, signed-in user opens `/` | Error page "Sign-in service unavailable"; the dashboard is not rendered (before: opened as a guest) |
| Database stopped, `/api/reports` | Signed-in caller: 503 "Could not verify session." Anonymous: 401. Recovers when the database returns |
| CORS | `http://localhost:3000` allowed; other origins get no `access-control-allow-origin`; no credentials header |

## 5. Deviations from the plan, and known limits

- **API types are written by hand** (`lib/api.ts`), not generated from OpenAPI, because the backend has no response models
  yet. The contract test covers the risk this leaves.
- **A missing auth secret fails each request, not server start-up** (see section 4).
- **Not in the plan but added:** `lib/session.ts`, `tests/integration/test_proxy_modes.py`, the scikit-learn pin,
  and a few nav labels ("Predictions & ML" → "Model", "Environment" → "Readings").
- **Riverbend's prototype decision is now heat-driven.** Flood is 43 and heat 49, both Moderate; the prototype rule takes
  the higher score. The rule is unchanged from the original; Phase 3 replaces these rules.
- **Unchanged and still labelled as limits:** the fictional sites (with coordinates near Boston), the uncalibrated flood
  rule index, the 40/60 weighting, AQI with pre-2024 PM2.5 breakpoints, the synthetic-trained model.
- **Not tested:** `vercel.json` deployment, `start.bat`, dark mode, mobile layouts.
- **Better Auth rate-limits sign-ups**, which can affect repeated test runs; the tests wait between runs.
- The error page for a failed session check returns HTTP 200 with an error message, not 503.
- Reports saved before Phase 0 show the data mode "Unknown (pre-Phase 0, demo values)".
