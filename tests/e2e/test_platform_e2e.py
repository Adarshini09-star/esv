"""Stage 8 browser tests for the platform pages: overview, analytics + comparison, model insights, reports (sign-up, save,
open, export, delete), about/archive, safe sign-in return, dark mode, mobile layouts and automated accessibility (axe-core).

    TERRASENSE_BASE_URL=http://localhost:3000 python -m pytest tests/e2e/test_platform_e2e.py -v

axe-core is read from $TERRASENSE_AXE_JS, node_modules/axe-core or /tmp/axe/node_modules/axe-core (see docs/research/test_report.md).
"""
import json
import os
import pathlib
import re
import urllib.request
import uuid

import pytest
from playwright.sync_api import expect, sync_playwright

BASE = os.environ.get("TERRASENSE_BASE_URL", "http://localhost:3000")
SHOTS = pathlib.Path(os.environ.get("TERRASENSE_SCREENSHOTS", "/tmp/terrasense-e2e-screenshots")); SHOTS.mkdir(parents=True, exist_ok=True)
ROOT = pathlib.Path(__file__).resolve().parents[2]
AXE = next((p for p in [os.environ.get("TERRASENSE_AXE_JS"), ROOT / "node_modules/axe-core/axe.min.js", "/tmp/axe/node_modules/axe-core/axe.min.js"]
            if p and pathlib.Path(p).exists()), None)
FORBIDDEN = [r"flood alert", r"warning issued", r"evacuat", r"(?<!or )\b(24|48|72)-hour forecast (is|for|of|shows|available)", r"live rainfall",
             r"real-time rainfall", r"\bprototype\b", r"Phase 0", r"early[- ]warning system(?! )", r"active (flood )?(alerts|warnings)"]
PRIMARY = ["/", "/overview", "/predict", "/forecast", "/stations", "/stations?station=739&event=739-75", "/stations?station=243", "/analytics", "/model", "/reports", "/about", "/sign-in", "/sign-up", "/legacy"]


def api(path):
    return json.load(urllib.request.urlopen(f"{BASE}/api/py/research/{path}"))


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        yield b
        b.close()


@pytest.fixture()
def page(browser):
    ctx = browser.new_context(viewport={"width": 1440, "height": 1000}, accept_downloads=True)
    pg = ctx.new_page()
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    yield pg
    ctx.close()
    assert not errors, errors                                    # no uncaught client-side exceptions on any page


def no_forbidden(page):
    txt = page.inner_text("body")
    for pat in FORBIDDEN:
        assert not re.search(pat, txt, re.I), pat


def shot(page, name):
    page.wait_for_timeout(600)
    page.screenshot(path=str(SHOTS / f"{name}.png"), full_page=True)


def test_overview_is_public_and_reconciles_with_the_api(page):
    o = api("overview")
    page.goto(f"{BASE}/overview")                                   # "/" is now the public landing page
    expect(page.get_by_test_id("fig-stations")).to_contain_text("155", timeout=20000)
    expect(page.locator("h1")).to_have_text("Historical Flood Intelligence and Decision-Support Platform")
    expect(page.get_by_test_id("product-description")).to_have_text(
        "An interactive platform for analysing historical flood events, station-level severity patterns and rainfall characteristics across India.")
    expect(page.get_by_test_id("fig-events")).to_contain_text("4,548")
    expect(page.get_by_test_id("fig-severe")).to_contain_text("1,424")
    expect(page.get_by_test_id("fig-severe")).to_contain_text("of 4,239 included events")
    expect(page.get_by_test_id("fig-national")).to_contain_text(f"{o['national_average']['rate'] * 100:.1f}%")
    expect(page.get_by_test_id("fig-eligible")).to_contain_text("3,665")
    assert page.get_by_test_id("fig-eligible").get_attribute("data-prov") == "experimental"      # estimates are labelled as such
    assert page.get_by_test_id("fig-national").get_attribute("data-prov") == "derived"
    assert page.locator("[data-map-station]").count() == 155
    expect(page.get_by_test_id("chart-by-month").locator(".recharts-bar-rectangle").first).to_be_visible()
    assert page.locator('a[href*="/demo"], a[href^="/legacy"]').count() == 0                 # archive not linked from the overview
    for key in ("overview", "stations", "analytics", "model", "reports", "about"):
        assert page.locator(f'header a[data-nav="{key}"]').count() == 1
    no_forbidden(page); shot(page, "20_overview")
    page.locator('[data-map-station="739"]').dispatch_event('click')                        # map selects a station (dense clusters overlap)
    page.wait_for_url(re.compile(r"/stations\?station=739$"))
    expect(page.get_by_test_id("rate-value")).to_have_text("55.1%", timeout=15000)


