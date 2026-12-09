"""Browser tests for the Exceedance estimator (/predict): frontend -> /api/py proxy -> FastAPI /v2 -> V2 model.

    TERRASENSE_BASE_URL=http://localhost:3000 python -m pytest tests/e2e/test_v2_predict_e2e.py -v
"""
import json
import os
import pathlib
import re
import urllib.request

import pytest
from playwright.sync_api import expect, sync_playwright

BASE = os.environ.get("TERRASENSE_BASE_URL", "http://localhost:3000")
SHOTS = pathlib.Path(os.environ.get("TERRASENSE_SCREENSHOTS", "/tmp/terrasense-e2e-screenshots")); SHOTS.mkdir(parents=True, exist_ok=True)
# affirmative claims of live inputs or warnings (negations such as "Not live data" are expected and allowed)
FORBIDDEN = [r"flood alert", r"live rainfall", r"real-time", r"\blive (feed|readings?|measurements?|gauge data|river levels?)\b", r"warning issued", r"evacuat"]


def api_post(body):
    req = urllib.request.Request(f"{BASE}/api/py/v2/predict", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req))


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        yield b
        b.close()


@pytest.fixture()
def page(browser):
    ctx = browser.new_context(viewport={"width": 1440, "height": 1000})
    pg = ctx.new_page()
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    yield pg
    ctx.close()
    assert not errors, errors


def pick_station(page, gauge="739", name="Anandapur"):
    page.goto(f"{BASE}/predict")
    expect(page.get_by_test_id("v2-model-card")).to_be_visible(timeout=20000)
    page.get_by_test_id("v2-search").fill(name)
    page.get_by_test_id("v2-gauge").select_option(gauge)
    expect(page.get_by_test_id("v2-station-info")).to_contain_text("Warning / danger level")


def test_model_card_shows_reported_and_honest_metrics(page):
    page.goto(f"{BASE}/predict")
    expect(page.get_by_test_id("v2-r2-all")).to_contain_text("R² 0.54", timeout=20000)
    expect(page.get_by_test_id("v2-r2-all")).to_contain_text("MAE 4.10 m on 597 events")
    expect(page.get_by_test_id("v2-r2-consistent")).to_contain_text("R² -7.06")
    expect(page.get_by_test_id("v2-baseline")).to_contain_text("1.46 vs 1.12 m")
    expect(page.get_by_test_id("v2-r2-unseen")).to_contain_text("R² -0.10")
    expect(page.locator('header a[data-nav="predict"]')).to_have_attribute("aria-current", "page")


def test_historical_event_replay_matches_api(page):
    exp = api_post({"mode": "historical_event", "event_id": "739-75"})
    pick_station(page)
    page.get_by_test_id("v2-event").select_option("739-75")
    page.get_by_test_id("v2-run").click()
    expect(page.get_by_test_id("v2-estimate-value")).to_have_text(f"{exp['prediction']['exceedance_m']:.2f} m", timeout=20000)
    expect(page.get_by_test_id("v2-observed")).to_contain_text("3.48 m")
    expect(page.get_by_test_id("v2-input-source")).to_contain_text("INDOFLOODS historical record")
    assert page.get_by_test_id("v2-estimate").get_attribute("data-prov") == "experimental"
    expect(page.get_by_test_id("v2-result")).to_contain_text("Not live data")
    for pat in FORBIDDEN:
        assert not re.search(pat, page.inner_text("main"), re.I), pat
    page.screenshot(path=str(SHOTS / "v2_01_historical_replay.png"), full_page=True)


def test_manual_scenario_is_labelled_and_matches_api(page):
    rain = {f"T{i}d": 12.0 * i for i in range(1, 11)}
    exp = api_post({"mode": "scenario", "gauge_id": "739", "start_date": "2005-08-10", "rainfall_mm": rain})
    pick_station(page)
    page.get_by_test_id("v2-mode-scenario").click()
    expect(page.get_by_test_id("v2-manual-label")).to_contain_text("not measurements and not live data")
    expect(page.get_by_test_id("v2-run")).to_be_disabled()                       # nothing is filled in for the user
    expect(page.get_by_test_id("v2-form-errors")).to_contain_text("Enter all ten rainfall windows")
    for t, v in rain.items():
        page.get_by_test_id(f"v2-{t}").fill(str(int(v)))
    page.get_by_test_id("v2-run").click()
    expect(page.get_by_test_id("v2-estimate-value")).to_have_text(f"{exp['prediction']['exceedance_m']:.2f} m", timeout=20000)
    expect(page.get_by_test_id("v2-input-source")).to_contain_text("Manually entered scenario (not live data")
    expect(page.get_by_test_id("v2-implied-peak")).to_contain_text(f"{exp['prediction']['implied_peak_level_m']:.2f} m")
    page.screenshot(path=str(SHOTS / "v2_02_manual_scenario.png"), full_page=True)


def test_invalid_scenario_inputs_are_blocked_in_the_form(page):
    pick_station(page)
    page.get_by_test_id("v2-mode-scenario").click()
    for i in range(1, 11):
        page.get_by_test_id(f"v2-T{i}d").fill(str(10 * i))
    page.get_by_test_id("v2-T5d").fill("-3")
    expect(page.get_by_test_id("v2-form-errors")).to_contain_text("zero or more")
    page.get_by_test_id("v2-T5d").fill("5")
    expect(page.get_by_test_id("v2-form-errors")).to_contain_text("cumulative")
    expect(page.get_by_test_id("v2-run")).to_be_disabled()


def test_backend_validation_error_is_shown(page):
    """The form allows a far-future-but-valid date; the backend rejects an out-of-range year with a clear message."""
    pick_station(page)
    page.get_by_test_id("v2-mode-scenario").click()
    for i in range(1, 11):
        page.get_by_test_id(f"v2-T{i}d").fill(str(10 * i))
    page.get_by_test_id("v2-date").fill("1850-01-01")
    page.get_by_test_id("v2-run").click()
    expect(page.get_by_test_id("v2-error")).to_contain_text("between 1900 and 2100", timeout=20000)


def test_datum_caution_station_warns(page):
    pick_station(page, "679", "Yelli")
    expect(page.get_by_test_id("v2-station-info")).to_contain_text("Datum caution")
    page.get_by_test_id("v2-event").select_option(index=1)
    page.get_by_test_id("v2-run").click()
    expect(page.get_by_test_id("v2-warnings")).to_contain_text("not physically meaningful", timeout=20000)


def test_mobile_layout(browser):
    ctx = browser.new_context(viewport={"width": 390, "height": 900}, is_mobile=True)
    pg = ctx.new_page()
    pg.goto(f"{BASE}/predict")
    expect(pg.get_by_test_id("v2-model-card")).to_be_visible(timeout=20000)
    assert pg.evaluate("document.documentElement.scrollWidth") <= 392
    pg.screenshot(path=str(SHOTS / "v2_03_mobile.png"), full_page=True)
    ctx.close()
