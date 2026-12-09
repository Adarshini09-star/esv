# Stage 8 implementation report: final build

**Date:** 2026-11-29.
**Branch:** `stage8-final-build` (isolated copy at `/home/claude/stage8-final-build/app`). Nothing was committed or pushed.

**Baseline:** the Stage 7 integrated application, including the approved UI refinement. An unmodified snapshot is kept at `/home/claude/stage8-final-build/baseline_stage7`, and the original Stage 7 workspace is untouched.

**Authorisation:** Stage 8 Final Build Authorisation, 2026-11-29. That includes approval of presentation configuration v1.2.

**Product identity:** TerraSense — Historical Flood Intelligence and Decision-Support Platform.

---

## 1. Summary

The audit roadmap (FINAL_BUILD_GAP_REPORT.md §11) was implemented in this order:

| Step | Gap-report findings | Result |
|---|---|---|
| 1. Public overview, routes and navigation | F-01, F-04 | `/` is a public overview. There is one platform shell with six primary sections; old addresses redirect. |
| 2. Branding and disclaimer (config v1.2) | F-11 | Every judge-facing page uses the new identity. Config v1.2 changes only "prototype" to "platform", and v1.1 is kept. |
| 3. Legacy archive | F-04 | `/legacy`, `/legacy/demo` and `/legacy/dashboard` work unchanged in function. They are linked only from the labelled archive section on About. |
| 4. Overview dashboard and aggregate API | F-02 | `GET /research/overview` reconciles with the station and event pages (unit tests). |
| 5. Research reports | F-03, F-09, F-13 | Additive `research_reports` table and an owner-scoped API whose snapshot is fetched by the server. Save, list, open, print/PDF, CSV/JSON export and delete all work. There is an account control in the header. |
| 6. Station explorer | F-08, F-19 | Filters for state, basin and "has estimates"; five sort orders; a station map; event ordering; peak date and published flood type shown. |
| 7. Historical analytics | F-06 | Duration, peak level against the danger level, rainfall medians, seasonality, years, basins and station types; compare 2–4 stations. |
| 8. ML insights | F-07 | `/model` lists all 3,665 eligible events (in-sample and held-out) with a scatter of estimate against historical rate, a descriptive summary and the approved evaluation, followed by the full methodology. |
| 9. Accessibility | F-05, F-14, F-17, F-18 | 0 axe-core WCAG 2.1 AA violations on 11 pages, in light and dark mode, at desktop and mobile widths. |
| 10. Backend hygiene | F-20, F-22 | No build-machine paths in `/research/meta`. API title and version updated. |
| 11. Setup and launchers | F-24, F-16 | `start.sh` and `start.bat` rewritten. `start.sh --prod` was verified from a clean copy on Linux. |
| 12. Documentation | F-10, F-11 | README rewritten; this folder added. |

## 2. Architecture (final)

```
Browser ── PlatformShell (header: brand, 6-section nav, theme switch, account; skip link; footer qualification)
  /                Overview          components/platform/overview-view.tsx    → /research/overview
  /stations        Station explorer  components/research/research-view.tsx    → /research/stations, /stations/{g}, /events/{e}
  /analytics       Analytics+compare components/platform/analytics-view.tsx   → /research/analytics, /research/compare
  /model           Model insights    components/platform/model-view.tsx       → /research/model/cohort, /research/meta
  /reports(/[id])  Reports (sign-in) components/platform/reports-view.tsx     → /api/research-reports(/id)
  /about           About & sources   components/platform/about-view.tsx       → /research/meta
  /sign-in, /sign-up  (AuthFrame; ?next= validated in-app path)
  /legacy, /legacy/demo, /legacy/dashboard   ARCHIVE (unchanged Phase 0 code, not linked from the platform)
        │
Next.js route handlers
  /api/py/[...slug]          unchanged pure proxy to FastAPI
  /api/auth/[...all]         Better Auth (unchanged)
  /api/research-reports      NEW: owner-scoped; snapshot fetched server-side from FastAPI (lib/research-server.ts)
  /api/reports, /api/acknowledgements   unchanged (archive)
        │                                              └── PostgreSQL: + research_reports (additive)
FastAPI backend/main.py
  /research/meta|stations|stations/{g}|events/{e}   unchanged calculations (service.py)
  /research/overview|analytics|compare|model/cohort NEW read-only aggregates (backend/research/analytics.py)
  legacy endpoints                                  unchanged
```

**Data flow.** Every browser request for research data goes through `lib/research-api.ts` (`research()`) and the existing proxy. Reports use `lib/research-reports.ts`. Unit tests check that no platform page calls `fetch` directly.

## 3. Data and model integrity decisions

