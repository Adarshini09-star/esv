"""End-to-end browser test of the station explorer (Stage 6 research interface, at /stations since Stage 8) through the
real Next.js -> proxy -> FastAPI flow.
Needs the servers running (see stage6/README.md). Saves screenshots to $TERRASENSE_SCREENSHOTS (default stage6/screenshots).
Run: TERRASENSE_BASE_URL=http://localhost:3000 python -m pytest tests/e2e -v
"""
import os
import pathlib
import re

import pytest
from playwright.sync_api import sync_playwright, expect

BASE = os.environ.get("TERRASENSE_BASE_URL", "http://localhost:3000")
SHOTS = pathlib.Path(os.environ.get("TERRASENSE_SCREENSHOTS", "/tmp/terrasense-e2e-screenshots")); SHOTS.mkdir(parents=True, exist_ok=True)
# Concise on-screen disclaimer (Stage 8 wording). The full config v1.2 statement is asserted on the Model insights page.
DISCLAIMER = ("TerraSense analyses published historical flood records and shows experimental statistical estimates for past events. "
              "It is not an operational flood-warning system and does not provide live flood monitoring, alerts or flood forecasts.")
FULL_DISCLAIMER = ("This application is a historical research and decision-support platform. It is not an operational flood-warning system. "
                   "Model probabilities are experimental statistical estimates based on historical data and do not confirm or forecast an upcoming "
                   "flood. Rainfall timing may overlap the recorded warning-level crossing because exact crossing timestamps are unavailable.")
FORBIDDEN_ON_SCREEN = [r"flood alert", r"warning issued", r"evacuat", r"(?<!or )\b(24|48|72)-hour forecast (is|for|of|shows|available)", r"live rainfall", r"real-time rainfall",
                       r"imminent flood (is|was) detected"]


@pytest.fixture(scope="module")
def page():
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        pg = b.new_page(viewport={"width": 1440, "height": 1000})
        yield pg
        b.close()


def goto(page, q=""):
    page.goto(f"{BASE}/stations{q}")
    expect(page.get_by_test_id("disclaimer")).to_contain_text("not an operational flood-warning system", timeout=15000)


def no_forbidden(page):
    txt = page.inner_text("body")
    for pat in FORBIDDEN_ON_SCREEN:
        assert not re.search(pat, txt, re.I), pat


def shot(page, name):
    page.screenshot(path=str(SHOTS / f"{name}.png"), full_page=True)


def test_home_disclaimer_and_sources(page):
    goto(page)
    assert page.get_by_test_id("disclaimer").inner_text().strip() == DISCLAIMER
    expect(page.get_by_test_id("sources")).to_contain_text("INDOFLOODS")
    # the full limitations live on Model insights (/model), linked from the primary navigation
    assert page.get_by_test_id("limitations").count() == 0
    expect(page.locator('header a[data-nav="model"]')).to_have_text("Model insights")
    expect(page.locator('header a[data-nav="stations"]')).to_have_attribute("aria-current", "page")
    expect(page.get_by_test_id("intro")).to_contain_text("National average")
    # Stage 8: the archived Phase 0 demo is not linked anywhere on the explorer (only from the About page's archive section)
    assert page.locator('a[href*="/demo"], a[href^="/legacy"]').count() == 0
    assert page.get_by_test_id("legacy-demo-section").count() == 0
    expect(page.get_by_test_id("station-map")).to_be_visible()
    no_forbidden(page); shot(page, "01_home")


def test_limitations_page_keeps_full_text(page):
    page.goto(f"{BASE}/research/limitations")                        # old address redirects to Model insights
    page.wait_for_url(re.compile(r"/model#limitations$"))
    lim = page.get_by_test_id("limitations")
    expect(lim).to_contain_text("Frozen logistic-regression research model", timeout=15000)
    for s in ("statistical associations", "conditional on the warning level already having been reached",
              "Trained on 3732 events before 2016: 3595 at river stations and 137 at stations of unconfirmed type",
              "only for river stations with at least 3 earlier events",
              "small and not statistically certain on held-out years", "estimates for those events are in-sample",
              "No alert threshold is applied", "It makes no 24-, 48- or 72-hour forecast",
              "may include rainfall after the warning-level crossing", "not available in real time",
              "matched all saved Stage 3 predictions exactly"):
        expect(lim).to_contain_text(s)
    expect(page.get_by_test_id("eligibility-conditions")).to_contain_text("all 16 frozen model inputs present")
    assert page.get_by_test_id("full-disclaimer").locator("p").first.inner_text().strip() == FULL_DISCLAIMER   # exact v1.2 text
    expect(page.get_by_test_id("full-disclaimer")).to_contain_text("research_presentation_v1.2")
    expect(page.get_by_test_id("sources")).to_contain_text("INDOFLOODS (Kuntla & Saharia 2025")
    expect(page.locator('header a[aria-current="page"]')).to_have_text("Model insights")
    no_forbidden(page); shot(page, "15_limitations_page")
    page.locator('header a[data-nav="stations"]').click()
    expect(page.get_by_test_id("intro")).to_be_visible(timeout=15000)


