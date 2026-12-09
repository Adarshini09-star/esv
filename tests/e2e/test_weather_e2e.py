"""Browser tests for station weather: browser -> /api/py proxy -> FastAPI /weather -> (fake) Open-Meteo.

The upstream is the fake in tests/support/open_meteo_fake.py, so success, timeout and failure can be produced on demand:
    python -m tests.support.open_meteo_fake --port 8765 &
    OPEN_METEO_BASE_URL=http://127.0.0.1:8765 OPEN_METEO_TIMEOUT_S=2 WEATHER_CACHE_TTL_S=0 python -m uvicorn backend.main:app --port 8000 &
    TERRASENSE_BASE_URL=http://localhost:3000 python -m pytest tests/e2e/test_weather_e2e.py -v
The fake's values are synthetic test data. The real Open-Meteo is not contacted by these tests.
"""
import json
import os
import pathlib
import re
import sys
import urllib.request

import pandas as pd
import pytest
from playwright.sync_api import expect, sync_playwright

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
BASE = os.environ.get("TERRASENSE_BASE_URL", "http://localhost:3000")
FAKE = os.environ.get("TERRASENSE_FAKE_OPEN_METEO", "http://127.0.0.1:8765")
SHOTS = pathlib.Path(os.environ.get("TERRASENSE_SCREENSHOTS", "/tmp/terrasense-e2e-screenshots")); SHOTS.mkdir(parents=True, exist_ok=True)
STATIONS = pd.read_csv(ROOT / "backend/research/data/stations.csv", dtype={"gauge_id": str}).set_index("gauge_id")
FORBIDDEN = [r"flood alert", r"live rainfall", r"real-time", r"river level is", r"current river", r"flood forecast(?!s)", r"warning issued"]


def _fake_up():
    try:
        urllib.request.urlopen(f"{FAKE}/__last", timeout=2); return True
    except Exception:
        return False


pytestmark = pytest.mark.skipif(not _fake_up(), reason=f"fake Open-Meteo not running at {FAKE}")


def mode(m, delay=4):
    req = urllib.request.Request(f"{FAKE}/__mode", data=json.dumps({"mode": m, "delay_s": delay}).encode(), headers={"Content-Type": "application/json"})
    urllib.request.urlopen(req, timeout=5)


def last_query():
    return json.load(urllib.request.urlopen(f"{FAKE}/__last", timeout=5))["last"]


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        yield b
        b.close()


@pytest.fixture()
def page(browser):
    mode("ok")
    ctx = browser.new_context(viewport={"width": 1440, "height": 1000})
    pg = ctx.new_page()
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    yield pg
    ctx.close()
    mode("ok")
    assert not errors, errors


