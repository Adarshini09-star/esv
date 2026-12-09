"""Station weather from the Open-Meteo forecast API (https://open-meteo.com/en/docs).

Separate from every model in TerraSense: nothing here is passed to the V2 exceedance model or the Stage 8 model.

What Open-Meteo returns, and how it is labelled here:
  current   "Current conditions (model-based)": Open-Meteo's current values come from 15-minutely weather-model data,
            not from a rain gauge or weather station; precipitation and rain are totals for the interval ending at `valid_at`.
  recent    "Recent weather (past, model data)": hourly and daily values before the current time, from the forecast API's
            `past_days` (archived model output, not observations).
  today     today's daily total: part past, part forecast.
  forecast  "Forecast": values after the current time.

Two different times are always reported: `retrieved_at` (when TerraSense received the data from Open-Meteo, UTC) and
`current.valid_at` (the time the weather values refer to, local time with its UTC offset).
Weather is not a river level: it is the grid cell nearest the gauge's coordinates.
"""
from __future__ import annotations

import logging
import math
import os
import pathlib
import re
import threading
import time
from datetime import datetime, timedelta, timezone

import pandas as pd
import requests

log = logging.getLogger("terrasense.weather")

STATIONS_CSV = pathlib.Path(__file__).resolve().parents[1] / "research" / "data" / "stations.csv"
BASE_URL = os.environ.get("OPEN_METEO_BASE_URL", "https://api.open-meteo.com").rstrip("/")
TIMEOUT_S = float(os.environ.get("OPEN_METEO_TIMEOUT_S", "6"))        # below the web proxy's 10 s
CACHE_TTL_S = float(os.environ.get("WEATHER_CACHE_TTL_S", "900"))     # 15 min: Open-Meteo's current data step
TZ = "Asia/Kolkata"                                                  # every INDOFLOODS gauge is in India
PAST_DAYS, FORECAST_DAYS = 7, 3

CURRENT_VARS = ("temperature_2m", "relative_humidity_2m", "precipitation", "rain")
HOURLY_VARS = ("precipitation", "rain", "precipitation_probability")
DAILY_VARS = ("precipitation_sum", "rain_sum", "precipitation_probability_max")
UNITS = {"temperature_2m": "°C", "relative_humidity_2m": "%", "precipitation": "mm", "rain": "mm", "precipitation_probability": "%",
         "precipitation_sum": "mm", "rain_sum": "mm", "precipitation_probability_max": "%"}
INDIA_BOUNDS = {"lat": (6.0, 37.5), "lon": (68.0, 97.5)}            # plausibility check for INDOFLOODS gauges

SOURCE = {
    "name": "Open-Meteo",
    "url": "https://open-meteo.com/",
    "endpoint": "https://api.open-meteo.com/v1/forecast",
    "licence": "CC BY 4.0",
    "licence_url": "https://creativecommons.org/licenses/by/4.0/",
    "attribution": "Weather data by Open-Meteo.com",
    "data_kind": "Weather-model data (current conditions, recent past and forecast); not rain-gauge or river-level measurements.",
}
DISCLAIMERS = [
    "Weather for the model grid cell nearest the gauge's coordinates. It is not a river-level or gauge reading.",
    "Not used by the V2 exceedance model, and not equivalent to the EM-Earth rainfall the model was trained on.",
    "TerraSense does not forecast floods. The forecast shown is Open-Meteo's weather forecast.",
]


class WeatherError(Exception):
    """An error with a status and a message that is safe to show in the browser."""
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


def _num(v):
    """A finite float, or None (missing stays missing; it is never turned into zero)."""
    if v is None or isinstance(v, bool):
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def validate_coordinates(lat, lon) -> tuple[float | None, float | None, str | None]:
    """Return (lat, lon, None) if usable, else (None, None, reason). No substitute coordinates are ever used."""
    la, lo = _num(lat), _num(lon)
    if la is None or lo is None:
        return None, None, "This station has no latitude and longitude in the TerraSense station metadata, so weather cannot be retrieved for it."
    if not (-90 <= la <= 90 and -180 <= lo <= 180):
        return None, None, "This station's coordinates in the station metadata are not valid latitude and longitude values, so weather cannot be retrieved for it."
    (a, b), (c, d) = INDIA_BOUNDS["lat"], INDIA_BOUNDS["lon"]
    if not (a <= la <= b and c <= lo <= d):
        return None, None, "This station's coordinates in the station metadata fall outside India, which suggests an error, so weather is not retrieved for them."
    return la, lo, None


