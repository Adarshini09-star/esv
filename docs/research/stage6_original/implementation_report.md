# Implementation report (final)

## Existing architecture (inspected before any change)

| Layer | What exists | Reused? |
|---|---|---|
| Next.js 16 (`app/`, `components/`, `lib/`) | `/` (sign-in; Phase 0 dashboard, 503 until real data), `/demo` (fictional sites), sign-in/up, saved reports, acknowledgements; design tokens; UI kit | Yes |
| Proxy `app/api/py/[...slug]` | Forwards to FastAPI; holds no data | Yes, unchanged |
| FastAPI `backend/main.py` | Phase 0 demo endpoints (locations, risk, history, alerts, rules, what-if) | Unchanged except for mounting one router |
| PostgreSQL + Better Auth | Accounts, reports, acknowledgements | Unchanged |

**Isolation.** The application was cloned into `stage6/app` (branch `stage6-research`), and all work happened there. The original `/home/claude/terrasense` was never written to; the hash check confirms it.

## Research interface (primary experience)

```
Browser ── /research ─ components/research/research-view.tsx
   │  fetch /api/py/research/{meta|stations|stations/<gauge>|events/<gauge-n>}  (lib/research-api.ts — the only fetch)
   ▼
Next.js proxy (unchanged) ──► backend/research/api.py  (GET only; 400/404 for bad ids)
                                   ▼
                        backend/research/service.py (ResearchStore)
                          • data/events.csv, data/stations.csv, data/manifest.json (versioned, hashed)
                          • research_presentation_v1.1.json (disclaimer, labels, rules, caveats, period statements)
                          • data/model/lr_setC_frozen.joblib (byte-identical frozen model)
                          • rate / national average at request time; eligibility server-side; exact grouped explanation
                          • every value carries kind + source; missing → null + reason
```

The research code never reads demo data: it has no `useData`, no demo endpoints and no demo files. A unit test (`no_legacy_demo_values_in_research_api`) and a browser test (`research_page_shows_no_legacy_demo_values`) confirm that no demo site name, id or region appears in the research API or page.

## Final review changes (2026-11-28)

### Decision 1: v4 approved

Only the manifest changed: status `approved`, `approved_on 2026-11-28`, `approved_by`, `approval_history` (the 27 Nov conditional application, then the 28 Nov approval), and `created_on` (renamed from the ambiguous `date`). The v4 file is unchanged (same sha256), as are v1, v2, the original v3 and v3.1.

### Decision 3: legacy Phase 0 demo relabelled

The code and features are kept. Only wording, the disclaimer and navigation placement changed. All new wording lives in `components/ts/legacy-labels.ts`.

| Item | Before | After |
|---|---|---|
| Brand subtitle | "Flood early warning" | "Legacy Phase 0 Demo" (demo) / "Legacy Phase 0 dashboard" (signed-in view) |
| Demo banner | One-line "Demo mode: not real data" | Prominent disclaimer: the sites, readings, thresholds, alerts and scenario views are fictional or simulated; not connected to the historical research data; not a flood-warning system. Plus a button to the research interface. |
| Alerts | "Active flood warnings", "Alerts and recommendations" | "Simulated Demo Alerts" (overview tile, overview panel, navigation, page title); each alert card tagged "Simulated" |
| 24/48/72 h tabs | "Flood forecast", "Forecast horizon", "24 h / Next 24 h" | "Simulated Scenario Views", tabs "24 h view / 48 h view / 72 h view", "No forecast model for the 24 h view" |
| Fictional readings | Badge "Demo value" | Badge "Simulated demo value", applied to every demo reading |
| Overview greeting | "Monitor river conditions, assess emerging flood risks…" | Demo: "Legacy Phase 0 Demo: explore simulated monitoring of fictional sites. Nothing here is a real observation, alert or forecast." |
| Sidebar navigation | Legacy views only; research link at the bottom | **"Research (primary)" → Historical flood research** first; legacy views under a "Legacy Phase 0 Demo" heading; demo link in a **"Legacy Demo"** section |
| Research page header | Had a "Phase 0 demo dashboard" link | Removed. A secondary **"Legacy Demo"** section at the bottom links to `/demo` and the legacy dashboard (saved reports). |
| Sign-in page | Prominent "Open demo mode" button | Primary button to the research interface (no sign-in needed); demo link in a dashed "Legacy Demo" box |
| After sign-in | Landed on `/` (legacy dashboard) | Lands on `/research`; saved reports remain under the legacy dashboard |
| Site metadata | "flood early-warning … system" | "Historical flood research and decision-support prototype … Not an operational flood-warning system." |

Signed-out `/` still redirects to sign-in, as an existing integration test requires. Authentication, reports, acknowledgements and all demo features work unchanged; all 36 existing integration tests pass.

### Decision 4: probability panel

- Config **v1.1** adds only `period_statements`; v1.0 is kept. A test proves the rules, labels, disclaimer and rainfall caveat are identical.
- The backend returns `model_period.sample` and `model_period.statement` for each event.
- The panel opens with the statement in a bordered box: **"In-sample: this event was used during model fitting."** before 2016, or **"Held-out test period: these years were already used once for evaluation."** for 2016–2020.
- The conditional and association notes are now always visible as labelled rows, whether or not a probability is shown.
- Probability values are unchanged; tests compare 739-75 = 0.904043 and 739-78 = 0.630788.

### Usability fix found during final verification

On phones the 155-station list expanded fully, which pushed the results about 20,000 px down. The list is now capped at 40% of the viewport and scrolls inside itself (desktop unchanged). The page height for 739-75 on mobile fell from 20,656 px to 8,607 px; a browser test asserts both limits.

## What remains unchanged by design

- The model, its features, coefficients and calibration.
- The eligibility rules and the historical-rate calculation.
- EM-Earth as the frozen input (IPED is research-only).
- The rainfall timing caveat.

No live feeds, alerts, notifications or forecasting were added.
