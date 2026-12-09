# TerraSense Stage 6: historical research interface (final)

A **historical research and decision-support prototype**, not an operational flood-warning system. `/research` is the primary application experience, built on the published INDOFLOODS records and the frozen Stage 3 logistic-regression model. The old Phase 0 dashboard remains, relabelled as a **Legacy Phase 0 Demo**.

| | What it shows |
|---|---|
| **Primary output** | **Historical Severe-Flood Rate** per station, with numerator, denominator and period, or a clearly labelled national average |
| **Secondary output** | **Experimental Model Probability** for an individual past event. Shown beside the historical rate, with a prominent in-sample or held-out statement, only when every eligibility rule holds. Never for reservoir, barrage, unknown-type or new stations. |
| **Legacy Phase 0 Demo** (`/demo`) | Fictional sites with simulated readings, alerts and scenario views, under a prominent disclaimer. Reached only from secondary "Legacy Demo" sections. |

There are no live data, automated alerts, thresholds or forecasts. The model, its features, the eligibility rules, the rate calculation, the EM-Earth input and the rainfall caveat are unchanged.

## Final review decisions applied (2026-11-28)

| Decision | Result |
|---|---|
| 1. Classification v4 approved | Manifest: `status: approved`, `approved_on: 2026-11-28`, with approval history. The v4 file and all earlier versions are unchanged. |
| 2. Research interface preserved | No change to the model, features, rules, rate, rainfall source or caveat (tested) |
| 3. Legacy demo corrected | Branding "Legacy Phase 0 Demo"; prominent disclaimer; "Simulated Demo Alerts"; "Simulated Scenario Views"; every fictional value tagged "Simulated demo value"; Research is the primary navigation item, with the demo in a "Legacy Demo" section; sign-in lands on `/research`; no demo value in the research interface or API (tested) |
| 4. Probability presentation | Prominent period statement on the panel; conditional and association notes always visible; probability values unchanged (tested) |
| 5. Final verification | **203 passed, 0 failed**; protected files unchanged (see below) |

## Contents

| File | What it holds |
|---|---|
| `decisions_record.md` | v3.1, v4 (approved 28 Nov), station metadata v2, rainfall and model documentation |
| `implementation_report.md` | Architecture, data flow, every change including the legacy relabelling |
| `station_eligibility_rules.md` | Exact display rules |
| `data_provenance.md` | Source and meaning of every displayed metric |
| `limitations.md` | Scientific and operational limits; open items |
| `test_report.md` | All suites, cases and results |
| `change_log.md` | Every file created or modified |
| `screenshots/` | 16 screenshots, including the five requested |
| `configs/` | `research_presentation_v1.1.json` (in use); `v1.json` (earlier, unchanged) |
| `data_versions/` | Classification v3.1 and v4, station metadata v2, `MANIFEST.json` |
| `app/` | The application clone (branch `stage6-research`) |

## Run it

```bash
cd /home/claude/stage6/app
su postgres -c "/usr/lib/postgresql/16/bin/pg_ctl -D /home/claude/pgdata -l /tmp/pg.log start"   # accounts/reports
python3 -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 &
./node_modules/.bin/next build && ./node_modules/.bin/next start -p 3000 &
# http://localhost:3000/research      (e.g. /research?station=739&event=739-75)
# http://localhost:3000/demo          legacy Phase 0 demo (simulated)
```

## Test it

```bash
python3 -m pytest tests/unit -v                                              # 144
TERRASENSE_BASE_URL=http://localhost:3000 python3 -m pytest tests/e2e -v      # 15 (servers running)
TERRASENSE_BASE_URL=http://localhost:3000 python3 -m pytest tests/integration/test_reports_security.py tests/integration/test_proxy_modes.py -v
TERRASENSE_BASE_URL=http://localhost:3000 python3 -m pytest tests/integration/test_acknowledgements.py -v   # run separately (sign-up rate limit)
# stop the backend, then: python3 -m pytest tests/integration/test_backend_down.py -v
python3 ../scripts/protected_hashes.py
```

## Verification summary

- **Tests:** 203 passed, 0 failed (144 unit, 15 browser, 36 integration, 8 backend-down). Details in `test_report.md`.
- **Protected files:** 1,966 checked (original data, Stages 1–5R and the original application); 0 changed, 0 missing, 0 added (`logs/protected_check_final.txt`).
- **New files:** 60 (45 Stage 6 files outside the app + 15 new application files).
- **Existing application files modified:** 12 in the Stage 6 clone (+92/−57 lines); 0 in the original application.
