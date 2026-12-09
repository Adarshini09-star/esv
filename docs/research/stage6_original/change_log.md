# Change log: Stage 6

**No protected file was modified.** The original data, Stages 1–5R and the original application at `/home/claude/terrasense` were covered by the hash check: 1,966 files, 0 changed. All application work happened in the clone `stage6/app` (branch `stage6-research`, base `aa899d7`, uncommitted). Full diff of the modified existing files: `logs/app_changes.diff`.

## Existing application files modified (in the clone): 12, +92/−57 lines

| File | Round | Change |
|---|---|---|
| `backend/main.py` | 27 Nov | Mount the read-only research router (+4 lines) |
| `components/ts/shell.tsx` | 27 / 28 Nov | Research as the primary navigation item; legacy views under a "Legacy Phase 0 Demo" heading; "Legacy Demo" section for the demo link; mode-aware labels (`viewLabel`); brand subtitle; prominent legacy disclaimer banner |
| `components/ts/ui.tsx` | 28 Nov | Provenance badge "Demo value" → "Simulated demo value"; error-state demo link text |
| `components/ts/pages/overview.tsx` | 28 Nov | "Simulated Demo Alerts" tile and panel; "Simulated Scenario Views" panel and tabs; demo greeting |
| `components/ts/pages/forecasts.tsx` | 28 Nov | Page and tabs renamed "Simulated Scenario Views" |
| `components/ts/pages/alerts.tsx` | 28 Nov | Page renamed "Simulated Demo Alerts"; "Simulated" tag on each demo alert |
| `components/ts/pages/settings.tsx` | 28 Nov | Demo link wording |
| `app/sign-in/page.tsx` | 28 Nov | Subtitle; primary research button; demo link moved to a "Legacy Demo" box; signed-in → `/research` |
| `app/sign-up/page.tsx` | 28 Nov | Subtitle; signed-in → `/research` |
| `components/auth-form.tsx` | 28 Nov | After sign-in → `/research` |
| `app/page.tsx` | 28 Nov | Session-error page: research link first, legacy demo secondary |
| `app/layout.tsx` | 28 Nov | Title, description and keywords: research prototype, not a warning system |

## New application files (in the clone): 15

| File | Round | Purpose |
|---|---|---|
| `app/research/page.tsx` | 27 Nov | `/research` route |
| `components/research/research-view.tsx` | 27 / 28 Nov | Research interface. 28 Nov: period statement, always-visible notes, header demo link removed, "Legacy Demo" section, mobile list cap |
| `lib/research-api.ts` | 27 / 28 Nov | Typed research client (adds `model_period.sample` and `statement`) |
| `backend/research/__init__.py` | 27 Nov | Package marker |
| `backend/research/api.py` | 27 Nov | Research endpoints |
| `backend/research/service.py` | 27 / 28 Nov | Rules, rates, scoring, provenance. 28 Nov: `_period()` statements; config v1.1 |
| `backend/research/research_presentation_v1.1.json` | 28 Nov | Copy of `configs/research_presentation_v1.1.json`; replaced the v1 copy in the app |
| `backend/research/data/events.csv`, `stations.csv`, `manifest.json`, `model/lr_setC_frozen.joblib` | 27 Nov | Versioned data and frozen model (unchanged on 28 Nov) |
| `components/ts/legacy-labels.ts` | 28 Nov | All legacy-demo wording |
| `tests/unit/test_research_stage6.py` | 27 / 28 Nov | 27 tests (5 added on 28 Nov) |
| `tests/unit/test_legacy_demo_labels.py` | 28 Nov | 5 tests |
| `tests/e2e/test_research_e2e.py` | 27 / 28 Nov | 15 browser tests (legacy demo, period statements, no demo values, sign-in, mobile) |

## New Stage 6 files outside the app: 45

| Location | Files |
|---|---|
| Root documents (8) | `README.md`, `implementation_report.md`, `station_eligibility_rules.md`, `data_provenance.md`, `limitations.md`, `test_report.md`, `change_log.md`, `decisions_record.md` |
| `configs/` (2) | `research_presentation_v1.json` (27 Nov, unchanged), `research_presentation_v1.1.json` (28 Nov) |
| `data_versions/` (5) | `event_classification_v3.1.parquet`, `event_classification_v4.parquet`, `category11_assessment.csv`, `station_metadata_v2.csv`, `MANIFEST.json` (28 Nov: v4 approved, approval history, `created_on`) |
| `scripts/` (3) | `p1_record_decisions.py`, `build_research_data.py` (27 Nov: training-period and dataset-period labels corrected), `protected_hashes.py` |
| `screenshots/` (16) | Regenerated 28 Nov from the final build |
| `logs/` (11) | Baseline, build, server, test results, diff, final hash check |

**Totals:** 60 new files; 12 existing application files modified in the clone; 0 in the original application.
