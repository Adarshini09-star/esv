# TerraSense dashboard redesign: report

Scope: the nature-inspired flood early-warning dashboard brief. Builds on Phase 0 (`961cf78`, tag `phase0-complete`).
Phase 1 (Karnataka basin and CWC verification) has **not** been started.

## Architecture

```
Browser ── /demo?view=…  (components/intelligence-dashboard.tsx)
  └─ DataProvider (components/ts/data.tsx)   ← only place API data is fetched and held
       ├─ Shell: sidebar (9 views), connectivity, demo banner, header
       └─ pages/*: read from useData(); none fetch on their own except the scenario simulator's what-if call
            │
            ├─ /api/py/[...slug]  → FastAPI (backend/main.py)      returns 503 backend_unavailable when FastAPI is down
            │     /health /locations /risk /history /alerts /alerts/{id} /rules /ml/metrics /what-if
            │     mode=demo serves labelled demo data; operational mode gives 503 operational_data_unavailable
            ├─ /api/reports*        (Better Auth session, scoped to the user)
            └─ /api/acknowledgements (Better Auth session; checks the alert exists in FastAPI before inserting)
```

* Alerts and station status come from documented rules in `backend/services/alert_rules.py`. Each rule names its threshold source (IMD rainfall categories, NWS heat index, US EPA AQI, the station's warning and danger levels).
* Demo warning and danger levels are labelled "Demo threshold for a fictional site (not an official level)".
* Forecast horizons of 24, 48 and 72 h are returned by the API as `available: false` with a reason. No horizon probability is shown anywhere.
* Feature influence uses the Random Forest's global importances and is labelled "not SHAP".

## Fully functional, tested in the browser

| View | What works |
|---|---|
| Overview | Greeting, situation cards (computed by the API, checked against it), river gauge staff and stage chart with threshold lines, horizon selector, rainfall and soil conditions, alert preview |
| Situation monitoring | Stage, rainfall and soil charts; readings table |
| Forecasts | Horizon selector, current-conditions model output, inputs, global importances |
| Monitoring stations | Search, region and status filters, details panel |
| Scenario simulator | Sliders plus numeric inputs, backend recalculation, baseline comparison, what-changed list, scenario alerts, reset. Results are labelled SIMULATED and never saved. |
| Alerts | Grouped by severity; station, severity and acknowledged filters; acknowledgement with a note (signed in); acknowledgement log with a date filter |
| Reports | Save, open, search, site and date filters, JSON export, delete (own reports only) |
| Methodology | Data in use, planned sources, data-type legend, status and alert rules (from `/rules`), model card |
| Settings | Theme, default station, data mode, account |
| Shell | Collapsible sidebar (persists), mobile and tablet drawer, `?view=` URLs with back-button support, connectivity panel |

## Features that depend on endpoints or data that do not exist

* Observed (operational) river levels, rainfall and soil moisture: no source is connected, so operational mode shows "No operational data source connected".
* 24/48/72 h warning and danger probabilities: no horizon model exists.
* SHAP explanations: not computed.
* Station map: no real coordinates.
* River discharge: needs a rating curve or a discharge source.
* Forecast rainfall in the simulator: no QPF source.
* Team-wide acknowledgement: acknowledgements are per user, and nobody is notified.
* Alert date filtering: demo alerts have no observation time, so the date filter applies to the acknowledgement log and to reports only.

## Dependencies

None added in this redesign. The Archivo and Atkinson Hyperlegible fontsource packages came from the earlier UI commit `eb106d5`, whose palette this redesign replaces.

## Tests

See `test-results.txt`, recorded from an actual run on the final build. Summary:

* Production build: pass.
* Unit tests: 112 passed.
* Integration tests: proxy modes 8, acknowledgements 10, report security 18, backend down 8. All passed.
* Browser check with FastAPI stopped: every view shows an unavailable state and no measurements.
* Playwright interaction suite: 31/31 passed.

The scripts are `ui_interactions.py` and `backend_down_ui.py` in this folder.

Integration tests that sign users up can hit Better Auth's sign-up rate limit (429) if run back to back. Run them one file at a time, about a minute apart.
