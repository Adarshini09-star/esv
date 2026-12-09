# Test report (integrated application, Stage 7, 2026-11-28)

**Environment:** Python 3.13, scikit-learn 1.5.2, FastAPI, Next.js 16.3.3 (production build), PostgreSQL 16, headless Chrome via Playwright.

**How the suites ran.** All results are from the integration workspace `/home/claude/stage7-integration/app`, with its own servers running. The process working directory was checked before testing.

## Exact commands and results

| # | Command (from `app/`) | Result | Log |
|---|---|---|---|
| 1 | `pytest tests/unit --ignore=tests/unit/test_legacy_demo_labels.py` (after the backend stage) | 137 passed, 2 failed. Both needed `components/research/research-view.tsx`, not yet integrated (FileNotFoundError confirmed); both pass in run 3. | — |
| 2 | `./node_modules/.bin/tsc --noEmit -p tsconfig.json` | **exit 0** | `logs/tsc.log` |
| 3 | `pytest tests/unit -v` (after the frontend stage) | **144 passed, 0 failed** | `logs/unit_stageB.txt` |
| 4 | `next build` | **exit 0** (routes `/research` static; `/demo`, `/sign-in`, `/sign-up` dynamic) | `logs/next_build.log` |
| 5 | `TERRASENSE_SCREENSHOTS=… TERRASENSE_BASE_URL=http://localhost:3000 pytest tests/e2e -v` | **15 passed, 0 failed** | `logs/e2e_result.txt` |
| 6 | `pytest tests/integration/test_reports_security.py tests/integration/test_proxy_modes.py -v` | **26 passed, 0 failed** | `logs/integration_result.txt` |
| 7 | (after the 75 s rate-limit window) `pytest tests/integration/test_acknowledgements.py -v` | **10 passed, 0 failed** | same |
| 8 | (FastAPI stopped) `pytest tests/integration/test_backend_down.py -v`, plus a browser check of `/research` | **8 passed, 0 failed**; research page shows the error and no values | `logs/backend_down_result.txt` |
| 9 | `python -B research/scripts/data_integrity_check.py` | **All checks PASS**: hashes, model = Stage 5, v4 approved 2026-11-28, all 155 stations and 4,548 events identical to the Stage 6 source | `logs/data_integrity.txt` |
| 10 | `python scripts/protected_hashes.py` (workspace) | See `integration_report.md` §C | `logs/protected_check_final.txt` |

**Totals:** 144 unit + 15 browser + 36 integration + 8 backend-down = **203 passed, 0 failed**. The TypeScript check and production build pass, and the data integrity check passes. The counts equal the Stage 6 baseline (144 / 15 / 36 / 8), measured afresh on the integrated application.

## Coverage of the Stage 7 checklist

| Area | Verified by |
|---|---|
| Research homepage, station search, classification, rates | e2e `home`, `case1`; unit cases 1–6 |
| Eligible events show probability; in-sample and held-out statements | e2e `case1` (739-75 in-sample, 90.4%), `held_out_event_statement` (739-78, 63.1%); unit `test_period_statements` |
| Reservoir and barrage never show a probability | unit case 4 (all 12 reservoirs), case 5; e2e `case4`, `case5`, `no_probability_widget_for_any_non_river_station` |
| Missing rainfall, unavailable model inputs | unit cases 7, 9; e2e `case9` |
| Invalid identifiers | unit case 10; e2e `case10` |
| No legacy demo values in research | unit `test_no_legacy_demo_values_in_research_api`, `test_research_ui_reads_only_research_endpoints`; e2e `research_page_shows_no_legacy_demo_values` |
| Strict JSON | unit `test_every_response_is_strict_json` (all stations, all events), `test_every_station_and_event_served_over_http` |
| Legacy demo: loads, disclaimer, Simulated Demo Alerts, Simulated Scenario Views, simulated value labels, interactions (navigation to scenario and alert pages, scenario tabs) | e2e `legacy_demo_relabelled_with_disclaimer`; unit `test_legacy_demo_labels.py` (5) |
| Authentication, sign-up and sign-in, saved reports, acknowledgements, PostgreSQL | integration (36), which signs up, signs in, saves and reads reports and acknowledgements through the app against PostgreSQL |
| API proxy, backend down | `test_proxy_modes.py`, `test_backend_down.py` |
| Sign-in prefers research | e2e `sign_in_page_prefers_research`; unit `test_auth_lands_on_research_and_legacy_demo_is_secondary` |
| Desktop and mobile layouts | e2e screenshots 01–14 (1440 px) and `mobile_layout` (390 px, list height and page-length assertions) |
| Existing Phase 0 behaviour | 112 existing unit tests (incl. 26 frontend static-claim tests), `test_existing_endpoints_unchanged` |

## Unresolved issues

None blocking. Notes:
- The two fixture-only cases (new station; missing rainfall).
- The sign-up rate limit in integration tests (run acknowledgements separately).
- The branch is uncommitted pending review.

## Screenshots (`/home/claude/stage7-integration/screenshots/`, from the integrated build)

| File | Shows |
|---|---|
| 01 | Research home |
| 02, 03 | Eligible river station 739 and event probability |
| 03b | Held-out panel |
| 04 | Insufficient history |
| 05, 06 | Reservoirs |
| 07 | Barrage |
| 08 | Unknown type |
| 09 | Missing history |
| 10 | Inputs unavailable |
| 11 | Invalid id |
| 12 | Legacy Phase 0 Demo with disclaimer |
| 12b | Simulated Demo Alerts |
| 13 | Mobile research |
| 14 | Backend unavailable |
