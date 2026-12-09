"""Station weather (Open-Meteo): coordinates, retrieval, labelling, timestamps, errors, caching, and separation from the V2 model.
No network: Open-Meteo is replaced by a fake session that returns responses in the documented format (tests/support/open_meteo_fake.py).
"""
import json
import math
import pathlib
import sys
from datetime import datetime, timezone

import pandas as pd
import pytest
import requests
from fastapi.testclient import TestClient

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tests.support.open_meteo_fake import forecast_body                                    # noqa: E402
from backend.weather import service as W                                                 # noqa: E402

STATIONS = pd.read_csv(ROOT / "backend/research/data/stations.csv", dtype={"gauge_id": str})
NOW_UTC = datetime(2026, 12, 1, 11, 47, 3, tzinfo=timezone.utc)                         # 17:17 IST


class Resp:
    def __init__(self, status=200, body=None, text=None):
        self.status_code, self._body = status, body
        self.text = text if text is not None else json.dumps(body)

    def json(self):
        if self._body is None:
            raise ValueError("not json")
        return self._body


class FakeSession:
    def __init__(self, behaviour="ok", body=None):
        self.behaviour, self.body, self.calls = behaviour, body, []

    def get(self, url, params=None, timeout=None, headers=None):
        self.calls.append({"url": url, "params": params, "timeout": timeout})
        b = self.behaviour
        if b == "timeout": raise requests.Timeout("read timed out")
        if b == "connection": raise requests.ConnectionError("dns failure for api.open-meteo.com")
        if b == "http500": return Resp(500, {"error": True, "reason": "Internal error at node 7"})
        if b == "http400": return Resp(400, {"error": True, "reason": "Parameter 'latitude' out of range"})
        if b == "http429": return Resp(429, {"error": True, "reason": "Daily API request limit exceeded"})
        if b == "html": return Resp(200, None, "<html>maintenance</html>")
        if b == "error_body": return Resp(200, {"error": True, "reason": "Cannot initialize"})
        return Resp(200, self.body if self.body is not None else forecast_body(float(params["latitude"]), float(params["longitude"])))


class Clock:
    def __init__(self): self.t = 1000.0
    def __call__(self): return self.t


def svc(behaviour="ok", body=None, stations=STATIONS, ttl=900):
    s = FakeSession(behaviour, body)
    return W.WeatherService(stations=stations, session=s, ttl_s=ttl, timeout_s=6, clock=Clock(), now=lambda: NOW_UTC), s


# ---------------------------------------------------------------- coordinates
def test_every_station_has_valid_coordinates_from_metadata():
    for r in STATIONS.itertuples():
        lat, lon, reason = W.validate_coordinates(r.latitude, r.longitude)
        assert reason is None and lat == pytest.approx(r.latitude) and lon == pytest.approx(r.longitude), r.gauge_id


@pytest.mark.parametrize("lat,lon,word", [(None, 80.0, "no latitude"), (float("nan"), 80.0, "no latitude"), ("", 80.0, "no latitude"),
                                          (95.0, 80.0, "not valid"), (20.0, 200.0, "not valid"), (51.5, -0.1, "outside India"), (True, 80.0, "no latitude")])
def test_invalid_coordinates_are_rejected(lat, lon, word):
    la, lo, reason = W.validate_coordinates(lat, lon)
    assert la is None and lo is None and word in reason


def test_station_coordinates_sent_to_open_meteo_are_the_stations_own():
    s, sess = svc()
    out = s.for_station("739")
    row = STATIONS.set_index("gauge_id").loc["739"]
    p = sess.calls[0]["params"]
    assert p["latitude"] == f"{row.latitude:.4f}" and p["longitude"] == f"{row.longitude:.4f}"
    assert out["station"]["latitude"] == pytest.approx(row.latitude) and out["station"]["longitude"] == pytest.approx(row.longitude)
    assert out["station"]["station_name"] == "Anandapur"
    assert sess.calls[0]["url"].endswith("/v1/forecast")
    assert set(p["current"].split(",")) == {"temperature_2m", "relative_humidity_2m", "precipitation", "rain"}
    assert "precipitation_sum" in p["daily"] and "precipitation_probability" in p["hourly"] and p["timezone"] == "Asia/Kolkata"
    assert "apikey" not in p                                                      # no key: free non-commercial endpoint


