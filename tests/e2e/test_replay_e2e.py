"""Browser tests: flood replay. Needs Playwright, Chrome and the running app (TERRASENSE_BASE_URL, TERRASENSE_CHROME)."""
import os

import pytest
from playwright.sync_api import expect, sync_playwright

BASE = os.environ.get("TERRASENSE_BASE_URL", "http://localhost:3000")


@pytest.fixture(scope="module")
def page():
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=os.environ.get("TERRASENSE_CHROME", "/usr/bin/google-chrome"), args=["--no-sandbox"])
        pg = b.new_page(viewport={"width": 1440, "height": 1000})
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        yield pg
        b.close()
        assert not errors, errors


def _in_step(page):
    level = page.get_by_test_id("river-scene").get_attribute("data-level")
    expect(page.get_by_test_id("replay-current")).to_contain_text(f"{float(level):.2f} m")


def test_every_control_keeps_the_picture_and_the_reading_together(page):
    page.goto(f"{BASE}/replay?event=739-75")
    expect(page.get_by_test_id("replay-slider")).to_have_value("0", timeout=30000)
    _in_step(page)
    page.get_by_test_id("replay-next").click(); expect(page.get_by_test_id("replay-slider")).to_have_value("1"); _in_step(page)
    page.get_by_test_id("replay-slider").fill("120"); _in_step(page)
    page.get_by_test_id("replay-play").click(); page.wait_for_timeout(900); page.get_by_test_id("replay-play").click(); _in_step(page)
    page.get_by_test_id("replay-restart").click(); expect(page.get_by_test_id("replay-slider")).to_have_value("0")
    expect(page.get_by_test_id("replay-disclaimer")).to_contain_text("not a flood simulation")


def test_event_without_readings_says_so_and_draws_no_river(page):
    page.goto(f"{BASE}/replay?event=1010-2")
    expect(page.get_by_test_id("replay-no-readings")).to_contain_text("no river-level readings", timeout=30000)
    expect(page.get_by_test_id("river-scene")).to_have_count(0)
    expect(page.get_by_test_id("replay-rain-chart")).to_be_visible()
