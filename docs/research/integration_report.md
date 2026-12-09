# Stage 7 integration report (2026-11-28)

**Scope:** Integrate the approved Stage 6 historical research interface into the latest improved TerraSense project.

**Status:** Validation complete. Not committed or pushed, pending your review. Work is on the local branch `stage7-integration`.

TerraSense remains a historical flood research and decision-support prototype. It is not a live flood prediction or early-warning system.

## Target

The latest improved project is commit `aa899d7` ("Redesign"). It is identical to the last app package in this chat. The earlier phase0 and ui packages are its ancestors, and no later version was found. GitHub is not linked to this session, so a newer teammate version outside the chat cannot be ruled out (see `limitations.md` item 11).

---

## A. Integration summary

### What was integrated

| From Stage 6 | Into the integrated app |
|---|---|
| Research interface (station search, station page, event panel, provenance tags, unavailable-data states, mobile layout) | `/research`, the primary route after sign-in and for signed-out visitors |
| Research API (`/research/meta`, `/stations`, `/stations/{gauge}`, `/events/{id}`) and service (eligibility, historical rate, national average, exact grouped explanation, period statements) | `backend/research/`, mounted in `backend/main.py` |
| Frozen LR set C model, events, stations, manifest | `backend/research/data/` (hash-verified) |
| Classification v3.1 and v4 (approved 2026-11-28, with history), station metadata v2, category-11 assessment, configs v1 and v1.1, provenance scripts | `research/` |
| Legacy Phase 0 Demo relabelling and disclaimer; research-first navigation and auth redirects | 11 frontend files (three-way merge) |
| 31 research and legacy tests and 15 browser tests | `tests/` |
| 8 Stage 6 documents | `docs/research/stage6_original/`, plus integrated versions |

### What was already present (kept as is)

- Better Auth sign-up and sign-in, PostgreSQL, saved reports, acknowledgements.
- The `/api/py` proxy and its demo/live/offline modes.
- Backend-down handling.
- The Phase 0 synthetic model and endpoints.
- The rule engine, alerts and scenario simulator.
- The redesign UI, the dependency manifests, and the 112 existing tests.

### What required modification

1. **Two research test paths.** They pointed to `/home/claude/stage6/…` and now read in-repo `research/`. No assertions were changed.
2. **E2E screenshot directory.** Now configurable.
3. **`backend/main.py` FastAPI description.** It still said "early-warning". Reworded to "historical flood research and decision-support prototype (not an operational flood-warning system)".
4. **Project `README.md`.** Rewritten to put research first; the Phase 0 sections are kept and labelled legacy.
5. **New `research/scripts/data_integrity_check.py`.**

### What was retained from each version

- **Target:** everything not touched by Stage 6, plus `.env`, dependencies, the database, auth and the reports features.
- **Stage 6:** the research code, data, model, configs and rules unchanged; the frontend relabelling exactly as approved (the merged files are identical to Stage 6).

### Conflicts and stop conditions

None arose:
- 0 merge conflicts;
- no differing implementations of the same feature;
- no differing manifest;
- no provenance ambiguity;
- no methodology change.

---

## B. File change report

**Summary:** 13 files modified, 43 new. Full list in `change_log.md`.

**Excluded:** `.env` (secret, kept from the target), `tsconfig.tsbuildinfo` (build cache), and dependency and build folders.

**Protected and unchanged:**
- all other target files;
- 1,975 hashed files across:
  - the source datasets (member2, indofloods);
  - the Stage 2–6 outputs and ML audit;
  - the target project folder and the original repository;
  - the handovers;
  - the Stage 6 ZIP and its extracted copy;
  - the uploads.

The final check reported 0 changed, 0 missing and 0 added (`logs/protected_check_final.txt`).

---

## C. Data integrity report

| Item | SHA-256 | Status |
|---|---|---|
| Frozen model `lr_setC_frozen.joblib` | `89222322198152f635afb826cff8a7b7324f3e5702df9f933e2087aa088f94e2` | = manifest = Stage 5 `lr_setC_reconstructed.joblib` = Stage 6 |
| `events.csv` (4,548 rows) | `6f4b4e49a5548974c14409c986bc3f801d8488eceb1eb96790365326f8681042` | = manifest = Stage 6 |
| `stations.csv` (155 rows) | `3251c028f37f5de5369dc63a70d70172f1ae8cdf7a55669b69afa5c5228e14b8` | = manifest = Stage 6 |
| `manifest.json` (app data) | `0b3f3d40bf7c9421e6112919b4f28227cb04fcad8e14c482266e4b423d386c68` | = Stage 6 |
| Classification v4 | `4756589f9a2db04dd0fe45796f6649e4e638d75ed72a814e0a5546e64e760f7f` | `approved`, 2026-11-28, 2 history entries |
| Classification v3.1 | `e697a1d6efb3038c96395e99d567a77ecc1bd964bc1b9dc4ef6762b9e979ceb7` | retained |
| Station metadata v2 | `70ac4c14e542919e9ed2d1e537f09ebf869a8ae842eb62d0abc155e7551bc29d` | approved; 101 river, 12 reservoir, 1 barrage, 41 unknown |
| Presentation config v1.1 | `0aa4aa60b55f971845829f686c880474f2290e9c3762cf87d21ab61b1545bb1a` | app copy = `research/configs` = Stage 6 |

### Calculation equivalence

The integrated service and the Stage 6 source service were run side by side:
- national prior 0.336 (1,424 / 4,239);
- all 155 station rates, bases, types and eligible counts;
- all 4,548 event eligibilities, probabilities and reasons.

All values are identical, with 3,665 eligible events. No probability is returned for any non-river station.

### Frozen model and methodology

- The model was not retrained, retuned or recalibrated.
- The feature set (16), training period (before 2016) and evaluation results are unchanged.
- No station classifications or historical-rate calculations were changed.

**Protected data changes:** none.

---

## D. Test report

Details are in `test_report.md`.

| Suite | Result |
|---|---|
| Unit (`pytest tests/unit`) | **144 passed**, 0 failed |
| TypeScript (`tsc --noEmit`) | exit 0 |
| Production build (`next build`) | exit 0 |
| Browser e2e (`pytest tests/e2e`) | **15 passed** |
| Integration (auth, reports, proxy, acknowledgements; PostgreSQL) | **36 passed** (26 + 10, run separately because of the sign-up rate limit) |
| Backend down | **8 passed**; research page shows the error and no values |
| Data integrity | **verified** |
| Protected hashes | **1,975 unchanged** |

**Unresolved issues:** none blocking. Two cases are fixture-only, the integration tests are subject to a sign-up rate limit, and the branch is uncommitted pending your review.

## Next step (awaiting your approval)

Commit on `stage7-integration` with the standard attribution. The `main` branch will not be touched, and there will be no force-push and no history rewrite. Push or open a PR only after a repository is linked and you approve.