- **Aggregates use the station pages' own frames and functions.**
  - Included events are `~excluded & severe.notna()`, the same as `national_prior()` and `_history()`.
  - Severity is the derived `severe` flag, never `flood_type_published`.
  - Station rates in the explorer, overview and compare views come from `station_list()`, which calls the station page's `_history()`.
  - Eligibility comes from `eligibility()`, computed once per event and cached in `eligibility_map()`.
  - Cohort probabilities come from the same frozen model's `predict_proba`.
- **Reconciliation tests (`tests/unit/test_research_aggregates_stage8.py`):**
  - the totals equal the national average (4,239 included events, 1,424 severe);
  - every breakdown sums to those totals;
  - all 155 station rates and bases equal their station pages;
  - all 3,665 cohort probabilities equal their event pages (within 6×10⁻⁷ after 6-decimal rounding);
  - missing rainfall is counted, never zero-filled;
  - the peak-against-danger bins put every severe event at or above 0 m.
- **The integrity check was strengthened, not removed.**
  - Stage 7's `data_integrity_check.py` required `service.py` and `api.py` to be byte-identical to Stage 6. The approved Stage 8 changes add code to those files, so the check now compares source function by function.
  - All 13 Stage 6 calculation functions in `service.py` (`_history`, `eligibility`, `national_prior`, `station`, `event`, `_explain`, `_period`, `_load_model`, …) must be source-identical. Only `meta`, `station_list` and `get_store` may differ.
  - The four original routes in `api.py` must be identical.
  - All output-equality checks are unchanged: 155 stations and 4,548 events identical to the Stage 6 source.
  - Result: 26 of 26 checks pass.
- **Config v1.2.**
  - `research/configs/research_presentation_v1.2.json` and its app copy differ from v1.1 only in `version`, `date`, `supersedes`, the disclaimer word "prototype" → "platform", an added `changes_from_v1_1` note, and an `approval` record (project owner, 2026-11-29).
  - v1.1 is unchanged (hash `0aa4aa60…`).
  - A unit test and the integrity check both verify that every other field is identical.
- **No change to:** INDOFLOODS data, classification v4, station metadata v2, the frozen model, its features, eligibility rules or thresholds, or any Stage 1–7 deliverable. The protected-file check covers 2,217 files, now including the Stage 7 workspace and earlier deliverable ZIPs: 0 changed, 0 missing, 0 added.
- **Missing values** stay null and are shown as "Not available". Sorting puts missing rates and peaks last, never at 0. CSV export writes empty cells.
- **Colour.**
  - No red, amber or status colours are used for severity or probability.
  - Charts use a two-step brand-green pair (`--ts-chart-severe` / `--ts-chart-other`, light and dark).
  - Map markers encode station *type* by shape.
  - The palette validator gives ΔE 43 under CVD simulation and normal vision. Its lightness and chroma flags apply to categorical palettes; this is an ordered two-step pair in the muted brand green. The low contrast of the light tone is covered by the table view that every chart has.

## 4. Research reports (security design)

- **Table:** `research_reports`, additive (`scripts/migrations/2026-11-29_stage8_research_reports.sql`, also applied by `scripts/init_db.py`). The columns are id, userId (FK, cascade), kind (CHECK station|event), targetId, title, note, snapshotJson, dataVersionsJson and createdAt. No column has a score or level, and no default invents a value.
- **Authentication and ownership:**
  - The existing `requireUserId()` gives 401 without a session and 503 if the session check fails.
  - The owner comes only from the session.
  - Missing and foreign ids return the same 404 body.
  - Invalid ids return 400.
- **Snapshot integrity.** The server fetches `/research/stations/{g}` or `/research/events/{e}` plus `/research/meta` from FastAPI. Body fields such as `snapshotJson`, `userId` and `snapshot` are ignored; a test covers this.
- **Input validation:**
  - kind and targetId are checked by regex;
  - title is limited to 300 characters and note to 2,000;
  - the snapshot is limited to 500 KB;
  - a non-object body returns 400.
- **Cross-site requests.** POST and DELETE with a foreign `Origin` return 403. This is on top of SameSite=Lax cookies.
- **Sign-in return.** `?next=` is accepted only as an in-app path (`lib/brand.ts safeNext`). An e2e test checks that `//`, `https:`, `/\` and `javascript:` are refused.
- **The existing `saved_reports` and acknowledgements are untouched.** They remain part of the archive, and their tests still pass (18 and 10).

## 5. Legacy archive (non-breaking isolation)

- `app/demo/page.tsx` moved to `app/legacy/demo/page.tsx`, and `app/page.tsx` (the old operational view) moved to `app/legacy/dashboard/page.tsx`. Neither changed in function.
- Internal legacy links were repointed: the demo is now `/legacy/demo`, the dashboard `/legacy/dashboard`, and "Back to the TerraSense platform" goes to `/`.
- One legacy sentence that described monitoring was reworded: "Monitor river conditions, assess emerging flood risks…" became "Archived dashboard design. No operational data source is connected…".
- `/legacy` is a labelled index. The archive is linked only from the About page's "Archive: earlier interface study" section.
- Redirects keep old links working: `/demo` → `/legacy/demo`, `/research` → `/stations` (query kept), `/research/limitations` → `/model#limitations`.