def test_station_page_shows_labelled_weather_for_the_stations_own_coordinates(page):
    page.goto(f"{BASE}/stations?station=739")
    panel = page.get_by_test_id("weather-panel")
    expect(page.get_by_test_id("weather-current")).to_be_visible(timeout=30000)
    lat, lon = STATIONS.loc["739", "latitude"], STATIONS.loc["739", "longitude"]
    q = last_query()
    assert (q["latitude"], q["longitude"]) == (f"{lat:.4f}", f"{lon:.4f}")                   # the station's metadata coordinates
    expect(page.get_by_test_id("weather-station")).to_contain_text(f"Anandapur (gauge 739, {lat:.4f}° N, {lon:.4f}° E from the station metadata)")
    expect(page.get_by_test_id("weather-temperature")).to_contain_text("24.6 °C")
    expect(page.get_by_test_id("weather-humidity")).to_contain_text("71%")
    expect(page.get_by_test_id("weather-precipitation")).to_contain_text("In the 15 min to the valid time")
    # two distinct times, both in IST
    expect(page.get_by_test_id("weather-valid-at")).to_have_text(re.compile(r"\d{1,2} \w{3} \d{4}, \d{2}:\d{2} IST$"))
    expect(page.get_by_test_id("weather-retrieved-at")).to_have_text(re.compile(r"\d{1,2} \w{3} \d{4}, \d{2}:\d{2}:\d{2} IST$"))
    # each kind of value is labelled; forecast bars are marked as forecast, not only by colour
    for k, text in (("current", "Current weather (model-based)"), ("recent", "Recent weather (past, model data)"), ("forecast", "Weather forecast")):
        expect(panel.locator(f'[data-kind="{k}"]').first).to_contain_text(text)
    expect(page.get_by_test_id("weather-recent-days").locator("li")).to_have_count(8)            # 7 past days + today
    expect(page.get_by_test_id("weather-recent-days").locator('li[data-kind="today"]')).to_contain_text("(today)")
    assert page.get_by_test_id("weather-forecast-days").locator('li[data-kind="forecast"]').count() == 2
    expect(page.get_by_test_id("weather-total-7d")).to_have_text("25.8 mm")
    expect(page.get_by_test_id("weather-next-24h")).to_have_text("10.4 mm")
    expect(page.get_by_test_id("weather-separation")).to_contain_text("not a river-level reading")
    link = page.get_by_test_id("weather-attribution").get_by_role("link", name="Weather data by Open-Meteo.com")
    expect(link).to_have_attribute("href", "https://open-meteo.com/")
    expect(page.get_by_test_id("weather-attribution").get_by_role("link", name="CC BY 4.0")).to_be_visible()
    page.get_by_text("Show hourly rainfall as a table").click()
    expect(page.get_by_test_id("weather-hourly-forecast").locator("tbody tr")).to_have_count(48)
    expect(page.get_by_test_id("weather-hourly-past").locator("tbody tr")).to_have_count(24)
    # historical content is still there and still primary
    expect(page.get_by_test_id("station-name")).to_have_text("Anandapur")
    text = panel.inner_text()
    for pat in FORBIDDEN:
        assert not re.search(pat, text, re.I), pat
    panel.screenshot(path=str(SHOTS / "w01_station_weather.png"))


def test_estimator_keeps_weather_separate_and_v2_unchanged(page):
    page.goto(f"{BASE}/predict")
    expect(page.get_by_test_id("v2-model-card")).to_be_visible(timeout=30000)
    page.get_by_test_id("v2-search").fill("Anandapur")
    page.get_by_test_id("v2-gauge").select_option("739")
    expect(page.get_by_test_id("weather-current")).to_be_visible(timeout=30000)
    expect(page.get_by_test_id("weather-separation")).to_contain_text("not passed to the V2 model")
    expect(page.get_by_test_id("weather-separation")).to_contain_text("not equivalent to the EM-Earth rainfall")
    page.get_by_test_id("v2-event").select_option("739-75")
    page.get_by_test_id("v2-run").click()
    expect(page.get_by_test_id("v2-estimate-value")).to_have_text("1.83 m", timeout=20000)
    expect(page.get_by_test_id("v2-input-source")).to_contain_text("INDOFLOODS historical record")
    # the scenario form is never pre-filled from weather
    page.get_by_test_id("v2-mode-scenario").click()
    for i in range(1, 11):
        expect(page.get_by_test_id(f"v2-T{i}d")).to_have_value("")
    page.screenshot(path=str(SHOTS / "w02_estimator_with_weather.png"), full_page=True)


def test_timeout_shows_a_clear_error_and_v2_still_works(page):
    mode("timeout", delay=4)                                                    # backend gives up after 2 s in this setup
    page.goto(f"{BASE}/predict")
    expect(page.get_by_test_id("v2-model-card")).to_be_visible(timeout=30000)
    page.get_by_test_id("v2-search").fill("Anandapur")
    page.get_by_test_id("v2-gauge").select_option("739")
    expect(page.get_by_test_id("weather-loading")).to_be_visible()
    err = page.get_by_test_id("weather-error")
    expect(err).to_contain_text("Weather data unavailable", timeout=30000)
    expect(err).to_contain_text("Open-Meteo did not respond within 2 seconds")
    expect(err).to_contain_text("The exceedance estimator is not affected")
    page.get_by_test_id("v2-event").select_option("739-75")
    page.get_by_test_id("v2-run").click()
    expect(page.get_by_test_id("v2-estimate-value")).to_have_text("1.83 m", timeout=20000)
    page.screenshot(path=str(SHOTS / "w03_weather_timeout.png"), full_page=True)
    mode("ok")
    page.get_by_test_id("weather-retry").click()                                 # recovers without reloading the page
    expect(page.get_by_test_id("weather-current")).to_be_visible(timeout=30000)


