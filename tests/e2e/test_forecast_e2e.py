"""Browser tests: 24-hour river-level prediction page (/forecast).

    TERRASENSE_BASE_URL=http://localhost:3000 TERRASENSE_CHROME=<chrome.exe> python -m pytest tests/e2e/test_forecast_e2e.py -v
"""
import os
import re

import pytest
from playwright.sync_api import expect, sync_playwright

BASE = os.environ.get("TERRASENSE_BASE_URL", "http://localhost:3000")
LEGACY_CALLS = ("/api/py/risk", "/api/py/alerts", "/api/py/ml/metrics", "/api/py/locations")


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=os.environ.get("TERRASENSE_CHROME", "/usr/bin/google-chrome"), args=["--no-sandbox"])
        yield b
        b.close()


@pytest.fixture()
def page(browser):
    ctx = browser.new_context(viewport={"width": 1440, "height": 1000})
    pg = ctx.new_page()
    errors, calls = [], []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.on("request", lambda r: calls.append(r.url))
    pg.calls = calls
    yield pg
    ctx.close()
    assert not errors, errors


def open_gauge(page, name="Anandapur", gauge="739", date=None):
    page.goto(f"{BASE}/forecast")
    page.get_by_test_id("forecast-search").fill(name)
    page.get_by_test_id("forecast-gauge").select_option(gauge)
    if date:
        page.get_by_test_id("forecast-date").fill(date)
    expect(page.locator('[data-testid="forecast-level-result"], [data-testid="forecast-level-reason"]').first).to_be_visible(timeout=60000)


def test_page_shows_the_experimental_model_and_no_development_status(page):
    page.goto(f"{BASE}/forecast")
    expect(page.get_by_role("heading", level=1)).to_contain_text("Flood Forecasting Research")
    expect(page.get_by_test_id("experimental-tag").first).to_be_visible(timeout=30000)
    body = page.locator("main").inner_text()
    for internal in ("training not approved", "team review", "Not trained", "Flood occurrence", "48 h"):
        assert internal not in body, internal
    expect(page.get_by_test_id("level-summary")).to_contain_text("Stations improved")
    expect(page.get_by_test_id("level-summary").get_by_test_id("experimental-tag")).to_be_visible()


def test_prediction_sits_beside_baselines_and_the_recorded_level(page):
    open_gauge(page, date="2019-08-06")
    res = page.get_by_test_id("forecast-level-result")
    expect(res).to_contain_text("Persistence (no change)")
    expect(res).to_contain_text("Level actually recorded (observed)")
    expect(res).to_contain_text("held-out test years")
    expect(page.get_by_test_id("forecast-issue-time")).to_have_text("2019-08-06 08:00 IST (+05:30)")
    assert not [u for u in page.calls if any(c in u for c in LEGACY_CALLS)]


def test_dates_without_a_reading_give_a_reason_not_a_number(page):
    open_gauge(page, date="2025-08-05")
    reason = page.get_by_test_id("forecast-level-reason")
    expect(reason).to_have_attribute("data-code", "rainfall_unavailable")
    assert not re.search(r"\d+\.\d{2} m", page.get_by_test_id("forecast-level-prediction").inner_text())


def test_inputs_use_d_minus_2_rainfall(page):
    open_gauge(page, date="2014-08-05")
    rain = page.get_by_test_id("forecast-inputs-table").locator("tbody tr", has_text="rain_10d_mm")
    expect(rain).to_contain_text("2014-08-03")


def test_datum_suspect_station_is_marked(page):
    open_gauge(page, "Yelli", "679")
    expect(page.get_by_test_id("forecast-datum")).to_contain_text("Datum-suspect gauge")


def test_navigation(page):
    page.goto(f"{BASE}/forecast")
    nav = page.locator("header nav").first
    expect(nav.locator('a[data-nav="predict"]')).to_have_text("Historical event estimator (V2)")
    expect(nav.locator('a[data-nav="forecast"]')).to_have_attribute("aria-current", "page")


# ---------------------------------------------------------------- Flood Risk Assessment (above the prediction card)
def assessment(page):
    s = page.get_by_test_id("flood-risk-assessment")
    expect(s).not_to_contain_text("Waiting for the prediction", timeout=60000)
    expect(s.get_by_test_id("assessment-disclaimer")).to_have_text(
        "Experimental model assessment based on historical data. This is not a confirmed flood event or an operational flood warning.")
    return s


def test_assessment_sits_immediately_above_the_prediction_card(page):
    open_gauge(page, date="2017-07-25")
    order = page.evaluate("""() => [...document.querySelectorAll('main section[data-testid]')].map(s => s.dataset.testid)""")
    assert order.index("flood-risk-assessment") + 1 == order.index("forecast-level")


@pytest.mark.parametrize("gauge,date,category,statement", [
    ("739", "2017-07-25", "above_warning",
     "Potential flood condition — the predicted river level is 0.47 m above the warning threshold and 0.45 m below the danger threshold."),
    ("739", "2017-07-24", "below_warning", "No warning-level exceedance indicated by this prediction."),
    ("739", "2020-08-27", "above_danger", "Potential severe flood condition — the predicted river level is"),
])
def test_assessment_categories(page, gauge, date, category, statement):
    open_gauge(page, gauge=gauge, date=date)
    s = assessment(page)
    expect(s.get_by_test_id("assessment-predicted")).to_have_attribute("data-category", category)
    expect(s.get_by_test_id("assessment-statement")).to_contain_text(statement)
    expect(s.get_by_test_id("assessment-warning")).to_contain_text("37.44 m")
    expect(s.get_by_test_id("assessment-danger")).to_contain_text("38.36 m")
    assert "%" not in s.inner_text()


def test_observed_condition_is_reported_separately(page):
    open_gauge(page, date="2017-07-25")
    obs = assessment(page).get_by_test_id("assessment-observed")
    expect(obs).to_contain_text("38.80 m")
    expect(obs).to_have_attribute("data-category", "above_danger")
    expect(obs.get_by_test_id("assessment-observed-statement")).to_contain_text("0.44 m above the danger threshold")


def test_missing_values_give_no_assessment(page):
    open_gauge(page, date="2015-01-01")                                         # no 08:00 reading: no prediction
    expect(assessment(page).get_by_test_id("assessment-none")).to_be_visible()
    open_gauge(page, name="Gopalkheda", gauge="562", date="2015-08-05")         # above warning, no danger level published
    s = assessment(page)
    expect(s.get_by_test_id("assessment-predicted")).to_have_attribute("data-category", "none")
    expect(s.get_by_test_id("assessment-danger")).to_contain_text("not available")
    open_gauge(page, name="Yelli", gauge="679")                                 # datum unresolved: no comparable warning level
    s = assessment(page)
    expect(s.get_by_test_id("assessment-predicted")).to_have_attribute("data-category", "none")
    expect(s.get_by_test_id("assessment-reason")).to_contain_text("No warning level")