def test_about_this_estimate(page):
    goto(page, "?station=739&event=739-75")
    expect(page.get_by_test_id("probability-value")).to_have_text("90.4%", timeout=15000)
    body = page.get_by_test_id("about-estimate-body")
    expect(body).to_be_hidden()
    page.get_by_test_id("about-estimate-toggle").focus(); page.keyboard.press("Enter")   # keyboard-operable
    expect(body).to_be_visible()
    for s in ("frozen logistic-regression research model", "statistical associations", "not causes",
              "conditional on the warning level already having been reached", "does not predict whether or when a future flood",
              "not live rainfall or live gauge observations", "in-sample"):
        expect(body).to_contain_text(s)
    assert "threshold" not in page.get_by_test_id("model-probability").inner_text().lower()
    expect(page.get_by_test_id("probability-value")).to_have_text("90.4%")      # presentation only: value unchanged
    page.get_by_test_id("model-probability").screenshot(path=str(SHOTS / "16_about_this_estimate_open.png"))
    page.get_by_test_id("about-estimate-toggle").click(); expect(body).to_be_hidden()
    # ineligible event (reservoir): no probability, reasons shown; the explanation stays available
    goto(page, "?station=243&event=243-1")
    expect(page.get_by_test_id("ineligible-reasons")).to_contain_text("reservoir", timeout=15000)
    assert page.get_by_test_id("probability").count() == 0
    expect(page.get_by_test_id("about-estimate-toggle")).to_be_visible()
    no_forbidden(page)


def test_case1_river_station_and_event(page):
    goto(page)
    page.get_by_test_id("station-search").fill("Anandapur")
    page.locator('[data-station="739"]').click()
    expect(page.get_by_test_id("station-name")).to_have_text("Anandapur")
    expect(page.get_by_test_id("rate-value")).to_have_text("55.1%")
    expect(page.get_by_test_id("rate-basis")).to_contain_text("43 of 78")
    expect(page.get_by_test_id("station-type")).to_have_text("River")
    shot(page, "02_river_station_739")
    page.locator('tr[data-event="739-75"]').click()
    expect(page.get_by_test_id("probability-value")).to_have_text("90.4%")
    expect(page.get_by_test_id("history-at-event")).to_contain_text("earlier completed events")
    expect(page.get_by_test_id("timing-caveat")).to_contain_text("may include rainfall after the warning-level crossing")
    expect(page.get_by_test_id("rain-not-live")).to_have_text("Historical, not live")
    expl = page.get_by_test_id("explanation")
    bars = [x.lower() for x in expl.locator("li").all_inner_texts()]
    assert len(bars) == 4 and not any("zero" in b or "rain_zero" in b for b in bars)    # the uninformative flag is never a factor
    assert "statistical association, not cause" in expl.inner_text()
    assert "threshold" not in page.get_by_test_id("model-probability").inner_text().lower()
    expect(page.get_by_test_id("period-statement")).to_have_text("In-sample: this event was used during model fitting.")
    expect(page.get_by_test_id("conditional-note")).to_contain_text("conditional on the warning level already having been reached")
    expect(page.get_by_test_id("association-note")).to_contain_text("does not identify causes")
    no_forbidden(page)
    page.get_by_test_id("event-panel").scroll_into_view_if_needed(); shot(page, "03_river_event_739-75_probability")


def test_case2_river_fewer_than_three(page):
    goto(page, "?station=345")
    expect(page.get_by_test_id("rate-basis")).to_contain_text("National average")
    expect(page.get_by_test_id("rate-note")).to_contain_text("fewer than 3")
    page.locator('tr[data-event="345-1"]').click()
    expect(page.get_by_test_id("no-probability")).to_be_visible()
    expect(page.get_by_test_id("ineligible-reasons")).to_contain_text("Fewer than 3")
    assert page.get_by_test_id("probability").count() == 0
    shot(page, "04_river_insufficient_history_345")