@pytest.mark.parametrize("m,text", [("error", "Open-Meteo returned an error (HTTP 500)"), ("bad_json", "unexpected format"),
                                    ("rate_limited", "Open-Meteo is limiting requests")])
def test_upstream_failure_shows_error_and_keeps_historical_data(page, m, text):
    mode(m)
    page.goto(f"{BASE}/stations?station=739")
    expect(page.get_by_test_id("weather-error")).to_contain_text(text, timeout=30000)
    expect(page.get_by_test_id("weather-error")).to_contain_text("The historical records on this page are not affected")
    assert "simulated" not in page.get_by_test_id("weather-error").inner_text()   # upstream wording is not passed through
    expect(page.get_by_test_id("station-name")).to_have_text("Anandapur")
    expect(page.get_by_test_id("historical-rate")).to_be_visible()
    expect(page.get_by_test_id("events-table")).to_be_visible()


def test_station_with_missing_coordinates_shows_unavailable(page):
    """No station in the current metadata lacks coordinates, so the backend's own response for one is produced
    (service with that station's coordinates removed) and served in place of the API response."""
    from backend.weather.service import WeatherService
    st = pd.read_csv(ROOT / "backend/research/data/stations.csv", dtype={"gauge_id": str})
    st.loc[st.gauge_id == "739", ["latitude", "longitude"]] = [float("nan"), float("nan")]
    body = WeatherService(stations=st).for_station("739")
    assert body["available"] is False
    page.route("**/api/py/weather/stations/739", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps(body)))
    before = json.load(urllib.request.urlopen(f"{FAKE}/__last", timeout=5))["count"]
    page.goto(f"{BASE}/stations?station=739")
    u = page.get_by_test_id("weather-unavailable")
    expect(u).to_contain_text("Weather not available for this station", timeout=30000)
    expect(u).to_contain_text("no latitude and longitude in the TerraSense station metadata")
    expect(page.get_by_test_id("weather-current")).to_have_count(0)
    expect(page.get_by_test_id("weather-station")).not_to_contain_text("° N")      # no coordinates shown or substituted
    assert json.load(urllib.request.urlopen(f"{FAKE}/__last", timeout=5))["count"] == before
    page.screenshot(path=str(SHOTS / "w04_missing_coordinates.png"), full_page=False)


def test_invalid_station(page):
    for gid, status in (("99999", 404), ("abc", 422)):
        try:
            urllib.request.urlopen(f"{BASE}/api/py/weather/stations/{gid}", timeout=10); code = 200
        except urllib.error.HTTPError as e:
            code, body = e.code, json.load(e)
        assert code == status and "detail" in body and "code" in body and "Traceback" not in json.dumps(body)
    page.goto(f"{BASE}/stations?station=99999")
    expect(page.get_by_test_id("station-error")).to_be_visible(timeout=30000)
    expect(page.get_by_test_id("weather-panel")).to_have_count(0)                  # no weather for a station that does not exist


def test_mobile_weather_panel_fits(browser):
    mode("ok")
    ctx = browser.new_context(viewport={"width": 390, "height": 900}, is_mobile=True)
    pg = ctx.new_page()
    pg.goto(f"{BASE}/stations?station=243")
    expect(pg.get_by_test_id("weather-current")).to_be_visible(timeout=30000)
    assert pg.evaluate("document.documentElement.scrollWidth") <= 392
    pg.get_by_test_id("weather-panel").screenshot(path=str(SHOTS / "w05_mobile.png"))
    ctx.close()
