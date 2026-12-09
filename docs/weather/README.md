# TerraSense station weather (Open-Meteo)

**Status:** added on 1 December 2026.
**Where it appears:** a "Weather at this gauge" panel on each station page (`/stations?station=<id>`) and on the Exceedance estimator (`/predict`) once a gauge is chosen.
**API:** `GET /weather/stations/{gauge_id}`.

TerraSense retrieves weather for the selected station's own latitude and longitude from the free [Open-Meteo forecast API](https://open-meteo.com/en/docs). The weather is shown **for context only**:
- it is **not** a river-level or gauge reading;
- it is **not** passed to the V2 exceedance model or any other TerraSense model;
- it is **not** equivalent to the EM-Earth rainfall the V2 model was trained on.

TerraSense still does not forecast floods. The forecast shown is Open-Meteo's weather forecast.

## 1. Architecture

```
Browser
  /stations (components/research/research-view.tsx) ─┐
  /predict  (components/platform/predict-view.tsx)  ─┴─ components/platform/weather-panel.tsx ── lib/weather-api.ts
        │   fetch('/api/py/weather/stations/<id>')
Next.js /api/py/[...slug] (existing proxy, unchanged; 10 s limit)
        │
FastAPI backend/main.py ── include_router(backend/weather/api.py)          prefix /weather
        │
backend/weather/service.py  WeatherService
   ├─ coordinates: backend/research/data/stations.csv (155 gauges; the existing station metadata)
   ├─ validation: present, numeric, finite, within lat/lon range, inside India's bounds
   ├─ cache: per station, 15 minutes, in memory (failures are not cached)
   └─ requests.get  https://api.open-meteo.com/v1/forecast   (timeout 3 s connect / 6 s read)

backend/v2/*  (V2 exceedance model): unchanged, no import of or path from backend/weather
```

**Separation from the V2 model:**
- `backend/v2/` does not reference `weather` or Open-Meteo. A unit test checks this.
- The V2 request schema forbids extra fields, so weather fields are rejected (HTTP 422).
- The scenario form on `/predict` is never filled in from weather.
- A test confirms that the V2 model file's hash is unchanged and that event 739-75 still gives 1.8264 m while weather is failing.

**Keys.** The free non-commercial endpoint needs no API key, so none is stored, sent or exposed. Open-Meteo's terms for free use:
- fewer than 10,000 calls a day (also 5,000 an hour and 600 a minute);
- non-commercial use only;
- data under CC BY 4.0, with attribution.

The 15-minute cache means at most one call per station every 15 minutes.

## 2. What is requested

`GET https://api.open-meteo.com/v1/forecast` with:

| Parameter | Value |
| --- | --- |
| `latitude`, `longitude` | The station's coordinates from the station metadata, to 4 decimals |
| `current` | `temperature_2m, relative_humidity_2m, precipitation, rain` |
| `hourly` | `precipitation, rain, precipitation_probability` |
| `daily` | `precipitation_sum, rain_sum, precipitation_probability_max` |
| `past_days`, `forecast_days` | 7, 3 |
| `timezone` | `Asia/Kolkata` (all 155 gauges are in India) |
| `precipitation_unit`, `temperature_unit` | `mm`, `celsius` |

The returned units are checked. If Open-Meteo reported different units (inches or °F, for example), the response is rejected rather than mislabelled.

## 3. How each value is labelled

| Kind (`kind` in the API) | On screen | What it is |
| --- | --- | --- |
| `current_model` | "Current weather (model-based)" | Open-Meteo's current conditions. These come from 15-minute weather-model data, not a rain gauge. Precipitation and rain are totals for the 15 minutes ending at the valid time |
| `recent_model` | "Recent weather (past, model data)" | The last 24 hours (hourly) and the last 7 full days (daily), from the forecast API's `past_days`. This is archived model data, not observations |
| `today_mixed` | "Today: past hours and forecast hours" | Today's daily total, which combines hours already past and hours still forecast |
| `forecast` | "Weather forecast" (dashed tag, hatched bars) | The next 48 hours (hourly, with the chance of rain) and the next 2 days (daily) |

