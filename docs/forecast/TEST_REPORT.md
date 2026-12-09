# Test report: Phase 2 (1 December 2026)

**Environment:** a Linux copy of the project, identical to your folder before the change (hashes checked). It ran a Next.js production build, FastAPI, PostgreSQL 16, Chrome via Playwright with axe-core, and the fake Open-Meteo server for weather tests.

## Before and after

| Suite | Before (baseline) | After |
| --- | --- | --- |
| Unit (`tests/unit`) | 228 passed, 1 skipped | **304 passed, 1 skipped** (76 new) |
| Browser (`tests/e2e`) | 50 passed | **59 passed** (9 new, plus `/forecast` in the WCAG checks) |
| `tests/verify_system.py` | passed | passed |
| Integration: proxy modes + research reports security | 25 passed | 25 passed |
| Integration: reports security | 18 passed | 18 passed |
| Integration: acknowledgements | 10 passed | 10 passed |
| Integration: backend down (FastAPI stopped) | 8 passed | 8 passed; `/api/py/forecast/meta` also returns 503 cleanly |
| TypeScript, production build | pass | pass |
| Stage 6 data integrity | verified | verified |
| Protected artifacts (V2, Stage 8, synthetic model) | — | hashes identical before and after |

The skipped test is the V2 exact-matrix check, which needs the Member 2 handover path.

## Coverage of the Phase 2 requirements

| Requirement | Tests |
| --- | --- |
| Feature timestamp boundaries | `test_issue_time_is_0830_ist`; `test_issue_day_and_later_rainfall_never_used`; `test_inputs_carry_provenance_and_never_reach_past_the_issue_time`; `test_inputs_table_labels_every_value_and_uses_d_minus_1` (browser) |
| Rainfall accumulation | `test_accumulations_are_sums_of_the_previous_days_only`; `test_reproduces_the_iped_event_extractor` (real IPED rows) |
| Missing rainfall | `test_missing_day_makes_windows_missing_and_is_counted`, `test_no_coverage_means_all_missing`, `test_first_days_of_the_record_count_earlier_days_as_missing` |
| Missing river levels | `test_level_features_missing_stays_missing`; empty level contract in `test_assembled_rows_carry_provenance_and_empty_level_contract`; level baselines unavailable; observations endpoint |
| No future-data leakage | Rainfall after D-2 is never used (since 3 December 2026; D-1 before); level readings after t are never used; split windows never reach another block; preprocessing statistics are training-only; the climatology baseline ignores validation-year readings |
| Gauge and event grouping | Episodes keep a flood in one block; holdouts move whole groups and are deterministic; sub-basin proxy |
| Duplicate gauges | `test_562_and_636_are_one_station_everywhere` |
| Datum-suspect records | `test_datum_suspect_gauges_and_events_match_the_audit` (11 and 170); marked on the page (browser) |
| Regulated stations | `test_regulated_stations_are_flagged_for_separate_reporting` |
| CWC contract | Templates are headers only; the schema file matches the code; a test fixture is refused by default; publication with hashes; a fixture is never served; tampering is detected; 10 contract violations; missing files and metadata |
| API validation | 6 request errors (404 and 422 codes) and 5 schema rejections, including `horizon_h = 12`, `mode = current`, an extra `probability` field, an unknown kind, and forecast rainfall |
| API 503 when models are unavailable | Both tasks × both horizons return 503 with `prediction: null` and no number anywhere |
| Synthetic legacy model never presented as real | 10 tests in `test_legacy_quarantine.py`, plus the legacy demo in the browser |
| V2 file hash and outputs unchanged | Hash, event 739-75 = 1.8264 m, 60 saved predictions reproduced, no import of the new pipeline; the full V2 suite (37) still passes |
| Weather and research routes still working | Route checks; the weather unit (32) and browser (9) suites; research and platform browser suites |

## Not tested

| Item | Why |
| --- | --- |
| Windows | Not run here. Run `pip install -r requirements.txt` (pyarrow is new), then `start.bat` |
| A real CWC delivery | None exists; the validator's pass path is tested only with a labelled test fixture |
| Model training | None exists, and it was not attempted, as instructed |
