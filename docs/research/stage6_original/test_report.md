# Test report (final, 2026-11-28)

**Environment:** Python 3.13, scikit-learn 1.5.2, FastAPI, Next.js 16.3.3 (production build), PostgreSQL 16, headless Chrome via Playwright.

**How the suites ran.** All suites ran against the Stage 6 clone after the final build. The browser and integration suites used the **running** application: browser → Next.js → proxy → FastAPI → data and model.

## Summary

| Suite | Result | Log |
|---|---|---|
| Unit, existing Phase 0 (112, incl. 26 frontend static-claim tests) | 112 passed | `logs/unit_result.txt` |
| Unit, research interface (27, incl. strict JSON over every station and event) | 27 passed | same |
| Unit, legacy demo relabelling (5) | 5 passed | same |
| **Unit total** | **144 passed, 0 failed** | |
| Browser end-to-end: research and legacy demo (15) | **15 passed, 0 failed** | `logs/e2e_result.txt` |
| Integration, existing: reports security and proxy modes (26), acknowledgements (10) | **36 passed, 0 failed** | `logs/integration_result.txt` |
| Integration, existing, backend stopped (8), plus a browser check of the research page | **8 passed, 0 failed**; the research page shows an error and no values | `logs/backend_down_result.txt` |
| **Total** | **203 passed, 0 failed** | |
| Protected-file hash check | **1,966 checked: 0 changed, 0 missing, 0 added** | `logs/protected_check_final.txt` |

The production build and TypeScript check pass (`logs/next_build.log`).

## Final-review checks (Decision 5)

| Requirement | Test(s) | Result |
|---|---|---|
| v4 approved, files unchanged | manifest updated; v4 sha256 asserted equal before writing | ✓ |
| Model, rules, rate, rainfall source and caveat unchanged | `test_config_v1_1_only_adds_period_statements`; `test_probability_values_unchanged_by_final_review`; cases 1–10 unchanged | ✓ |
| Legacy disclaimer appears on the demo | e2e `test_legacy_demo_relabelled_with_disclaimer` (title, "fictional or simulated", "not connected to the historical research data", "not a flood-warning system") | ✓ |
| Branding, Simulated Demo Alerts, Simulated Scenario Views, simulated labels | e2e above (brand, nav, overview tile, scenario panel and "24 h view" tabs, scenario page title, alerts page title, every alert card tagged "Simulated"); unit `test_legacy_demo_labels.py` (old wording absent from every source file) | ✓ |
| Primary navigation distinguishes research from the legacy demo | e2e: "Research (primary)" item first, legacy views under "Legacy Phase 0 Demo", demo link under "Legacy Demo"; research page header has no demo link; sign-in prefers research | ✓ |
| No legacy demo values in the research interface or API | unit `test_no_legacy_demo_values_in_research_api`, `test_research_ui_reads_only_research_endpoints`; e2e `test_research_page_shows_no_legacy_demo_values` | ✓ |
| Period statement prominent and correct | unit `test_period_statements` (300 sampled events, by year); e2e 739-75 in-sample, 739-78 held-out | ✓ |
| Conditional and association notes visible | e2e (eligible and held-out events) | ✓ |
| Strict JSON | `test_every_response_is_strict_json` (all 155 stations, all 4,548 events), `test_every_station_and_event_served_over_http` | ✓ |
| Existing functions (auth, reports, acknowledgements, demo, backend-down) | 44 existing integration tests; existing unit tests | ✓ |

## Required cases from the Stage 6 brief (re-run)

| # | Case | Example | Result |
|---|---|---|---|
| 1 | River station with sufficient history | Anandapur 739 / 739-75 | 55.1% = 43 of 78; probability 90.4% beside the history rate; in-sample statement |
| 2 | River, fewer than 3 events | Kokangaon 345 | National average 33.6%, labelled; no probability |
| 3 | New river station | Fixture 99999 | National average ("no recorded events"); no probability |
| 4 | Reservoir (all 12) | Kadana 243, Singur 916 | "Not applicable"; never a probability |
| 5 | Barrage | Akhuapada 694 | Historical only; no probability |
| 6 | Unknown type | Tufanganj 1050 | "Unconfirmed type"; station rate; no probability |
| 7 | Missing rainfall | Fixture (T3d blank) | `null`, not zero; probability withheld |
| 8 | Missing station history | Gopalkheda 562/636 | "Not available"; no substitute |
| 9 | Model input unavailable | 472-15; fixture with no model file | Reasons listed; rainfall shown as missing |
| 10 | Invalid identifier | `abc`, `99998`, `739-9999` | 400 / 404; message and no values |

## Defects found and fixed in this round

1. **Mobile station list.** The 155-station list expanded fully on phones (page 20,656 px tall). It is now capped and scrolls inside itself (8,607 px); a browser test asserts this.
2. **Operational-sounding greeting.** The legacy demo greeting ("assess emerging flood risks…") was relabelled for demo mode.
3. **Ambiguous manifest field.** The v4 field `date` was renamed `created_on`, alongside `approved_on`.

## Screenshots (`screenshots/`)

| File | Shows |
|---|---|
| **01_home.png** | **Research home**: disclaimer, intro, limitations, sources and the secondary "Legacy Demo" section |
| **02_river_station_739.png**, **03_river_event_739-75_probability.png** | **Eligible river station and event probability**, with the in-sample statement and notes |
| 03b_held_out_event_739-78_panel.png | Held-out statement on the probability panel |
| **05_reservoir_243.png** | **Reservoir station** |
| **12_legacy_phase0_demo_with_disclaimer.png** | **Legacy Phase 0 Demo with its new disclaimer**, relabelled navigation and tiles |
| 12b_legacy_demo_simulated_alerts.png | Simulated Demo Alerts page |
| **13_mobile_739-75.png** | **Mobile research interface** |
| 04, 06–11, 14 | Other cases (insufficient history, reclassified reservoir, barrage, unknown, missing history, inputs unavailable, invalid id, backend unavailable) |