def test_station_explorer_filters_sorting_and_map(page):
    page.goto(f"{BASE}/stations")
    expect(page.get_by_test_id("station-count")).to_have_text("155 of 155 stations", timeout=20000)
    page.get_by_test_id("filter-state").select_option("Odisha")
    n_odisha = sum(1 for i in api("stations")["items"] if i["state"] == "Odisha")
    expect(page.get_by_test_id("station-count")).to_have_text(f"{n_odisha} of 155 stations")
    page.get_by_test_id("filter-state").select_option("all")
    page.get_by_test_id("filter-model").check()
    n_model = sum(1 for i in api("stations")["items"] if i["eligible_events"] > 0)
    expect(page.get_by_test_id("station-count")).to_have_text(f"{n_model} of 155 stations")
    page.get_by_test_id("sort-stations").select_option("rate_desc")
    first = page.locator("[data-station]").first.get_attribute("data-station")
    own = [i for i in api("stations")["items"] if i["eligible_events"] > 0 and i["rate_basis"] == "station"]
    assert first == max(own, key=lambda i: i["historical_rate"])["gauge_id"]
    page.locator(f'[data-station="{first}"]').click()
    expect(page.get_by_test_id("station-name")).to_be_visible(timeout=15000)
    page.get_by_test_id("events-order").select_option("peak_desc")
    peaks = [float(x.replace(" m", "")) for x in page.locator("[data-event] td:nth-child(3)").all_inner_texts() if x.endswith(" m")]
    assert peaks == sorted(peaks, reverse=True)
    shot(page, "21_station_explorer_filters")


def test_event_shows_peak_date_and_published_type(page):
    page.goto(f"{BASE}/stations?station=739&event=739-75")
    obs = page.get_by_test_id("event-observed")
    expect(obs).to_contain_text("Peak date", timeout=20000)
    expect(obs).to_contain_text("Flood type published by INDOFLOODS")
    expect(page.get_by_test_id("probability-value")).to_have_text("90.4%")


def test_analytics_and_compare(page):
    a = api("analytics")
    page.goto(f"{BASE}/analytics")
    expect(page.get_by_test_id("an-duration")).to_be_visible(timeout=20000)
    for t in ("chart-duration", "chart-peak", "chart-season-share", "chart-years", "rainfall-table"):
        expect(page.get_by_test_id(t)).to_be_visible()
    expect(page.get_by_test_id("an-timing-caveat")).to_contain_text("may include rainfall after the warning-level crossing")
    expect(page.get_by_test_id("rainfall-table")).to_contain_text(f"{a['rainfall']['windows']['T3d']['severe_median_mm']:.1f} mm")
    page.get_by_test_id("compare-search").fill("Anandapur"); page.locator('[data-compare-option="739"]').click()
    page.get_by_test_id("compare-search").fill("Mantralayam"); page.locator('[data-compare-option="29"]').click()
    page.get_by_test_id("compare-search").fill("243"); page.locator('[data-compare-option="243"]').click()
    table = page.get_by_test_id("compare-table")
    expect(table).to_contain_text("55.1% (43 of 78)", timeout=15000)
    expect(table).to_contain_text("not applicable (reservoir)")                         # reservoir shown as N/A, never 0%
    assert "compare=739,29,243" in urllib.request.unquote(page.url)                       # shareable comparison link
    no_forbidden(page); shot(page, "22_analytics_compare")


