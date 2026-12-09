# Implementation report (integrated application, Stage 7)

## Architecture

```
Browser
  ├─ /research  (primary)   app/research/page.tsx → components/research/research-view.tsx
  │     fetch /api/py/research/{meta|stations|stations/<gauge>|events/<gauge-n>}   (lib/research-api.ts — the only fetch)
  ├─ /demo      Legacy Phase 0 Demo        components/intelligence-dashboard.tsx + components/ts/* (labels: legacy-labels.ts)
  ├─ /          legacy dashboard (signed in; operational data not connected → 503 states)
  └─ /sign-in, /sign-up → after sign-in: /research
        │
Next.js API routes (unchanged): api/py/[...slug] (proxy to FastAPI), api/auth/[...all] (Better Auth),
                                api/reports, api/reports/[id], api/acknowledgements  ── PostgreSQL 16
        │
FastAPI backend/main.py
  ├─ include_router(research_router)  →  backend/research/api.py (GET only; 400/404 for bad ids)
  │        └─ backend/research/service.py  ResearchStore
  │              data/events.csv, data/stations.csv, data/manifest.json (hashed)
  │              research_presentation_v1.1.json (disclaimer, labels, rules, caveats, period statements)
  │              data/model/lr_setC_frozen.joblib (frozen; byte-identical to the Stage 5 reconstruction)
  └─ Legacy Phase 0 Demo endpoints (unchanged): /locations, /environmental, /risk, /history, /ml/metrics, /alerts, /rules
```

**Separation.** The research path never touches demo data or demo endpoints, and the demo never touches the research data. Tests check both directions at the API and page level.

**Server-side rules.** All eligibility decisions are made in `service.py`, so the frontend can only display what the backend returns. The rules are in `station_eligibility_rules.md`.

## How the integration was done

1. **Identified the target by comparison** (`integration_inventory.md`): `aa899d7`, identical to the last app package in the chat, with no later changes.
2. **Recorded a protected baseline** before any change: 1,975 files covering the datasets, Stage 2–6 outputs, the target application, the original repository, handovers, the Stage 6 ZIP and its extracted copy, and the uploads.
3. **Created an isolated clone** in `/home/claude/stage7-integration/app` on branch `stage7-integration`. The target's `.env` and `node_modules` were copied in only to run the app; `.env` remains git-ignored.
4. **Backend and data stage.** Reviewed the `backend/main.py` diff (router import and mount, +4 lines). Copied `backend/research/` and verified every file and hash against Stage 6 and the frozen model against Stage 5. Brought the versioned artifacts in-repo under `research/`. Fixed two test paths. Unit tests: 137 passed. The 2 that failed only needed the frontend, which wasn't in place yet.
5. **Frontend stage.** Applied the 11 frontend files with three-way merges (base `aa899d7`, target, Stage 6): 0 conflicts, merged results identical to Stage 6. The auth changes were reviewed: only the post-sign-in destinations changed. Added 4 new frontend files. TypeScript passed; unit tests 144 passed; production build succeeded.
6. **Live validation.** Browser, integration and backend-down suites against the integration workspace's own servers, plus the data integrity check comparing the integrated service with the Stage 6 source.
7. **Documentation**, in this folder, plus the README update.

## Reconciliation decisions

| File / area | Target | Stage 6 | Decision |
|---|---|---|---|
| 12 app files changed by Stage 6 | Unchanged since `aa899d7` | Research, legacy relabelling, navigation, sign-in | Take Stage 6 (three-way merge, no conflicts) |
| `backend/main.py` description | "Flood early-warning research prototype…" | Same, missed by Stage 6 | **Reworded** to "Historical flood research and decision-support prototype (not an operational flood-warning system)…" |
| `README.md` (project) | Phase 0 positioning ("flood early-warning … system") | — | **Updated:** research-first introduction, four kinds of value, research rows, routes, test commands. Phase 0 content kept, labelled as legacy. |
| `tsconfig.tsbuildinfo` | Git-ignored build cache | Differs | **Excluded** (build artefact) |
| `.env` | Present (secrets) | Not shipped | **Kept from the target**; never overwritten or committed |
| Dependency manifests | — | Identical | No change |
| Stage 6 tests' absolute paths | — | Pointed to `/home/claude/stage6/…` | Now read the in-repo `research/` copies; screenshots default to `/tmp` (overridable). Assertions unchanged. |
| Stage 6 docs | — | 8 documents | Originals kept in `stage6_original/`; integrated versions here |

## Unchanged by design

- The model, its features, coefficients and calibration.
- The eligibility rules and the historical-rate calculation.
- EM-Earth as the frozen input (IPED is regression research only).
- The rainfall caveat, and classification v4 with its approval history.
- Better Auth, the database schema, the API proxy, reports and acknowledgements.