def test_missing_coordinates_return_unavailable_without_calling_open_meteo():
    st = STATIONS.copy()
    st.loc[st.gauge_id == "739", ["latitude", "longitude"]] = [float("nan"), float("nan")]
    s, sess = svc(stations=st)
    out = s.for_station("739")
    assert out["available"] is False and "no latitude and longitude" in out["reason"]
    assert out["station"]["latitude"] is None and out["station"]["longitude"] is None
    assert sess.calls == []                                                      # no request, and no other station's coordinates
    json.dumps(out, allow_nan=False)


def test_unknown_and_malformed_station():
    s, _ = svc()
    for gid, status in (("99999", 404), ("abc", 422), ("", 422), ("1234567", 422), ("739;drop", 422)):
        with pytest.raises(W.WeatherError) as e:
            s.for_station(gid)
        assert e.value.status == status


# ---------------------------------------------------------------- successful retrieval and labels
def test_successful_retrieval_is_labelled_and_timestamped():
    s, _ = svc()
    out = s.for_station("739")
    json.dumps(out, allow_nan=False)
    assert out["available"] is True and out["v2_model_input"] is False
    assert out["source"]["name"] == "Open-Meteo" and out["source"]["licence"] == "CC BY 4.0"
    # two different times: retrieval (UTC, server clock) and weather validity (local, with offset)
    assert out["retrieved_at"] == "2026-12-01T11:47:03Z"
    c = out["current"]
    assert c["valid_at"] == "2026-12-01T17:15+05:30" and c["interval_minutes"] == 15
    assert c["temperature_c"] == 24.6 and c["relative_humidity_pct"] == 71 and c["precipitation_mm"] == 0.0 and c["rain_mm"] == 0.0
    assert c["kind"] == "current_model" and "model" in c["label"].lower()
    assert out["recent"]["kind"] == "recent_model" and out["forecast"]["kind"] == "forecast" and out["today"]["kind"] == "today_mixed"
    assert out["units"]["precipitation"] == "mm" and out["units"]["temperature"] == "°C"
    assert out["grid_cell"]["elevation_m"] == 38.0


def test_past_and_forecast_values_are_split_at_the_current_time():
    s, _ = svc()
    out = s.for_station("739")
    past, nxt = out["recent"]["hourly_last_24h"], out["forecast"]["hourly_next_48h"]
    assert len(past) == 24 and len(nxt) == 48
    assert past[-1]["time"] == "2026-12-01T17:00+05:30" and nxt[0]["time"] == "2026-12-01T18:00+05:30"
    assert all(t["time"] <= out["current"]["valid_at"] for t in past) and all(t["time"] > out["current"]["valid_at"] for t in nxt)
    assert all("probability_pct" not in h for h in past) and all("probability_pct" in h for h in nxt)
    assert [d["date"] for d in out["recent"]["daily"]] == [f"2026-11-{d:02d}" for d in range(24, 31)]
    assert out["today"]["date"] == "2026-12-01"
    assert [d["date"] for d in out["forecast"]["daily"]] == ["2026-12-02", "2026-12-03"]


def test_rainfall_totals():
    s, _ = svc()
    out = s.for_station("739")
    # fake: 4.3 mm/h precipitation for 6 hours on 29 Nov; 2.6 mm/h for 4 hours on 2 Dec; 0.7 mm at 16:00 today
    assert out["recent"]["daily"][-2] == {"date": "2026-11-29", "precipitation_mm": 25.8, "rain_mm": 25.2}
    assert out["recent"]["total_last_7d_mm"] == 25.8
    assert out["recent"]["total_last_24h_mm"] == 0.7
    assert out["forecast"]["daily"][0]["precipitation_mm"] == 10.4 and out["forecast"]["daily"][0]["probability_max_pct"] == 70
    assert out["forecast"]["total_next_24h_mm"] == 10.4 and out["forecast"]["total_next_48h_mm"] == 10.4


def test_missing_values_stay_missing_and_totals_are_withheld():
    s, _ = svc(body=forecast_body(gaps=True))
    out = s.for_station("739")
    json.dumps(out, allow_nan=False)
    flat = [h["precipitation_mm"] for h in out["recent"]["hourly_last_24h"]] + [d["precipitation_mm"] for d in out["recent"]["daily"]]
    assert None in flat                                                          # not replaced by zero
    assert out["recent"]["total_last_7d_mm"] is None


# ---------------------------------------------------------------- errors
@pytest.mark.parametrize("behaviour,status,code", [("timeout", 504, "upstream_timeout"), ("connection", 502, "upstream_unreachable"),
                                                   ("http500", 502, "upstream_error"), ("http400", 502, "upstream_error"),
                                                   ("http429", 502, "upstream_error"), ("html", 502, "upstream_bad_data"),
                                                   ("error_body", 502, "upstream_error")])