def test_model_insights_cohort_and_limitations(page):
    co = api("model/cohort")
    page.goto(f"{BASE}/model")
    expect(page.get_by_test_id("fig-cohort")).to_contain_text("3,665", timeout=20000)
    expect(page.get_by_test_id("fig-in-sample")).to_contain_text("3,346")
    expect(page.get_by_test_id("fig-held-out")).to_contain_text("319")
    expect(page.get_by_test_id("approved-evaluation")).to_contain_text("PR-AUC 0.543 against 0.487")
    expect(page.get_by_test_id("cohort-scatter").locator(".recharts-scatter").first).to_be_visible()
    page.get_by_test_id("cohort-filter-held_out").click()
    expect(page.get_by_test_id("cohort-table")).to_contain_text("319 events")
    row = page.locator("[data-cohort-event]").first
    eid = row.get_attribute("data-cohort-event")
    exp = next(r for r in co["events"] if r["event_id"] == eid)
    expect(row).to_contain_text(f"{exp['probability'] * 100:.1f}%")
    expect(row).to_contain_text("Held-out")
    expect(page.get_by_test_id("limitations")).to_contain_text("It makes no 24-, 48- or 72-hour forecast")
    expect(page.get_by_test_id("full-disclaimer")).to_contain_text("historical research and decision-support platform")
    no_forbidden(page); shot(page, "23_model_insights")
    row.locator("a").click()
    expect(page.get_by_test_id("probability-value")).to_have_text(f"{exp['probability'] * 100:.1f}%", timeout=20000)
    expect(page.get_by_test_id("period-statement")).to_contain_text("Held-out")


def test_about_page_versions_and_labelled_archive(page):
    meta = api("meta")
    page.goto(f"{BASE}/about")
    expect(page.get_by_test_id("about-versions")).to_contain_text(meta["data_files"]["model/lr_setC_frozen.joblib"]["sha256"], timeout=20000)
    expect(page.get_by_test_id("about-versions")).to_contain_text("research_presentation_v1.2")
    expect(page.get_by_test_id("about-archive")).to_contain_text("fictional sites and simulated values")
    shot(page, "24_about")
    page.get_by_test_id("archive-link").click()
    expect(page.get_by_test_id("archive-notice")).to_contain_text("Fictional sites and simulated values")
    shot(page, "25_archive_index")


def test_reports_require_sign_in_then_save_open_export_delete(page):
    page.goto(f"{BASE}/reports")
    expect(page.get_by_test_id("reports-signin")).to_be_visible(timeout=20000)
    # signed out on a station: the save control offers sign-in and returns here afterwards
    page.goto(f"{BASE}/stations?station=739&event=739-75")
    link = page.get_by_test_id("save-station-signin")
    expect(link).to_have_attribute("href", re.compile(r"^/sign-in\?next=%2Fstations%3Fstation%3D739"), timeout=20000)
    page.goto(f"{BASE}/sign-up?next=%2Fstations%3Fstation%3D739%26event%3D739-75")
    page.fill("#auth-name", "Judge Test"); page.fill("#auth-email", f"e2e-{uuid.uuid4().hex[:10]}@example.test"); page.fill("#auth-password", "Test-password-123")
    page.get_by_role("button", name="Create account").click()
    page.wait_for_url(re.compile(r"/stations\?station=739&event=739-75$"), timeout=20000)
    expect(page.get_by_test_id("account-signed-in")).to_be_visible(timeout=15000)
    page.get_by_test_id("save-station").click()
    expect(page.get_by_test_id("save-station-done")).to_be_visible(timeout=15000)
    page.get_by_test_id("save-event").click()
    expect(page.get_by_test_id("save-event-done")).to_be_visible(timeout=15000)
    page.goto(f"{BASE}/reports")
    expect(page.locator("[data-report]")).to_have_count(2, timeout=15000)
    shot(page, "26_reports_list")
    page.get_by_role("link", name=re.compile(r"Event report: event 739-75")).click()
    expect(page.get_by_test_id("report-title")).to_have_text("Event report: event 739-75 at Anandapur", timeout=15000)
    expect(page.get_by_test_id("report-model")).to_contain_text("90.4%")
    expect(page.get_by_test_id("report-versions")).to_contain_text("research_presentation_v1.2")
    shot(page, "27_report_detail_event")
    with page.expect_download() as dl:
        page.get_by_test_id("report-json").click()
    data = json.loads(pathlib.Path(dl.value.path()).read_text())
    assert abs(data["snapshot"]["experimental_model"]["probability"]["value"] - 0.904043) < 1e-6
    assert data["dataVersions"]["model_sha256"].startswith("89222322198152f6")
    with page.expect_download() as dl2:
        page.get_by_test_id("report-csv").click()
    assert "event_id" in pathlib.Path(dl2.value.path()).read_text().splitlines()[0]
    page.goto(f"{BASE}/reports")
    page.on("dialog", lambda d: d.accept())
    page.locator("[data-report] button", has_text="Delete").first.click()
    expect(page.locator("[data-report]")).to_have_count(1, timeout=15000)
    page.get_by_test_id("account-sign-out").click()
    page.wait_for_url(re.compile(rf"{re.escape(BASE)}/$"))                # lands on the public landing page
    page.goto(f"{BASE}/overview")
    expect(page.get_by_test_id("account-sign-in")).to_be_visible(timeout=15000)