def test_case4_reservoir(page):
    goto(page, "?station=243")
    expect(page.get_by_test_id("station-type")).to_have_text("Reservoir")
    expect(page.get_by_test_id("rate-value")).to_contain_text("Not applicable")
    expect(page.get_by_test_id("station-classification")).to_contain_text("not equivalent to river flood levels")
    expect(page.get_by_test_id("no-model-for-type")).to_contain_text("reservoir")
    page.locator('tr[data-event="243-1"]').click()
    expect(page.get_by_test_id("ineligible-reasons")).to_contain_text("reservoir")
    assert page.get_by_test_id("probability").count() == 0
    shot(page, "05_reservoir_243")
    goto(page, "?station=916")
    expect(page.get_by_test_id("station-classification")).to_contain_text("changed from Unconfirmed type")
    shot(page, "06_reservoir_reclassified_916")


def test_case5_barrage(page):
    goto(page, "?station=694")
    expect(page.get_by_test_id("station-type")).to_have_text("Barrage / weir")
    expect(page.get_by_test_id("no-model-for-type")).to_contain_text("barrage")
    page.locator('tr[data-event="694-1"]').click()
    assert page.get_by_test_id("probability").count() == 0
    shot(page, "07_barrage_694")


def test_case6_unknown(page):
    goto(page, "?station=1050")
    expect(page.get_by_test_id("station-type")).to_have_text("Unconfirmed type")
    expect(page.get_by_test_id("station-classification")).to_contain_text("unconfirmed")
    expect(page.get_by_test_id("rate-basis")).to_contain_text("Station record")
    expect(page.get_by_test_id("no-model-for-type")).to_contain_text("unknown")
    shot(page, "08_unknown_type_1050")


def test_case8_missing_history(page):
    goto(page, "?station=562")
    expect(page.get_by_test_id("rate-value")).to_contain_text("Not available")
    expect(page.get_by_test_id("rate-note")).to_contain_text("No national average is substituted")
    shot(page, "09_missing_history_562")


def test_case9_model_inputs_unavailable(page):
    goto(page, "?station=472&event=472-15")
    expect(page.get_by_test_id("ineligible-reasons")).to_contain_text("Required model inputs are unavailable")
    rain = page.get_by_test_id("rainfall-context")
    assert rain.locator('[data-missing="true"]').count() == 4          # shown as missing, not 0.0 mm
    assert "0.0 mm" not in rain.inner_text()
    page.get_by_test_id("event-panel").scroll_into_view_if_needed(); shot(page, "10_model_inputs_unavailable_472-15")


def test_case10_invalid_identifier(page):
    page.goto(f"{BASE}/research?station=abc")                          # old address: redirect keeps the query
    expect(page.get_by_test_id("station-error")).to_contain_text("not valid", timeout=15000)
    page.goto(f"{BASE}/research?station=99998")
    expect(page.get_by_test_id("station-error")).to_contain_text("not in the station metadata", timeout=15000)
    assert page.get_by_test_id("rate-value").count() == 0
    shot(page, "11_invalid_identifier")


def test_no_probability_widget_for_any_non_river_station(page):
    import json, urllib.request
    items = json.load(urllib.request.urlopen(f"{BASE}/api/py/research/stations"))["items"]
    for it in [i for i in items if i["station_type"] != "river"]:
        d = json.load(urllib.request.urlopen(f"{BASE}/api/py/research/stations/{it['gauge_id']}"))
        assert d["experimental_model"]["events_with_probability"] == 0
        assert not any(e["probability_available"] for e in d["events"])


def test_held_out_event_statement(page):
    goto(page, "?station=739&event=739-78")
    expect(page.get_by_test_id("period-statement")).to_have_text("Held-out test period: these years were already used once for evaluation.")
    expect(page.get_by_test_id("probability-value")).to_have_text("63.1%")
    expect(page.get_by_test_id("conditional-note")).to_be_visible(); expect(page.get_by_test_id("association-note")).to_be_visible()
    page.get_by_test_id("model-probability").scroll_into_view_if_needed(); page.wait_for_timeout(300)
    page.get_by_test_id("model-probability").screenshot(path=str(SHOTS / "03b_held_out_event_739-78_panel.png"))


