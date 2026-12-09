# Stage 8 change log (relative to the Stage 7 integrated application)

**Totals (by path):** 33 modified, 39 new, 4 removed.
- The 33 modified paths include `app/page.tsx`, which now holds the overview.
- Of the 39 new paths, 37 are new files and 2 are archive moves (`app/legacy/demo/page.tsx`, `app/legacy/dashboard/page.tsx`).
- Of the 4 removed paths, 1 is a move (`app/demo/page.tsx`) and 3 are superseded files.

The full patch is `stage8.patch`.

**Excluded:** `.env` (secret; never read into deliverables or changed), `node_modules`, `.next`, `.git`, `__pycache__`, and the build cache `tsconfig.tsbuildinfo`.

**Not modified:** all research data (`backend/research/data/*`, `research/data_versions/*`), the frozen model, presentation config v1.1, `backend/research/research_presentation_v1.1.json`, `lib/research-api.ts`'s single fetch path, the API proxy, Better Auth (`lib/auth.ts`, `lib/session.ts`), the archived reports and acknowledgements routes, `docs/research/*`, `docs/phase0/*`, `package.json`, `pnpm-lock.yaml` and `requirements.txt`. No dependency was added.

## Database

| File | Change |
|---|---|
| `scripts/migrations/2026-11-29_stage8_research_reports.sql` | **New.** `CREATE TABLE IF NOT EXISTS research_reports …` plus an index. Additive only. |
| `scripts/migrations/2026-11-29_stage8_research_reports.rollback.sql` | **New.** Drops only `research_reports` and its index. |
| `scripts/init_db.py` | Appends the same additive SQL and verifies all 7 tables. |
| `lib/db/schema.ts` | Adds the Drizzle definition `researchReports`. |

## Backend (calculations unchanged; integrity check 26/26)

| File | Change |
|---|---|
| `backend/research/analytics.py` | **New.** Read-only overview, analytics, compare and model-cohort aggregates, built from the station pages' own frames and functions. |
| `backend/research/api.py` | Adds 4 GET routes: `/overview`, `/analytics`, `/compare`, `/model/cohort`. The original 4 routes are source-identical. |
| `backend/research/service.py` | Loads config v1.2; `meta()` strips build-machine paths (hashes kept); `station_list()` adds basin, coordinates, the station page's rate and basis, and eligible counts (cached); new `eligibility_map()`; the store warms at start-up. The other 13 Stage 6 functions are source-identical. |
| `backend/research/research_presentation_v1.2.json` | **New.** Approved config v1.2: the disclaimer's "prototype" becomes "platform"; everything else equals v1.1. |
| `research/configs/research_presentation_v1.2.json` | **New.** Versioned copy of v1.2, byte-identical to the app copy. |
| `backend/main.py` | API title, description and version (`1.0.0`); no endpoint changes. |
| `research/scripts/data_integrity_check.py` | Checks v1.1 unchanged and v1.2 differing by one word; replaces whole-file identity of `service.py`/`api.py` with function-level source identity for every Stage 6 function. All output-equality checks are kept. |

## Web app: new pages and components

| File | Purpose |
|---|---|
| `app/page.tsx` | **Replaced** (the old file moved to the archive). Public overview. |
| `app/stations/page.tsx` | Station explorer route (was `/research`). |
| `app/analytics/page.tsx`, `components/platform/analytics-view.tsx` | Historical analytics and station comparison. |
| `app/model/page.tsx`, `components/platform/model-view.tsx` | Model insights plus the full methodology and limitations. |
| `app/reports/page.tsx`, `app/reports/[id]/page.tsx`, `components/platform/reports-view.tsx` | Reports list and detail; print/PDF, CSV and JSON export; delete. |
| `app/about/page.tsx`, `components/platform/about-view.tsx` | Scope, sources, data versions and hashes, full disclaimer, labelled archive link. |
| `app/legacy/page.tsx` | Archive index with a fictional-data notice. |
| `app/api/research-reports/route.ts`, `app/api/research-reports/[id]/route.ts` | Owner-scoped research reports API; snapshot fetched server-side. |
| `components/platform/shell.tsx` | Platform header (brand, navigation, theme switch, account), skip link, footer. |
| `components/platform/overview-view.tsx` | Overview page. |
| `components/platform/charts.tsx` | Recharts components with theme tokens and no status colours. |
| `components/platform/station-map.tsx` | Latitude/longitude station map, type by marker shape, no basemap. |
| `components/platform/ui.tsx` | Figure tiles with provenance, data tables (text alternatives), load states. |
| `components/platform/save-report.tsx` | "Save station/event report" or "Sign in to save". |
| `components/platform/auth-frame.tsx` | Sign-in and sign-up frame in platform tokens. |
| `lib/brand.ts` | Product name and tagline; `safeNext()` in-app redirect guard. |
| `lib/research-reports.ts` | Reports client; CSV writer (empty cell for missing, never 0); download helper. |
| `lib/research-server.ts` | Server-side research fetch, data-version extraction, same-origin check. |