def test_sign_in_next_cannot_redirect_off_site(page):
    for bad in ("//evil.example/x", "https://evil.example", "/\\evil.example", "javascript:alert(1)"):
        page.goto(f"{BASE}/sign-in?next={urllib.request.quote(bad, safe='')}")
        expect(page.get_by_role("link", name="Create an account")).to_have_attribute("href", "/sign-up?next=%2Freports", timeout=15000)


def test_dark_mode_switch_and_persistence(page):
    page.goto(f"{BASE}/overview")
    expect(page.get_by_test_id("fig-stations")).to_be_visible(timeout=20000)
    assert page.evaluate("document.documentElement.classList.contains('dark')") is False
    page.get_by_test_id("theme-switch").click()
    assert page.evaluate("document.documentElement.classList.contains('dark')") is True
    page.goto(f"{BASE}/model")
    assert page.evaluate("document.documentElement.classList.contains('dark')") is True      # remembered across pages
    expect(page.get_by_test_id("fig-cohort")).to_be_visible(timeout=20000)
    shot(page, "28_model_dark")
    page.goto(f"{BASE}/overview"); expect(page.get_by_test_id("fig-stations")).to_be_visible(timeout=20000); shot(page, "29_overview_dark")
    page.get_by_test_id("theme-switch").click()
    assert page.evaluate("document.documentElement.classList.contains('dark')") is False


@pytest.mark.parametrize("path,name,ready", [("/overview", "30_mobile_overview", "fig-stations"), ("/analytics", "31_mobile_analytics", "an-duration"),
                                             ("/model", "32_mobile_model", "fig-cohort"), ("/stations?station=739&event=739-75", "33_mobile_station_event", "probability-value")])
def test_mobile_layouts_have_no_horizontal_overflow(browser, path, name, ready):
    ctx = browser.new_context(viewport={"width": 390, "height": 900}, is_mobile=True)
    pg = ctx.new_page()
    pg.goto(f"{BASE}{path}")
    expect(pg.get_by_test_id(ready)).to_be_visible(timeout=20000)
    pg.wait_for_timeout(800)
    assert pg.evaluate("document.documentElement.scrollWidth") <= 392, pg.evaluate("document.documentElement.scrollWidth")
    expect(pg.locator('header a[data-nav="reports"]')).to_be_attached()
    pg.screenshot(path=str(SHOTS / f"{name}.png"), full_page=True)
    ctx.close()


@pytest.mark.skipif(AXE is None, reason="axe-core not found (set TERRASENSE_AXE_JS or npm i axe-core)")
@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("width", [1440, 390])
def test_accessibility_wcag_aa_on_primary_pages(browser, scheme, width):
    axe = pathlib.Path(AXE).read_text()
    ctx = browser.new_context(viewport={"width": width, "height": 900}, color_scheme=scheme)
    pg = ctx.new_page()
    found = {}
    for path in PRIMARY:
        pg.goto(f"{BASE}{path}")
        pg.wait_for_load_state("networkidle"); pg.wait_for_timeout(1500)
        pg.add_script_tag(content=axe)
        v = pg.evaluate("async()=>{const r=await axe.run(document,{runOnly:['wcag2a','wcag2aa','wcag21aa']});"
                        "return r.violations.map(v=>[v.id,v.nodes.length,v.nodes.slice(0,2).map(n=>n.target.join(' '))])}")
        if v:
            found[path] = v
    ctx.close()
    assert not found, found