## 6. Removed or superseded files

| File | Why | Where the content is now |
|---|---|---|
| `app/research/page.tsx` | Route renamed | `app/stations/page.tsx` (`/research` redirects) |
| `app/research/limitations/page.tsx`, `components/research/limitations-view.tsx` | Methodology merged into Model insights | `components/platform/model-view.tsx` (`ModelLimitations`, eligibility and full-disclaimer cards are unchanged components); `/research/limitations` redirects |
| `app/demo/page.tsx`, `app/page.tsx` (old) | Archived | `app/legacy/demo/page.tsx`, `app/legacy/dashboard/page.tsx` (moved, function unchanged) |

## 7. Tests changed (none weakened)

| Test | Change | Reason |
|---|---|---|
| `test_research_stage6.py::test_disclaimer_is_the_mandated_text` | Expected text now v1.2. The assertion is still exact. | Approved config v1.2 |
| `test_research_stage6.py::test_config_v1_1_only_adds_period_statements` | Reads the v1.1 file explicitly; previously it read `DEFAULT_CONFIG`, which is now v1.2 | v1.1 is still checked exactly as before |
| `test_research_stage6.py::test_research_ui_has_no_status_colours_or_forbidden_claims` | Scans all 23 platform files (previously 6) | More coverage, same assertions |
| `test_research_stage6.py::test_research_ui_reads_only_research_endpoints` | "Demo link once in the research view" became "no `/demo` or `/legacy` link anywhere in the platform except one labelled archive link on About, and no direct `fetch`" | Stronger, matching the archive requirement |
| `test_legacy_demo_labels.py` | Demo link `/legacy/demo`; `test_auth_lands_on_research…` replaced by `test_auth_returns_to_a_safe_in_app_page_and_sign_in_has_no_legacy_link` | Routes changed by approval; the new test asserts more |
| `test_research_ui_refinement.py` | Reads Model insights (where the methodology moved) instead of the removed files | Same statements asserted |
| `test_proxy_modes.py::test_operational_page_and_demo_page` | `/` returns 200 with the overview; `/legacy/dashboard` redirects to sign-in with `next`; `/demo`, `/research` and `/research/limitations` redirects asserted | The redirect assertions are kept, extended to the new routes |
| `tests/e2e/test_research_e2e.py` | Routes `/stations`; no legacy section; exact v1.2 disclaimer on the methodology card; sign-in test asserts no legacy link or old wording | Same scenarios and values (55.1%, 90.4%, 63.1%, reservoir, barrage, unknown, missing inputs, invalid ids) |

There are 33 new tests (see `test_report.md`). No assertion was loosened, and no test was deleted without a stronger replacement.

## 8. Correction of a Stage 7 documentation error (F-10)

`docs/research/change_log.md` (line 12) and `docs/research/integration_report.md` (line 21), both written in Stage 7, state that signed-out visitors at `/` went to `/research`. **That was wrong**: in Stage 7 they were redirected to `/sign-in`. These Stage 7 files are protected deliverables, so they are left unchanged and corrected here. Since Stage 8, `/` is the public overview.

## 9. Known limitations of this build

- **Hosted deployment not tested.** The Docker daemon is not available in the build environment, and no hosting account is linked. `vercel.json` is unchanged and remains unverified (gap-report F-12). See `deployment_and_setup.md`. **Deployment readiness is not claimed.**
- **Windows setup not executed.**
  - `start.bat` was rewritten with CRLF line endings and reviewed line by line against `start.sh`. It uses the same steps and commands.
  - It has not been run on Windows, because there is no Windows host.
  - `start.sh --prod` was run end to end from a clean copy on Linux: frozen-lockfile install, `init_db.py` (7 tables), production build, and pages and API served.
- **Accessibility was checked with axe-core only.** No manual screen-reader walkthrough was done.
- **Station map.** It has no basemap, deliberately (see the component note on official boundaries), and dense clusters overlap. The station list is the accessible and precise alternative.
- **Seasonal shares** for January–May and December rest on 17–44 events each; the page says so.
- **Held-out events:** the observed severe share (44.5%) is higher than the mean estimate (32.2%). This is shown and explained as a reason the estimate is experimental. It is a descriptive summary, not a new evaluation; the approved Stage 5R evaluation is quoted beside it.
- **Integration tests** must still be run in separate batches because of Better Auth's sign-up rate limit.