def test_upstream_failures_map_to_safe_errors(behaviour, status, code):
    s, _ = svc(behaviour)
    with pytest.raises(W.WeatherError) as e:
        s.for_station("739")
    assert (e.value.status, e.value.code) == (status, code)
    m = e.value.message
    assert "Weather data is unavailable" in m
    for leak in ("node 7", "dns", "Parameter", "Cannot initialize", "read timed out", "api.open-meteo.com", "Traceback"):
        assert leak not in m                                                     # upstream internals are logged, not shown


@pytest.mark.parametrize("mutate", [
    lambda b: b.pop("current"),
    lambda b: b["hourly"]["precipitation"].pop(),
    lambda b: b["hourly_units"].__setitem__("precipitation", "inch"),
    lambda b: b["current_units"].__setitem__("temperature_2m", "°F"),
    lambda b: b.__setitem__("utc_offset_seconds", "x"),
])
def test_unexpected_upstream_shapes_are_rejected(mutate):
    b = forecast_body(); mutate(b)
    s, _ = svc(body=b)
    with pytest.raises(W.WeatherError) as e:
        s.for_station("739")
    assert e.value.code == "upstream_bad_data"


def test_timeout_is_below_the_web_proxy_timeout():
    assert W.TIMEOUT_S < 10                                                      # app/api/py proxy aborts at 10 s
    s, sess = svc()
    s.for_station("739")
    assert sess.calls[0]["timeout"] == (3.0, 6)


# ---------------------------------------------------------------- caching
def test_cache_reuses_a_recent_retrieval_and_keeps_its_retrieval_time():
    s, sess = svc(ttl=900)
    a = s.for_station("739")
    s.clock.t += 600
    b = s.for_station("739")
    assert len(sess.calls) == 1 and b["cache"] == {"served_from_cache": True, "age_seconds": 600}
    assert b["retrieved_at"] == a["retrieved_at"]                               # the real retrieval time, not the request time
    s.clock.t += 301
    s.for_station("739")
    assert len(sess.calls) == 2                                                  # expired after 15 minutes
    s.for_station("243")
    assert len(sess.calls) == 3                                                  # cached per station


def test_failures_are_not_cached():
    s, sess = svc("timeout")
    for _ in range(2):
        with pytest.raises(W.WeatherError):
            s.for_station("739")
    assert len(sess.calls) == 2


# ---------------------------------------------------------------- HTTP API and separation from the V2 model
@pytest.fixture()
def client(monkeypatch):
    from backend.main import app
    s, _ = svc()
    monkeypatch.setattr(W, "_service", s)
    return TestClient(app)


def test_api_success_and_errors(client, monkeypatch):
    r = client.get("/weather/stations/739")
    assert r.status_code == 200 and r.json()["available"] is True and r.json()["station"]["gauge_id"] == "739"
    assert client.get("/weather/stations/99999").status_code == 404
    assert client.get("/weather/stations/abc").json() == {"detail": "A gauge id is a number of up to six digits.", "code": "invalid_station"}
    t, _ = svc("timeout")
    monkeypatch.setattr(W, "_service", t)
    r = client.get("/weather/stations/739")
    assert r.status_code == 504 and r.json()["code"] == "upstream_timeout"


def test_v2_model_is_unchanged_and_independent_of_weather(client, monkeypatch):
    import hashlib
    art = ROOT / "backend/v2/artifacts/xgb_temporal.pkl"
    assert hashlib.sha256(art.read_bytes()).hexdigest().startswith("10c5d9bb9f65d0cb")
    before = client.post("/v2/predict", json={"mode": "historical_event", "event_id": "739-75"}).json()["prediction"]["exceedance_m"]
    t, _ = svc("timeout")
    monkeypatch.setattr(W, "_service", t)                                        # weather down: V2 still works
    assert client.get("/weather/stations/739").status_code == 504
    after = client.post("/v2/predict", json={"mode": "historical_event", "event_id": "739-75"}).json()["prediction"]["exceedance_m"]
    assert before == after == 1.8264
    src = (ROOT / "backend/v2/service.py").read_text(encoding="utf-8") + (ROOT / "backend/v2/api.py").read_text(encoding="utf-8")
    assert "weather" not in src.lower() and "open-meteo" not in src.lower()      # no path from weather into the model
    # the API refuses weather fields as model inputs
    r = client.post("/v2/predict", json={"mode": "scenario", "gauge_id": "739", "start_date": "2026-12-01",
                                         "rainfall_mm": {f"T{i}d": float(i) for i in range(1, 11)}, "weather": {"source": "open-meteo"}})
    assert r.status_code == 422
