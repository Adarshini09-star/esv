# Stage 8 test report (2026-11-29)

**Environment:** Linux; Python 3.13; Node 22.23 / pnpm 12.3.4; Next.js 16.3.3 (production build); FastAPI; PostgreSQL 16; headless Chrome (Playwright); axe-core 4.10.2.

**Procedure:** every result below comes from one final run on the final code, in `/home/claude/stage8-final-build/app` with its own servers. Logs are in `/home/claude/stage8-final-build/logs/final/` and are copied into the deliverable ZIP.

## Results

| # | Command (from the app folder) | Result |
|---|---|---|
| 1 | `./node_modules/.bin/tsc --noEmit -p tsconfig.json` | **exit 0** |
| 2 | `python -m pytest tests/unit -q` | **160 passed**, 0 failed (149 existing + 11 new) |
| 3 | `./node_modules/.bin/next build` | **exit 0**; 20 routes |
| 4 | `TERRASENSE_BASE_URL=http://localhost:3000 python -m pytest tests/integration/test_research_reports_security.py tests/integration/test_proxy_modes.py -v` | **25 passed** (17 new research-report security tests, 8 proxy and routing tests) |
| 5 | (after 80 s) `python -m pytest tests/integration/test_reports_security.py -v` | **18 passed** (archived situation reports, unchanged) |
| 6 | (after 80 s) `python -m pytest tests/integration/test_acknowledgements.py -v` | **10 passed** (archive, unchanged) |
| 7 | `TERRASENSE_SCREENSHOTS=… python -m pytest tests/e2e -v` | **34 passed** (17 station-explorer and archive, 17 new platform tests including 4 accessibility runs) |
| 8 | FastAPI stopped: `python -m pytest tests/integration/test_backend_down.py -v`, plus a browser check of `/`, `/stations`, `/analytics`, `/model` and `/about` | **8 passed**. Every page shows the "could not be loaded … No values are shown" alert and no figures (screenshot 34). |
| 9 | `python -B research/scripts/data_integrity_check.py` | **DATA INTEGRITY VERIFIED** (26/26 PASS) |
| 10 | `python scripts/protected_hashes.py` (workspace) | **2,217 protected files: 0 changed, 0 missing, 0 added** |
| 11 | Clean copy (no `node_modules`, `.next` or `.git`) running `./start.sh --prod` | Frozen-lockfile install succeeded; `init_db.py` verified 7 tables; production build succeeded; `/`, `/stations`, `/model` and `/api/py/research/overview` returned 200 (`logs/fresh_clone_start_sh_prod.log`) |

**Total:** 160 unit + 53 integration + 34 browser + 8 backend-down = **255 tests, all passed** (`pytest --collect-only`: 255). The type check, production build and data integrity check also pass, and the protected files are unchanged.

## New tests

**Unit: `test_research_aggregates_stage8.py` (10) and `test_config_v1_2_only_replaces_prototype_with_platform` (1).**
- The overview totals match the raw CSV and the national average.
- Severity equals peak ≥ danger.
- Breakdowns by month, decade and state sum to the totals.
- Every one of the 155 station rates, bases and eligible counts equals its station page.
- All 3,665 cohort probabilities, historical rates and periods equal their event pages.
- The analytics breakdowns sum to the totals; every severe event falls in an "at or above" bin.
- Rainfall counts and medians are computed from non-missing values only.
- Compare uses station-page values; a reservoir is null, not 0; invalid input returns 400 or 404.
- Responses are strict JSON with no live or forecast claims.
- `/meta` exposes no paths.
- Config v1.2 changes only the one word.

**Integration: `test_research_reports_security.py` (17).**
- Signed-out requests return 401.
- Cross-site writes return 403.
- The snapshot equals the live research API, and data versions are recorded (model `89222322…`, config v1.2).
- The client cannot supply the snapshot or the owner.
- Other users can neither list, read nor delete; missing and foreign ids return identical 404s.
- Nine input-validation cases.
- Invalid id formats return 400.
- The owner can delete.

**Browser: `test_platform_e2e.py` (17).**
- The overview figures equal the API.
- The map has 155 stations and a map click opens the station.
- The archive is not linked.
- Explorer filters and sorting match the API.
- Peak date and published flood type are shown.
- Analytics charts, the rainfall caveat and the compare tool work (the reservoir shows "not applicable").
- Model insights: 3,665 / 3,346 / 319 events, approved evaluation, held-out filter, and row values equal the API.
- About shows the hashes, v1.2 and the labelled archive.
- Reports end to end: sign-up via `next`, save station and event, list, open, the JSON export values equal the API, CSV, delete, sign out.
- Off-site `next` values are refused.
- The dark theme switch persists across pages.
- 4 mobile pages have no horizontal overflow at 390 px.
- **axe-core WCAG 2.1 AA: 0 violations on 11 pages × {light, dark} × {1440 px, 390 px}.**

## Not executed

- **Windows setup (`start.bat`):** no Windows host was available. The file was reviewed against `start.sh` step by step and has CRLF line endings, but it was **not run**.
- **Hosted deployment:** the Docker daemon is unavailable here and no hosting account is linked. **Not tested; deployment readiness is not claimed.**
- **Manual screen-reader testing:** not performed; accessibility was checked with automated axe-core only.

## Screenshots (`screenshots/`, all from this final run)

| File | Page |
|---|---|
| 20, 29 | Overview, light and dark |
| 01, 21 | Station explorer (map; filters and sorting) |
| 02, 03, 03b, 16 | River station, event with estimate, held-out panel, "About this estimate" |
| 04–11 | Eligibility cases: insufficient history, reservoirs, barrage, unknown type, missing history, missing inputs, invalid id |
| 22 | Analytics with comparison |
| 23, 28 | Model insights, light and dark |
| 15 | Methodology and limitations (reached through the old `/research/limitations` address) |
| 24, 25 | About, archive index |
| 26, 27 | Reports list, event report |
| 12, 12b | Archived Phase 0 demo |
| 13, 30–33 | Mobile |
| 34 | Backend unavailable |
