"""A stand-in for the Open-Meteo forecast API, for tests only (no network).

`forecast_body()` builds a response in Open-Meteo's documented format (https://open-meteo.com/en/docs): top-level
latitude/longitude/elevation/utc_offset_seconds/timezone, `current` + `current_units`, `hourly` + `hourly_units`,
`daily` + `daily_units`, with hourly times as local ISO strings ("YYYY-MM-DDTHH:MM") when a timezone is requested.
The values are synthetic and deterministic; they are test data, never shown as real weather.

Run as a server for browser tests:
    python -m tests.support.open_meteo_fake --port 8765
and start FastAPI with OPEN_METEO_BASE_URL=http://127.0.0.1:8765.
Control:  POST /__mode {"mode": "ok" | "timeout" | "error" | "bad_json" | "rate_limited", "delay_s": 4}
          GET  /__last  -> the query parameters of the last forecast request
"""
from __future__ import annotations

import argparse
import json
import threading
import time
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

OFFSET = 19800  # Asia/Kolkata


def forecast_body(lat: float = 21.2167, lon: float = 86.1167, now_local: datetime = datetime(2026, 12, 1, 17, 15),
                  past_days: int = 7, forecast_days: int = 3, gaps: bool = False) -> dict:
    start = (now_local - timedelta(days=past_days)).replace(hour=0, minute=0, second=0, microsecond=0)
    n_days = past_days + forecast_days
    hours = [start + timedelta(hours=i) for i in range(n_days * 24)]
    # deterministic rain: a wet spell two days ago and showers forecast tomorrow afternoon
    def rain_at(t: datetime) -> float:
        d = (t.date() - now_local.date()).days
        if d == -2 and 10 <= t.hour <= 15: return 4.2
        if d == 1 and 13 <= t.hour <= 16: return 2.5
        if d == 0 and t.hour == 16: return 0.6
        return 0.0
    precip = [round(rain_at(t) + (0.1 if rain_at(t) else 0.0), 1) for t in hours]
    rain = [round(rain_at(t), 1) for t in hours]
    prob = [None if t <= now_local else (70 if rain_at(t) else 10) for t in hours]
    if gaps:                                    # a missing value must stay missing (never turned into 0)
        precip[len(precip) // 2 - 30] = None
    days = [(start + timedelta(days=i)).date() for i in range(n_days)]
    dsum = lambda arr, d: None if any(arr[i] is None for i, t in enumerate(hours) if t.date() == d) else round(sum(arr[i] for i, t in enumerate(hours) if t.date() == d), 1)
    dprob = [max([p for p, t in zip(prob, hours) if t.date() == d and p is not None], default=None) for d in days]
    return {
        "latitude": round(lat * 4) / 4 + 0.0, "longitude": round(lon * 4) / 4 + 0.125, "generationtime_ms": 0.21,
        "utc_offset_seconds": OFFSET, "timezone": "Asia/Kolkata", "timezone_abbreviation": "GMT+5:30", "elevation": 38.0,
        "current_units": {"time": "iso8601", "interval": "seconds", "temperature_2m": "°C", "relative_humidity_2m": "%", "precipitation": "mm", "rain": "mm"},
        "current": {"time": now_local.strftime("%Y-%m-%dT%H:%M"), "interval": 900, "temperature_2m": 24.6, "relative_humidity_2m": 71,
                    "precipitation": 0.0, "rain": 0.0},
        "hourly_units": {"time": "iso8601", "precipitation": "mm", "rain": "mm", "precipitation_probability": "%"},
        "hourly": {"time": [t.strftime("%Y-%m-%dT%H:%M") for t in hours], "precipitation": precip, "rain": rain, "precipitation_probability": prob},
        "daily_units": {"time": "iso8601", "precipitation_sum": "mm", "rain_sum": "mm", "precipitation_probability_max": "%"},
        "daily": {"time": [d.isoformat() for d in days], "precipitation_sum": [dsum(precip, d) for d in days],
                  "rain_sum": [dsum(rain, d) for d in days], "precipitation_probability_max": dprob},
    }


STATE = {"mode": "ok", "delay_s": 4.0, "last": None, "count": 0}
LOCK = threading.Lock()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):  # quiet
        pass

    def _send(self, status: int, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(status); self.send_header("Content-Type", ctype); self.send_header("Content-Length", str(len(data))); self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        u = urlparse(self.path)
        if u.path == "/__last":
            return self._send(200, {"last": STATE["last"], "count": STATE["count"]})
        if u.path != "/v1/forecast":
            return self._send(404, {"error": True, "reason": "Not found"})
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        with LOCK:
            STATE["last"] = q; STATE["count"] += 1
            mode, delay = STATE["mode"], STATE["delay_s"]
        if mode == "timeout":
            time.sleep(delay)
        if mode == "error":
            return self._send(500, {"error": True, "reason": "Internal error (simulated)"})
        if mode == "rate_limited":
            return self._send(429, {"error": True, "reason": "Daily API request limit exceeded (simulated)"})
        if mode == "bad_json":
            return self._send(200, b"<html>maintenance</html>", "text/html")
        now = datetime.utcnow() + timedelta(seconds=OFFSET)
        now = now.replace(minute=now.minute - now.minute % 15, second=0, microsecond=0)
        return self._send(200, forecast_body(float(q["latitude"]), float(q["longitude"]), now, int(q.get("past_days", 7)), int(q.get("forecast_days", 3))))

    def do_POST(self):
        if urlparse(self.path).path != "/__mode":
            return self._send(404, {})
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        with LOCK:
            STATE["mode"] = body.get("mode", "ok"); STATE["delay_s"] = float(body.get("delay_s", STATE["delay_s"]))
        return self._send(200, {"mode": STATE["mode"]})


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--port", type=int, default=8765)
    a = ap.parse_args()
    ThreadingHTTPServer(("127.0.0.1", a.port), Handler).serve_forever()