Other data types keep their existing labels:
- **Historical flood events:** "Historical observation" and INDOFLOODS.
- **Manually entered scenario inputs:** "Manually entered scenario (not live data, not a measurement)" on `/predict`.

**Two times are always shown:**
- **Weather valid at** (`current.valid_at`): the time the weather values refer to, given in IST with its offset.
- **Retrieved from Open-Meteo** (`retrieved_at`): when TerraSense actually received the data, in UTC in the API and shown as IST.

If a cached response is reused, the original retrieval time is kept and the page says "(reused for N min)".

**Missing data:**
- A missing value stays missing (`null`, shown as "Not available"). It is never turned into 0.
- A total is withheld if any value in it is missing, or if the period is incomplete.

## 4. API

### `GET /weather/stations/{gauge_id}`

**200, weather available** (abridged):

```json
{
  "available": true,
  "station": {"gauge_id": "739", "station_name": "Anandapur", "river": "Baitarni", "state": "Odisha",
              "latitude": 21.2111, "longitude": 86.1206, "coordinate_source": "TerraSense station metadata (INDOFLOODS gauge inventory)"},
  "grid_cell": {"latitude": 21.25, "longitude": 86.125, "elevation_m": 38.0, "note": "Open-Meteo returns the nearest model grid cell, ..."},
  "retrieved_at": "2026-12-01T11:47:03Z",
  "timezone": "Asia/Kolkata", "utc_offset_seconds": 19800,
  "current": {"kind": "current_model", "label": "Current conditions (model-based)", "valid_at": "2026-12-01T17:15+05:30",
              "interval_minutes": 15, "temperature_c": 24.6, "relative_humidity_pct": 71.0, "precipitation_mm": 0.0, "rain_mm": 0.0, "note": "..."},
  "recent": {"kind": "recent_model", "label": "Recent weather (past, model data)", "note": "...",
             "hourly_last_24h": [{"time": "2026-11-30T18:00+05:30", "precipitation_mm": 0.0, "rain_mm": 0.0}, "..."],
             "total_last_24h_mm": 0.7,
             "daily": [{"date": "2026-11-24", "precipitation_mm": 0.0, "rain_mm": 0.0}, "..."], "total_last_7d_mm": 25.8},
  "today": {"kind": "today_mixed", "date": "2026-12-01", "precipitation_mm": 0.7, "rain_mm": 0.6, "note": "..."},
  "forecast": {"kind": "forecast", "label": "Forecast", "note": "...",
               "hourly_next_48h": [{"time": "2026-12-01T18:00+05:30", "precipitation_mm": 0.0, "rain_mm": 0.0, "probability_pct": 10.0}, "..."],
               "total_next_24h_mm": 10.4, "total_next_48h_mm": 10.4,
               "daily": [{"date": "2026-12-02", "precipitation_mm": 10.4, "rain_mm": 10.0, "probability_max_pct": 70.0}, "..."]},
  "units": {"temperature": "°C", "relative_humidity": "%", "precipitation": "mm", "probability": "%"},
  "source": {"name": "Open-Meteo", "url": "https://open-meteo.com/", "endpoint": "https://api.open-meteo.com/v1/forecast",
             "licence": "CC BY 4.0", "licence_url": "https://creativecommons.org/licenses/by/4.0/",
             "attribution": "Weather data by Open-Meteo.com", "data_kind": "..."},
  "disclaimers": ["...not a river-level or gauge reading.", "Not used by the V2 exceedance model...", "TerraSense does not forecast floods..."],
  "v2_model_input": false,
  "cache": {"served_from_cache": false, "age_seconds": 0}
}
```

These example values come from the test fake, not real weather.
- **Hourly `time`:** the end of the hour that the total covers.
- **Past hours:** carry no probability.

**200, weather not available** (the station has no usable coordinates):

```json
{"available": false, "reason": "This station has no latitude and longitude in the TerraSense station metadata, so weather cannot be retrieved for it.",
 "station": {"gauge_id": "...", "latitude": null, "longitude": null, "...": "..."}, "source": {"...": "..."}, "v2_model_input": false}
```

