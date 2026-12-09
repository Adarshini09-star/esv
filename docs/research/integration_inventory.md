# Stage 7 integration inventory (written before any change)

**Date:** 2026-11-28. **Workspace:** `/home/claude/stage7-integration` (clone in `app/`, branch `stage7-integration`).

## 1. Which version is the target

| Candidate | Location | Finding |
|---|---|---|
| **Target application** | `/home/claude/terrasense` (branch `master`) | HEAD `aa899d7` "Redesign: flood early-warning dashboard" (2026-11-08). Working tree clean, no stashes, no other branches, no remote. |
| Latest app package delivered in this chat | `out/terrasense-redesign.zip` | **Identical** to the target, file for file (only `.env` and a git-ignored build cache differ) |
| Older app packages in this chat | `out/TERRASENSE-phase0.zip`, `out/TERRASENSE-ui.zip` | Ancestors of the target: older layout, `components/dashboard/*`; they lack later files such as `components/ts/*` and the acknowledgements route |
| Original upload | `uploads/*TERRASENSE-main_1.zip` (two identical copies, sha256 `0efcc366…`), `/home/claude/repo` | Pre-Phase 0 baseline |
| Stage 1–5R work | `/home/claude/stage2` … `/home/claude/stage5r` (+ `member2`, `indofloods`, `mlaudit`) | ML pipeline outputs and audit records in separate folders. They were never committed to the application repository. |
| GitHub | — | No account linked to this session; no remote configured |

**Conclusion.** The latest improved project is the application at `aa899d7` together with the Stage 1–5R output folders. **No change exists after Stage 6's recorded base commit `aa899d7`.** The user confirmed the improved version is the one in this chat.

## 2. Stage 6 source package

`out/terrasense-stage6-final.zip` (sha256 recorded in the baseline), extracted to `source_stage6/` and left unchanged.

| Comparison: Stage 6 app vs target | Count | Files |
|---|---|---|
| Identical in both | 115 | — |
| Modified in Stage 6 only (the target is unmodified since `aa899d7`, so no two-sided conflicts) | 12 + 1 | `app/layout.tsx`, `app/page.tsx`, `app/sign-in/page.tsx`, `app/sign-up/page.tsx`, `backend/main.py`, `components/auth-form.tsx`, `components/ts/pages/{alerts,forecasts,overview,settings}.tsx`, `components/ts/shell.tsx`, `components/ts/ui.tsx`; plus `tsconfig.tsbuildinfo`, a git-ignored build cache that is **excluded** |
| Only in Stage 6 | 15 | `app/research/page.tsx`, `backend/research/{__init__,api,service}.py`, `backend/research/research_presentation_v1.1.json`, `backend/research/data/{events.csv,stations.csv,manifest.json,model/lr_setC_frozen.joblib}`, `components/research/research-view.tsx`, `components/ts/legacy-labels.ts`, `lib/research-api.ts`, `tests/unit/test_research_stage6.py`, `tests/unit/test_legacy_demo_labels.py`, `tests/e2e/test_research_e2e.py` |
| Only in the target | `.env` (secret, deliberately not in the ZIP), `.pytest_cache/` | Retained; `.env` is never overwritten or committed |
| Stage 6 files outside the app | 45 | Docs (8), configs (2), data_versions (5), scripts (3), screenshots (16), logs (11) |

## 3. Dependencies, environment, database, routes, data paths

| Item | Target | Stage 6 | Action |
|---|---|---|---|
| `package.json`, `pnpm-lock.yaml`, `requirements.txt` | sha256 `bc78b8cd…`, `9462ffac…`, `532cfd89…` | identical | No dependency change |
| Environment variables | `DATABASE_URL`, `BETTER_AUTH_SECRET`, `BETTER_AUTH_URL`, `FASTAPI_URL` | none added | Copy the target's `.env` into the workspace only |
| Database / auth | PostgreSQL 16 (`/home/claude/pgdata`), Better Auth (`lib/auth.ts`, `lib/db/schema.ts`) | unchanged | Untouched |
| Next.js API routes | `api/acknowledgements`, `api/auth/[...all]`, `api/py/[...slug]` (proxy), `api/reports`, `api/reports/[id]` | unchanged | Research uses the existing proxy: `/api/py/research/*` |
| FastAPI endpoints | `/health`, `/locations`, `/environmental/{id}`, `/risk/{id}`, `/risk/{id}/what-if`, `/history/{id}`, `/ml/metrics`, `/alerts`, `/alerts/{id}`, `/rules` | adds the router `/research/{meta, stations, stations/{gauge}, events/{event}}` | No route collision; no duplicate logic exists in the target |
| Research data path | — | `backend/research/data/` (relative to the service; overridable by `TERRASENSE_RESEARCH_DATA`) | Copied with hashes verified |
| Frozen model | `stage5/outputs/lr_setC_reconstructed.joblib` | byte copy `backend/research/data/model/lr_setC_frozen.joblib` | Hash-verified |

## 4. Gaps noticed for reconciliation

- `backend/main.py` FastAPI `description` still reads "Flood early-warning research prototype…", in both versions. It will be reworded so the API metadata matches the approved positioning; this is documented.
- Stage 6 tests read two files by absolute path in `/home/claude/stage6/` (station metadata v2, config v1.0). The integrated project will carry those artifacts in-repo and the tests will read them from there. The assertions are unchanged.
- The Stage 6 browser tests write screenshots to `/home/claude/stage6/screenshots` by default. They will be redirected to the integration workspace through the existing `TERRASENSE_SCREENSHOTS` variable.
