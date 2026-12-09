# Change log (Stage 7 integration, 2026-11-28)

The integration lives on branch `stage7-integration`, created from `aa899d7`. It is uncommitted, pending review.

**Totals:** 13 files modified (+132 / −70 lines in tracked files) and 43 new files.

## Modified (13)

| File | Change | Method |
|---|---|---|
| `app/layout.tsx` | Title and description: historical research prototype | Three-way merge from Stage 6 (0 conflicts) |
| `app/page.tsx` | Signed-out visitors go to `/research` | Three-way merge from Stage 6 |
| `app/sign-in/page.tsx`, `app/sign-up/page.tsx` | Research wording; after sign-in, go to `/research` | Three-way merge from Stage 6 (redirect targets reviewed) |
| `components/auth-form.tsx` | Post-auth destination `/research` | Three-way merge from Stage 6 |
| `components/ts/shell.tsx` | Research (primary) navigation section; Legacy Phase 0 Demo branding and disclaimer | Three-way merge from Stage 6 |
| `components/ts/ui.tsx` | "Simulated demo value" labels | Three-way merge from Stage 6 |
| `components/ts/pages/{overview,alerts,forecasts,settings}.tsx` | Legacy relabelling ("Simulated Demo Alerts", "Simulated Scenario Views") | Three-way merge from Stage 6 |
| `backend/main.py` | Research router mounted (from Stage 6); API description reworded (Stage 7) | Merge plus one Stage 7 edit |
| `README.md` | Research-first introduction, four kinds of value, research setup and tests, legacy-demo limits | Stage 7 edit |

## New (43)

- **Research UI:**
  - `app/research/page.tsx`
  - `components/research/research-view.tsx`
  - `lib/research-api.ts`
  - `components/ts/legacy-labels.ts`
- **Research backend:** `backend/research/` (`__init__.py`, `api.py`, `service.py`, `research_presentation_v1.1.json`, `data/events.csv`, `data/stations.csv`, `data/manifest.json`, `data/model/lr_setC_frozen.joblib`). All files are byte-identical to Stage 6.
- **Versioned artifacts:**
  - `research/data_versions/` (classification v3.1 and v4, category-11 assessment, station metadata v2, MANIFEST.json)
  - `research/configs/` (v1 and v1.1)
  - `research/scripts/` (`p1_record_decisions.py`, `build_research_data.py`, and the new `data_integrity_check.py`)
- **Tests:**
  - `tests/unit/test_research_stage6.py` (data paths repointed to in-repo `research/`)
  - `tests/unit/test_legacy_demo_labels.py`
  - `tests/e2e/test_research_e2e.py` (screenshot directory now configurable)
- **Docs:**
  - `docs/research/` (`README`, `integration_report`, `integration_inventory`, `implementation_report`, `decisions_record`, `station_eligibility_rules`, `data_provenance`, `limitations`, `test_report`, `change_log`)
  - `docs/research/stage6_original/` (8 verbatim Stage 6 documents)

## Unchanged (protected)

The following are unchanged:
- every other file of `aa899d7`, including:
  - `package.json`, `pnpm-lock.yaml`, `requirements.txt`;
  - the database schema and migrations;
  - Better Auth configuration;
  - API routes (`api/py`, `api/auth`, `api/reports`, `api/acknowledgements`);
  - the Phase 0 synthetic model and its endpoints;
  - all 112 pre-existing tests;
- `.env`.

The data sources, Stage 1–6 outputs, the target project folder and the Stage 6 package are also unchanged, as verified by hash (1,975 files).

## Excluded

| Item | Reason |
|---|---|
| `tsconfig.tsbuildinfo` | Git-ignored build cache |
| `.env` (any version) | Secret; the target's file kept, never committed |
| Stage 6 `node_modules`, `.next`, `__pycache__` | Build and dependency artefacts |
| Stage 6 absolute paths in tests | Replaced with in-repo paths |