Open-Meteo is not called, and no other station's coordinates are used. All 155 current stations have valid coordinates, so this case appears only if the metadata changes. It is covered by tests.

**Errors** all take the form `{"detail": "<message safe to show>", "code": "<code>"}`. Upstream internals (Open-Meteo's own error text, host names, stack traces) are logged on the server, not returned.

| Status | `code` | When |
| --- | --- | --- |
| 404 | `unknown_station` | The gauge is not one of the 155 stations |
| 422 | `invalid_station` | The gauge id is not a number of up to 6 digits |
| 502 | `upstream_unreachable` | Open-Meteo cannot be reached (DNS, connection refused, TLS) |
| 502 | `upstream_error` | Open-Meteo returned HTTP 4xx or 5xx (429 is reported as "limiting requests") or `{"error": true}` |
| 502 | `upstream_bad_data` | Not JSON, missing fields, mismatched array lengths or unexpected units |
| 504 | `upstream_timeout` | No answer within `OPEN_METEO_TIMEOUT_S` (6 s) |

**Configuration** (optional environment variables; the defaults suit normal use):

| Variable | Default | Purpose |
| --- | --- | --- |
| `OPEN_METEO_BASE_URL` | `https://api.open-meteo.com` | Upstream base URL (the tests point this at a local fake) |
| `OPEN_METEO_TIMEOUT_S` | `6` | Read timeout; must stay below the web proxy's 10 s |
| `WEATHER_CACHE_TTL_S` | `900` | Per-station cache lifetime |

## 5. Frontend states

| State | What is shown |
| --- | --- |
| Loading | "Retrieving weather from Open-Meteo…" |
| Error (timeout or upstream failure) | "Weather data unavailable." with the backend's message, a note that the estimator or historical records are not affected, and a **Try again** button |
| Unavailable (no coordinates) | "Weather not available for this station." with the reason |
| Loaded | Station and coordinates; valid time and retrieval time; current conditions; recent rainfall (7 days plus today, and the 24 h and 7-day totals); forecast rainfall (2 days, and the 24 h and 48 h totals); an hourly table (past 24 h, next 48 h); the grid cell used; attribution |

Forecast bars are hatched and tagged, so forecast and past values are never told apart by colour alone. No status colours are used.

## 6. Limitations

- **Model data, not measurements.** Open-Meteo's current and past values are weather-model output, not readings from a rain gauge at the station. The model grid cell can differ slightly from the gauge's coordinates.
- **Weather is not river level.** Rain near a gauge does not tell you the river's current level. River levels depend on upstream rain, reservoirs and the catchment.
- **Not an input to the V2 model.** Open-Meteo rainfall is a different product from EM-Earth: different models, grid and processing. Feeding it to the V2 model would need a feature-compatibility analysis and new validation. See section 7.
- **Third-party availability.** Open-Meteo's free tier has no uptime guarantee. When it fails, the panel shows an error and everything else keeps working.
- **No persistence.** Weather is not stored, so reports and saved snapshots do not include it.

## 7. Possible future integration with the model (not done)

Using Open-Meteo rainfall as V2 input would require several steps:
1. Build T1d–T10d from Open-Meteo's archive for the historical INDOFLOODS events.
2. Compare those values with EM-Earth for the same events (bias, scale, correlation).
3. Retrain or recalibrate on a single consistent source, and re-evaluate on held-out years and gauges.
4. Only then label any estimate as using current rainfall.

Even then, the model estimates exceedance *given* that the warning level has been crossed. It does not predict whether a flood will occur.

## 8. Tests and results

Run on 1 December 2026, against a production build (`next build && next start`) with FastAPI and PostgreSQL. The upstream was replaced by `tests/support/open_meteo_fake.py`, which returns synthetic data in Open-Meteo's documented response format.

| Suite | Result |
| --- | --- |
| `tests/unit/test_weather.py` | **32 passed**. Covers:<ul><li>coordinates of all 155 stations</li><li>invalid and missing coordinates</li><li>the station's own coordinates sent upstream</li><li>successful retrieval, labels and both timestamps</li><li>the past/forecast split and totals</li><li>missing values kept as null</li><li>timeout, connection failure, HTTP 500/400/429, HTML and error-body responses, with no leakage of upstream text</li><li>malformed upstream shapes and wrong units</li><li>caching and expiry, with failures not cached</li><li>the HTTP API</li><li>the V2 model unchanged and independent</li></ul> |
| `tests/e2e/test_weather_e2e.py` | **9 passed**. Covers:<ul><li>the station page panel, including values, labels, times, attribution, hourly tables and coordinates sent</li><li>`/predict`: separation statement, V2 replay still 1.83 m, scenario form not pre-filled</li><li>timeout: error, V2 still works, and **Try again** recovers</li><li>HTTP 500, invalid data and rate limiting: error shown, history still shown</li><li>missing coordinates: unavailable message, no upstream call</li><li>invalid station: 404/422, no panel</li><li>mobile at 390 px with no overflow</li></ul> |
| All unit tests | 228 passed, 1 skipped (the V2 matrix test that needs the handover folder) |
| All e2e tests | **50 passed**, including WCAG 2.1 AA (axe) in light and dark mode at 1440 and 390 px. The station page checked includes the weather panel |
| Integration | Passed in every suite (commands in `docs/v2_prediction/TEST_REPORT.md`):<ul><li>proxy modes and research reports security: 25 passed</li><li>reports security: 18 passed</li><li>acknowledgements: 10 passed</li><li>backend down: 8 passed (with FastAPI stopped, `/api/py/weather/...` returns 503 and pages still load)</li></ul> |
| Stage 6 data integrity check | DATA INTEGRITY VERIFIED |
| TypeScript, production build | Both pass |

**Not tested:** a call to the real Open-Meteo service. Neither this test environment nor the linked computer's command sandbox can reach api.open-meteo.com, because outbound access is restricted. The request format follows Open-Meteo's documentation, but it should be confirmed once on a normal network:

```bat
.venv\Scripts\activate
python -m uvicorn backend.main:app --port 8000
curl http://127.0.0.1:8000/weather/stations/739
```

A good result has `"available": true`, `current.valid_at` within the last 15 minutes, and `units.precipitation` equal to `"mm"`.

## 9. Files

**New:**
- `backend/weather/__init__.py`
- `backend/weather/service.py`
- `backend/weather/api.py`
- `lib/weather-api.ts`
- `components/platform/weather-panel.tsx`
- `tests/support/__init__.py`
- `tests/support/open_meteo_fake.py`
- `tests/unit/test_weather.py`
- `tests/e2e/test_weather_e2e.py`
- `docs/weather/README.md`

**Modified:**

| File | Change |
| --- | --- |
| `backend/main.py` | Two lines: import the weather router, then `app.include_router(weather_router)` |
| `components/research/research-view.tsx` | Imports `WeatherPanel` and renders it below the station classification and data-availability cards |
| `components/platform/predict-view.tsx` | Renders `WeatherPanel` below the estimator once a gauge is chosen; the header comment notes the separation. V2 logic is unchanged |
| `components/research/research-shared.tsx` | Disclaimer: "does not provide live monitoring, alerts or forecasts" becomes "does not provide live **flood** monitoring, alerts or **flood** forecasts" |
| `components/platform/shell.tsx` | Footer, the same narrowing plus "Station weather is shown from Open-Meteo." |
| `components/platform/about-view.tsx` | New "Station weather" item in the scope list; the "does not provide" item is narrowed to floods |
| `tests/unit/test_research_ui_refinement.py`, `tests/e2e/test_research_e2e.py` | Expect the new disclaimer text exactly; no check was removed |
| `README.md`, `docs/v2_prediction/README.md` | Point to this document; the architecture notes the separate weather module |

**Not changed:** the V2 model and its artifacts, the Stage 8 data and model, the proxy, the AI assistant, reports and analytics.

The disclaimer edits were needed because the old wording ("no live monitoring … or forecasts") would no longer be accurate once the site shows current weather and a weather forecast. The new wording keeps the same meaning for floods.