## Web app: modified

| File | Change |
|---|---|
| `components/research/research-view.tsx` | Station explorer: platform shell; filters for state, basin and "has estimates"; 5 sort orders (missing rates last); rate line per station; map intro; event ordering; peak date and published flood type; save buttons; legacy section removed; the `<dl>` markup fixed; explanation bars stack on mobile. |
| `components/research/research-shared.tsx` | Concise disclaimer in Stage 8 wording; `LIMITATIONS_HREF` points to `/model#limitations`; the old research header removed. The limitation text is unchanged. |
| `lib/research-api.ts` | Types for the new aggregate responses and station-list fields. The only fetch path is still `/api/py/research/`. |
| `app/layout.tsx` | Site title and description in the new identity. |
| `app/globals.css` | `--ts-ink-3` darkened from #6f786c to #5f685c (WCAG AA); chart tokens `--ts-chart-severe` / `--ts-chart-other` for light and dark. |
| `app/sign-in/page.tsx`, `app/sign-up/page.tsx` | Platform frame; validated `?next=`; no legacy link; no "prototype", "Console" or "Analyst". |
| `components/auth-form.tsx` | Platform tokens; labelled inputs with autocomplete; "Sign in" / "Create account"; returns to `next`. |
| `next.config.mjs` | Redirects: `/research` → `/stations`, `/research/limitations` → `/model#limitations`, `/demo` → `/legacy/demo`. |
| `README.md` | Rewritten for the platform: pages, value kinds, data versions, setup on macOS/Linux and Windows, tests, limits. |
| `start.sh`, `start.bat` | Rewritten launchers (fail loudly, lockfile install, `init_db`, `--prod`); `start.bat` has CRLF endings. |

## Archive (moved, function unchanged)

| File | Change |
|---|---|
| `app/demo/page.tsx` → `app/legacy/demo/page.tsx` | Moved; archive title; noindex. |
| `app/page.tsx` (old operational view) → `app/legacy/dashboard/page.tsx` | Moved; sign-in redirect carries `next`; links to the platform and the archive. |
| `components/ts/shell.tsx` | Archive links (`/legacy/demo`, `/legacy/dashboard`); "Back to the TerraSense platform" goes to `/`. |
| `components/ts/legacy-labels.ts` | `researchCta` reads "Back to the TerraSense platform". |
| `components/ts/pages/{alerts,forecasts,monitoring,scenario,stations}.tsx` | `demoHref` set to `/legacy/demo`. |
| `components/ts/pages/settings.tsx` | Mode switch links point to the archive routes. |
| `components/ts/pages/overview.tsx` | The operational-mode subtitle no longer describes monitoring ("Archived dashboard design. No operational data source is connected…"). |

## Removed (content preserved elsewhere)

| File | Replacement |
|---|---|
| `app/research/page.tsx` | `app/stations/page.tsx` (+ redirect) |
| `app/research/limitations/page.tsx` | `app/model/page.tsx` (+ redirect) |
| `components/research/limitations-view.tsx` | `components/platform/model-view.tsx` (same `ModelLimitations`, eligibility and disclaimer cards) |

## Tests

| File | Change |
|---|---|
| `tests/unit/test_research_aggregates_stage8.py` | **New** (10 tests). |
| `tests/integration/test_research_reports_security.py` | **New** (17 tests). |
| `tests/e2e/test_platform_e2e.py` | **New** (17 tests, including axe-core accessibility). |
| `tests/unit/test_research_stage6.py` | v1.2 disclaimer (exact); v1.1 still checked; scans 23 platform files; archive-link rule; adds the v1.2 config test. |
| `tests/unit/test_legacy_demo_labels.py` | Archive routes; safe-return sign-in test replaces the `/research` landing test. |
| `tests/unit/test_research_ui_refinement.py` | Assertions read Model insights (the methodology's new home). |
| `tests/integration/test_proxy_modes.py` | `/` is public; archive and redirect assertions. |
| `tests/e2e/test_research_e2e.py` | `/stations`; no legacy section; exact v1.2 disclaimer; platform-branded sign-in. |

## Documentation

`docs/stage8/`: `README.md`, `implementation_report.md`, `test_report.md`, `change_log.md`, `rollback.md`, `deployment_and_setup.md`.
