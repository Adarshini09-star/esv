# Test report: V2 integration (30 November 2026)

**Environment.** Tests ran on a Linux copy of the project:
- Python 3 with xgboost 3.4.1;
- Node 20 and Next.js production build (`next build && next start`);
- PostgreSQL;
- Chrome via Playwright, with axe-core for accessibility.

## Results

| Suite | Command | Result |
| --- | --- | --- |
| TypeScript | `./node_modules/.bin/tsc --noEmit` | exit 0 |
| Production build | `next build` | exit 0; `/predict` built |
| Unit (all) | `python -m pytest tests/unit` | **196 passed, 1 skipped**. The skipped test is the matrix comparison, which needs the handover folder |
| V2 unit, with the handover | `TERRASENSE_V2_HANDOVER=<handover> python -m pytest tests/unit/test_v2_model.py` | **37 passed**, including the exact 4,538-row matrix comparison |
| Integration: proxy modes | `tests/integration/test_proxy_modes.py` | 8 passed |
| Integration: research reports security | `tests/integration/test_research_reports_security.py` | 17 passed |
| Integration: reports security | `tests/integration/test_reports_security.py` | 18 passed. Run on its own; a first attempt hit the sign-up rate limit (429), which is expected when suites run back to back |
| Integration: acknowledgements | `tests/integration/test_acknowledgements.py` | 10 passed |
| Integration: backend down (FastAPI stopped) | `tests/integration/test_backend_down.py` | 8 passed |
| E2E: all (research, platform, V2 estimator) | `python -m pytest tests/e2e` | **41 passed**, including WCAG 2.1 AA (axe) in light and dark at 1440 and 390 px on every primary page, `/predict` included |
| Data integrity against Stage 6 | `python -B research/scripts/data_integrity_check.py <stage6-app>` | DATA INTEGRITY VERIFIED |

The full e2e run reported "2 failed, 39 passed". The two failures were dark-mode contrast on the landing page; after that fix, the affected tests were rerun and passed (7 passed). Every other suite above passed in full.

## Coverage of the brief's Phase F list

| Requirement | Where it is tested |
| --- | --- |
| Model loading; artifacts missing → 503 | `test_v2_model.py`: load, hash and missing-artifact tests |
| Preprocessing and feature alignment | Exact match with the saved X matrices (all 4,538 rows); the 170-column order; derived features (season, age, flags) |
| Valid prediction | 1,289 saved validation and test predictions reproduced exactly; event 739-75 gives 1.8264 m |
| Missing inputs | Missing rainfall windows → 422, never imputed; the form blocks submission |
| Invalid inputs | Negative, non-numeric, boolean, NaN, decreasing, extra keys, bad date, unknown gauge or event; Warning or Peak passed as inputs → 422 |
| Extreme and out-of-range inputs | Rainfall above the training maximum → warning; above 5,000 mm → 422; year outside 1965–2009 → warning; year outside 1900–2100 → 422 |
| Backend API responses | `/v2/meta`, `/v2/stations`, `/v2/events`, `/v2/predict` (both modes), error formats |
| Frontend ↔ backend | `test_v2_predict_e2e.py`: the browser values equal the API values for both modes; backend validation error shown |
| Existing routes | All existing e2e and integration suites (above) |
| AI assistant | Page renders. With no Groq key, the backend returns 503 and the page shows "Groq API key is not configured on the backend." with no page error |
| Build and TypeScript | Both pass |
| No "live" labelling | The e2e test scans `/predict` for claims of live feeds, alerts, real-time data or evacuation; every API response has `live_data: false` |

## Not tested

- **Windows.** The team's Windows `.venv` lacked xgboost. Run `pip install xgboost==3.4.1` (or `start.bat`, which installs `requirements.txt`), then open `/predict`.
- **Live Groq call.** There is no API key in the test environment, so a real assistant answer was not exercised.
- **Hosted deployment.** Not tested, as in Stage 8.
- **Real-time data.** There is none: no live source exists to test.