def test_research_page_shows_no_legacy_demo_values(page):
    import json, urllib.request
    demo = json.load(urllib.request.urlopen("http://localhost:8000/locations?mode=demo"))["items"]
    for q in ("", "?station=739&event=739-75", "?station=243"):
        goto(page, q); page.wait_for_timeout(500)
        txt = page.inner_text("body")
        for d in demo:
            assert d["name"] not in txt and d["region"] not in txt


def test_legacy_demo_relabelled_with_disclaimer(page):
    page.goto(f"{BASE}/demo")                                         # redirects to the archive route /legacy/demo
    page.wait_for_url(re.compile(r"/legacy/demo$"))
    expect(page.get_by_test_id("legacy-disclaimer")).to_contain_text("Legacy Phase 0 Demo: simulated, not real data.", timeout=15000)
    dis = page.get_by_test_id("legacy-disclaimer").inner_text()
    assert "fictional or simulated" in dis and "not connected to the historical research data" in dis and "not a flood-warning system" in dis
    expect(page.get_by_test_id("legacy-brand").first).to_have_text("Legacy Phase 0 Demo")
    # primary navigation: research first, then the legacy views under their own heading; demo link in "Legacy Demo"
    nav = page.locator('aside[aria-label="Sidebar"]')
    expect(nav.locator('[data-nav-primary="research"]')).to_contain_text("Back to the TerraSense platform")
    expect(nav.get_by_test_id("legacy-nav-heading")).to_have_text("Legacy Phase 0 Demo")
    expect(nav.get_by_test_id("legacy-demo-section")).to_have_text("Legacy Demo")
    expect(nav.locator('[data-nav="alerts"]')).to_contain_text("Simulated Demo Alerts")
    expect(nav.locator('[data-nav="forecasts"]')).to_contain_text("Simulated Scenario Views")
    expect(page.get_by_test_id("summary-warnings")).to_contain_text("Simulated Demo Alerts")
    expect(page.get_by_test_id("summary-warnings")).to_contain_text("Simulated demo value")
    expect(page.get_by_test_id("welcome-subtitle")).to_contain_text("simulated monitoring of fictional sites")
    body = page.inner_text("body")
    for bad in ("Flood early warning", "Active flood warnings", "Flood forecast", "Forecast horizon"):
        assert bad not in body, bad
    expect(page.locator('[aria-label="Simulated Scenario Views"]').first).to_contain_text("24 h view")
    page.wait_for_timeout(1200); shot(page, "12_legacy_phase0_demo_with_disclaimer")
    nav.locator('[data-nav="forecasts"]').click()
    expect(page.locator("h1").first).to_have_text("Simulated Scenario Views")
    nav.locator('[data-nav="alerts"]').click()
    expect(page.locator("h1").first).to_have_text("Simulated Demo Alerts")
    assert page.get_by_test_id("simulated-alert").count() >= 1
    assert page.get_by_test_id("simulated-alert").count() == page.locator("[data-alert-id]").count()
    page.wait_for_timeout(500); shot(page, "12b_legacy_demo_simulated_alerts")
    nav.locator('[data-nav-primary="research"]').click()
    page.wait_for_url(re.compile(r"/$"))                                # back to the public landing page
    expect(page.get_by_role("link", name="Explore platform")).to_have_attribute("href", "/overview")
    page.goto(f"{BASE}/overview")
    expect(page.get_by_test_id("overview-hero")).to_be_visible(timeout=15000)
    expect(page.get_by_test_id("disclaimer")).to_be_visible()


def test_sign_in_page_is_platform_branded_without_legacy_link(page):
    page.goto(f"{BASE}/sign-in")
    expect(page.get_by_test_id("auth-brand")).to_contain_text("Historical Flood Intelligence and Decision-Support Platform", timeout=15000)
    body = page.inner_text("body")
    for bad in ("Flood early warning", "prototype", "Prototype", "Console", "Analyst", "Legacy"):
        assert bad not in body, bad
    assert page.locator('a[href*="/demo"], a[href^="/legacy"]').count() == 0
    expect(page.get_by_role("link", name="Continue without an account")).to_have_attribute("href", "/")


def test_mobile_layout(page):
    page.set_viewport_size({"width": 390, "height": 900})
    goto(page, "?station=739&event=739-75")
    expect(page.get_by_test_id("probability-value")).to_have_text("90.4%")
    assert page.get_by_test_id("station-list").bounding_box()["height"] <= 0.41 * 900   # list scrolls; results stay reachable
    assert page.evaluate("document.documentElement.scrollHeight") < 9000
    shot(page, "13_mobile_739-75")
    page.set_viewport_size({"width": 1440, "height": 1000})