class WeatherService:
    def __init__(self, stations: pd.DataFrame | None = None, session: requests.Session | None = None,
                 base_url: str = BASE_URL, timeout_s: float = TIMEOUT_S, ttl_s: float = CACHE_TTL_S, clock=time.monotonic, now=None):
        if stations is None:
            stations = pd.read_csv(STATIONS_CSV, dtype={"gauge_id": str})
        self.stations = stations.set_index("gauge_id", drop=False)
        self.session = session or requests.Session()
        self.url = f"{base_url.rstrip('/')}/v1/forecast"
        self.timeout_s, self.ttl_s, self.clock = timeout_s, ttl_s, clock
        self.now = now or (lambda: datetime.now(timezone.utc))
        self._cache: dict[str, tuple[float, dict]] = {}
        self._lock = threading.Lock()

    # ------------------------------------------------------------------ station
    def station(self, gauge_id: str) -> dict:
        if not re.fullmatch(r"\d{1,6}", gauge_id or ""):
            raise WeatherError(422, "invalid_station", "A gauge id is a number of up to six digits.")
        if gauge_id not in self.stations.index:
            raise WeatherError(404, "unknown_station", f"Gauge {gauge_id} is not one of the {len(self.stations)} TerraSense stations.")
        r = self.stations.loc[gauge_id]
        s = lambda k: (None if k not in r or pd.isna(r[k]) else str(r[k]))
        lat, lon, reason = validate_coordinates(r.get("latitude"), r.get("longitude"))
        return {"gauge_id": gauge_id, "station_name": s("station_name"), "river": s("river"), "state": s("state"),
                "latitude": lat, "longitude": lon, "coordinate_source": "TerraSense station metadata (INDOFLOODS gauge inventory)",
                "_reason": reason}

    # ------------------------------------------------------------------ public
    def for_station(self, gauge_id: str) -> dict:
        st = self.station(gauge_id)
        reason = st.pop("_reason")
        if reason:
            return {"available": False, "reason": reason, "station": st, "source": SOURCE, "v2_model_input": False}
        with self._lock:
            hit = self._cache.get(gauge_id)
        if hit and self.clock() - hit[0] < self.ttl_s:
            out = dict(hit[1])
            out["cache"] = {"served_from_cache": True, "age_seconds": int(self.clock() - hit[0])}
            return out
        raw = self._fetch(st["latitude"], st["longitude"])
        out = self._shape(st, raw, retrieved_at=self.now())
        with self._lock:
            self._cache[gauge_id] = (self.clock(), out)
        return {**out, "cache": {"served_from_cache": False, "age_seconds": 0}}

    # ------------------------------------------------------------------ upstream
    def params(self, lat: float, lon: float) -> dict:
        return {"latitude": f"{lat:.4f}", "longitude": f"{lon:.4f}", "current": ",".join(CURRENT_VARS), "hourly": ",".join(HOURLY_VARS),
                "daily": ",".join(DAILY_VARS), "past_days": PAST_DAYS, "forecast_days": FORECAST_DAYS, "timezone": TZ,
                "timeformat": "iso8601", "precipitation_unit": "mm", "temperature_unit": "celsius"}

    def _fetch(self, lat: float, lon: float) -> dict:
        try:
            r = self.session.get(self.url, params=self.params(lat, lon), timeout=(min(3.0, self.timeout_s), self.timeout_s),
                                 headers={"User-Agent": "TerraSense research platform (non-commercial)"})
        except requests.Timeout:
            log.warning("Open-Meteo timeout after %.1fs", self.timeout_s)
            raise WeatherError(504, "upstream_timeout", f"Open-Meteo did not respond within {self.timeout_s:g} seconds. Weather data is unavailable right now.")
        except requests.RequestException as e:
            log.warning("Open-Meteo request failed: %s", e)
            raise WeatherError(502, "upstream_unreachable", "Open-Meteo could not be reached. Weather data is unavailable right now.")
        if r.status_code != 200:
            log.warning("Open-Meteo HTTP %s: %s", r.status_code, r.text[:300])
            msg = "Open-Meteo is limiting requests" if r.status_code == 429 else f"Open-Meteo returned an error (HTTP {r.status_code})"
            raise WeatherError(502, "upstream_error", f"{msg}. Weather data is unavailable right now.")
        try:
            body = r.json()
        except ValueError:
            raise WeatherError(502, "upstream_bad_data", "Open-Meteo returned data in an unexpected format. Weather data is unavailable right now.")
        if not isinstance(body, dict) or body.get("error"):
            log.warning("Open-Meteo error body: %s", str(body)[:300])
            raise WeatherError(502, "upstream_error", "Open-Meteo returned an error. Weather data is unavailable right now.")
        return body

    # ------------------------------------------------------------------ shaping
    def _shape(self, st: dict, b: dict, retrieved_at: datetime) -> dict:
        bad = WeatherError(502, "upstream_bad_data", "Open-Meteo returned data in an unexpected format. Weather data is unavailable right now.")
        try:
            off = int(b["utc_offset_seconds"])
            cur, hr, dy = b["current"], b["hourly"], b["daily"]
            units = {**b.get("current_units", {}), **b.get("hourly_units", {}), **b.get("daily_units", {})}
            ht, dt = list(hr["time"]), list(dy["time"])
            for k in HOURLY_VARS:
                if len(hr[k]) != len(ht): raise bad
            for k in DAILY_VARS:
                if len(dy[k]) != len(dt): raise bad
            for k, u in UNITS.items():                          # never mislabel a unit: wrong units mean no data
                if k in units and units[k] != u: raise bad
            tz = timezone(timedelta(seconds=off))
            parse = lambda s: datetime.fromisoformat(s).replace(tzinfo=tz)
            now_local = parse(cur["time"])
            interval_min = int(cur.get("interval", 900)) // 60
        except WeatherError:
            raise
        except (KeyError, TypeError, ValueError):
            log.warning("Open-Meteo response missing fields: %s", sorted(b)[:20])
            raise bad
        iso = lambda d: d.isoformat(timespec="minutes")

        hours = [{"time": iso(parse(t)), "precipitation_mm": _num(hr["precipitation"][i]), "rain_mm": _num(hr["rain"][i]),
                  "probability_pct": _num(hr["precipitation_probability"][i]), "_t": parse(t)} for i, t in enumerate(ht)]
        past_h = [h for h in hours if h["_t"] <= now_local][-24:]        # hourly values are totals for the hour ending at `time`
        next_h = [h for h in hours if h["_t"] > now_local][:48]
        for h in past_h:
            h.pop("probability_pct")                                    # a probability has no meaning for past hours
        for h in past_h + next_h:
            h.pop("_t")
        today = now_local.date().isoformat()
        days = [{"date": d, "precipitation_mm": _num(dy["precipitation_sum"][i]), "rain_mm": _num(dy["rain_sum"][i]),
                 "probability_max_pct": _num(dy["precipitation_probability_max"][i])} for i, d in enumerate(dt)]
        past_d = [{k: v for k, v in d.items() if k != "probability_max_pct"} for d in days if d["date"] < today][-PAST_DAYS:]
        today_d = next((d for d in days if d["date"] == today), None)
        next_d = [d for d in days if d["date"] > today]

        def total(rows, key="precipitation_mm"):
            vals = [r[key] for r in rows]
            return None if not vals or any(v is None for v in vals) else round(sum(vals), 1)   # incomplete totals are not shown

        return {
            "available": True,
            "station": st,
            "grid_cell": {"latitude": _num(b.get("latitude")), "longitude": _num(b.get("longitude")), "elevation_m": _num(b.get("elevation")),
                          "note": "Open-Meteo returns the nearest model grid cell, which can differ slightly from the gauge's coordinates."},
            "retrieved_at": retrieved_at.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
            "timezone": b.get("timezone", TZ), "utc_offset_seconds": off,
            "current": {"kind": "current_model", "label": "Current conditions (model-based)", "valid_at": iso(now_local),
                        "interval_minutes": interval_min, "temperature_c": _num(cur.get("temperature_2m")),
                        "relative_humidity_pct": _num(cur.get("relative_humidity_2m")), "precipitation_mm": _num(cur.get("precipitation")),
                        "rain_mm": _num(cur.get("rain")),
                        "note": f"Open-Meteo's current conditions come from {interval_min}-minute weather-model data. Precipitation and rain are totals for the {interval_min} minutes ending at the valid time."},
            "recent": {"kind": "recent_model", "label": "Recent weather (past, model data)",
                       "note": "Past hours and days from Open-Meteo's forecast API (archived weather-model data), not rain-gauge observations.",
                       "hourly_last_24h": past_h, "total_last_24h_mm": total(past_h) if len(past_h) == 24 else None,
                       "daily": past_d, "total_last_7d_mm": total(past_d) if len(past_d) == PAST_DAYS else None},
            "today": None if today_d is None else {"kind": "today_mixed", **{k: v for k, v in today_d.items() if k != "probability_max_pct"},
                                                   "note": "Today's total combines hours already past (model data) and hours still forecast."},
            "forecast": {"kind": "forecast", "label": "Forecast", "note": "Open-Meteo weather forecast. Forecasts are uncertain and change with each model run.",
                         "hourly_next_48h": next_h, "total_next_24h_mm": total(next_h[:24]) if len(next_h) >= 24 else None,
                         "total_next_48h_mm": total(next_h[:48]) if len(next_h) >= 48 else None, "daily": next_d},
            "units": {"temperature": "°C", "relative_humidity": "%", "precipitation": "mm", "probability": "%"},
            "source": SOURCE, "disclaimers": DISCLAIMERS, "v2_model_input": False,
        }


_service: WeatherService | None = None
_service_lock = threading.Lock()


def get_service() -> WeatherService:
    global _service
    with _service_lock:
        if _service is None:
            _service = WeatherService()
        return _service
