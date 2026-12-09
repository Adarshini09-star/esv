"""
End-to-end interaction checks of the redesigned dashboard (real backend + Postgres).
Usage: python3 ui_interactions.py <screenshot_dir>
Prints a JSON report; exits non-zero if any check fails.
"""
import json, re, sys, uuid
import httpx
from playwright.sync_api import sync_playwright, expect

BASE = "http://localhost:3000"
OUT = sys.argv[1]
results, errors, bad = {}, [], []


def check(name, cond, detail=""):
    results[name] = {"pass": bool(cond), "detail": detail}


def signup_cookies():
    email = f"ui-{uuid.uuid4().hex[:8]}@example.test"
    r = httpx.post(f"{BASE}/api/auth/sign-up/email", headers={"Origin": BASE},
                   json={"email": email, "password": "Test-password-123", "name": "Asha Rao"})
    r.raise_for_status()
    out = []
    for sc in r.headers.get_list("set-cookie"):
        n, v = sc.split(";", 1)[0].split("=", 1)
        out.append({"name": n, "value": v, "domain": "localhost", "path": "/", "httpOnly": True, "secure": False, "sameSite": "Lax"})
    return out


with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])

    # ---------------- signed out, demo
    ctx = b.new_context(viewport={"width": 1440, "height": 950})
    pg = ctx.new_page()
    pg.on("response", lambda r: bad.append((r.status, r.url.replace(BASE, ""))) if r.status >= 400 else None)
    pg.on("console", lambda m: errors.append(m.text[:200]) if m.type == "error" and "Failed to load resource" not in m.text else None)
    pg.on("pageerror", lambda e: errors.append(f"pageerror {e}"))
    pg.goto(f"{BASE}/demo")
    pg.wait_for_selector("text=Riverbend District river gauge")
    check("greeting_uses_officer_title", "Disaster Monitoring Officer" in pg.inner_text("h1"), pg.inner_text("h1"))
    check("demo_banner_present", pg.locator("[data-testid=demo-banner]").count() == 1)
    s = {k: pg.inner_text(f"[data-testid=summary-{k}]") for k in ("warnings", "reporting", "approaching", "forecasts")}
    api_sum = httpx.get(f"{BASE}/api/py/locations?mode=demo").json()["summary"]
    first_num = lambda t: re.search(r"\n\s*(\d+)", t).group(1)
    check("summary_matches_api", first_num(s["warnings"]) == str(api_sum["active_flood_warnings"])
          and f"{api_sum['stations_reporting']}" in s["reporting"] and str(api_sum["stations_approaching_warning"]) in s["approaching"]
          and "None available" in s["forecasts"], json.dumps(s))

    # station picker changes the river panel
    pg.select_option("[data-testid=station-picker]", "harbor-coast")
    pg.wait_for_selector("text=Harbor Coastline river gauge")
    panel = pg.locator("section[aria-label='River monitoring']").inner_text()
    check("station_switch_updates_panel", "3.6" in panel and "Warning level crossed" in panel and "+0.10 m" in panel)
    pg.screenshot(path=f"{OUT}/01_overview_harbor.png", full_page=True)
    pg.select_option("[data-testid=station-picker]", "riverbend")
    pg.wait_for_selector("text=Riverbend District river gauge")

    # history range switch re-fetches (7-day series has 7 points: check tooltip-free by axis labels)
    pg.locator("section[aria-label='River monitoring'] [role=radio]", has_text="7 days").click()
    pg.wait_for_timeout(800)
    xt = pg.locator("[data-testid=stage-chart] .recharts-xAxis .recharts-cartesian-axis-tick").count()
    check("history_range_switch", xt == 7, f"{xt} x ticks")

    # chart tooltip
    pg.locator("[data-testid=stage-chart]").first.scroll_into_view_if_needed()
    box = pg.locator("[data-testid=stage-chart] .recharts-surface").first.bounding_box()
    for frac in (0.4, 0.5):
        pg.mouse.move(box["x"] + box["width"] * frac, box["y"] + box["height"] * 0.6, steps=4)
        pg.wait_for_timeout(250)
    tip = pg.locator(".recharts-tooltip-wrapper").first.inner_text()
    check("chart_tooltip", "River stage" in tip and " m" in tip, tip)

    # horizon switch
    pg.locator("section[aria-label='Flood forecast'] [role=radio]", has_text="48 h").click()
    hs = pg.locator("section[aria-label='Flood forecast'] [data-testid=horizon-state]")
    check("horizon_switch_honest", "No 48-hour forecast" in hs.inner_text() and hs.get_attribute("data-available") == "false")
    pg.screenshot(path=f"{OUT}/02_overview.png", full_page=True)

    # navigation via sidebar updates URL; back button works
    pg.click("[data-nav=stations]")
    pg.wait_for_selector("[data-testid=stations-table]")
    check("nav_updates_url", "view=stations" in pg.url, pg.url)
    pg.fill("[data-testid=station-search]", "east")
    rows = pg.locator("[data-testid=stations-table] tbody tr").count()
    pg.fill("[data-testid=station-search]", "")
    pg.select_option("[data-testid=status-filter]", "warning")
    rows_w = pg.locator("[data-testid=stations-table] tbody tr").count()
    pg.select_option("[data-testid=status-filter]", "all")
    pg.select_option("[data-testid=region-filter]", "Upper Catchment")
    rows_r = pg.locator("[data-testid=stations-table] tbody tr").count()
    pg.select_option("[data-testid=region-filter]", "all")
    check("station_search_and_filters", rows == 1 and rows_w == 1 and rows_r == 1, f"search={rows} warning={rows_w} region={rows_r}")
    pg.click("[data-testid=stations-table] tbody tr[data-station=east-valley]")
    check("station_detail_selection", "East Valley" in pg.inner_text("[data-testid=station-detail]"))
    pg.screenshot(path=f"{OUT}/03_stations.png", full_page=True)
    pg.go_back()
    pg.wait_for_timeout(500)
    check("back_button_returns_to_overview", "view=" not in pg.url and pg.locator("text=Good").count() > 0, pg.url)

    # scenario: slider + numeric input call the backend
    pg.goto(f"{BASE}/demo?view=scenario")
    pg.wait_for_selector("[data-testid=scenario-result]")
    pg.select_option("[data-testid=station-picker]", "riverbend")
    pg.wait_for_timeout(800)
    stage_input = pg.get_by_label("River stage (m)")
    stage_input.fill("5.7"); stage_input.press("Enter")
    pg.wait_for_timeout(1200)
    res = pg.inner_text("[data-testid=scenario-result]")
    changed = pg.inner_text("[data-testid=changed-inputs]")
    api = httpx.post(f"{BASE}/api/py/risk/riverbend/what-if?mode=demo", json={"rainfall_24h_mm": 44.5, "rainfall_72h_mm": 92.0, "river_gauge_m": 5.7, "soil_saturation_pct": 84}).json()
    check("scenario_numeric_input_uses_backend", "Danger level crossed" in res and f"{api['scenario']['flood_ml_probability']*100:.1f}%" in res and "River stage: 4.15 → 5.70 m" in changed, changed)
    check("scenario_labelled_simulated", pg.locator("[data-source-tag=scenario]").count() >= 2)
    # slider via keyboard
    slider = pg.locator("input[type=range]").first
    slider.focus(); [slider.press("ArrowRight") for _ in range(4)]
    pg.wait_for_timeout(900)
    check("scenario_slider_updates", "Rainfall, last 24 h: 44.5 → 46.5 mm" in pg.inner_text("[data-testid=changed-inputs]"), pg.inner_text("[data-testid=changed-inputs]"))
    pg.screenshot(path=f"{OUT}/04_scenario.png", full_page=True)
    pg.get_by_role("button", name="Reset scenario").click()
    pg.wait_for_timeout(900)
    check("scenario_reset", "No inputs changed" in pg.inner_text("main"))

    # alerts filters
    pg.goto(f"{BASE}/demo?view=alerts")
    pg.wait_for_selector("[data-alert-id]")
    total = pg.locator("[data-alert-id]").count()
    pg.click("[data-severity-filter=Informational]")
    after = pg.locator("[data-alert-id]").count()
    pg.select_option("[data-testid=alert-station-filter]", "harbor-coast")
    harbor = pg.locator("[data-alert-id]").count()
    check("alert_filters", after < total and harbor == 1, f"total={total} without_info={after} harbor={harbor}")
    check("ack_requires_sign_in", pg.locator("text=to record an acknowledgement").count() >= 1)

    # sidebar collapse persists
    pg.goto(f"{BASE}/demo")
    pg.get_by_role("button", name="Collapse sidebar").click()
    pg.reload(); pg.wait_for_timeout(1200)
    collapsed = pg.get_by_role("button", name="Expand sidebar").count() == 1
    pg.screenshot(path=f"{OUT}/05_collapsed_sidebar.png")
    pg.get_by_role("button", name="Expand sidebar").click()
    check("sidebar_collapse_persists", collapsed)

    # settings: theme + default station persist
    pg.goto(f"{BASE}/demo?view=settings")
    pg.wait_for_selector("[data-testid=default-station]")
    pg.select_option("[data-testid=default-station]", "north-basin")
    pg.get_by_role("radio", name="Dark").click()
    pg.goto(f"{BASE}/demo")
    pg.wait_for_selector("text=North Basin river gauge")
    dark = pg.evaluate("document.documentElement.classList.contains('dark')")
    pg.wait_for_timeout(1500)
    pg.screenshot(path=f"{OUT}/06_overview_dark.png", full_page=True)
    check("settings_persist_theme_and_default_station", dark)
    pg.goto(f"{BASE}/demo?view=settings"); pg.wait_for_selector("[data-testid=default-station]")
    pg.select_option("[data-testid=default-station]", ""); pg.get_by_role("radio", name="Light").click()
    ctx.close()

    # ---------------- signed in
    ctx2 = b.new_context(viewport={"width": 1440, "height": 950}, accept_downloads=True)
    ctx2.add_cookies(signup_cookies())
    p2 = ctx2.new_page()
    p2.on("response", lambda r: bad.append((r.status, r.url.replace(BASE, ""))) if r.status >= 400 else None)
    p2.on("console", lambda m: errors.append(m.text[:200]) if m.type == "error" and "Failed to load resource" not in m.text else None)
    p2.goto(f"{BASE}/")
    p2.wait_for_selector("[data-testid=data-unavailable]")
    check("operational_view_shows_unavailable", p2.get_attribute("[data-testid=data-unavailable]", "data-code") == "operational_data_unavailable"
          and p2.locator("[data-testid=demo-banner]").count() == 0 and p2.locator("[data-source-tag=demo]").count() == 0)
    check("greeting_uses_user_name", "Asha Rao" in p2.inner_text("h1"))
    p2.screenshot(path=f"{OUT}/07_operational.png", full_page=True)

    p2.goto(f"{BASE}/demo?view=alerts")
    p2.wait_for_selector("[data-alert-id]")
    first = p2.locator("[data-alert-id]").first
    aid = first.get_attribute("data-alert-id")
    first.get_by_role("button", name="Acknowledge").click()
    first.locator("input").fill("Gauge reader informed")
    first.get_by_role("button", name="Record acknowledgement").click()
    p2.wait_for_selector("[data-testid=acknowledged]")
    p2.reload(); p2.wait_for_selector("[data-alert-id]")
    ack_after_reload = p2.locator(f"[data-alert-id='{aid}'] [data-testid=acknowledged]").inner_text()
    check("acknowledge_persists", "Gauge reader informed" in ack_after_reload, ack_after_reload)
    check("ack_log_lists_it", "Gauge reader informed" in p2.inner_text("[data-testid=ack-log]"))
    p2.fill("[data-testid=ack-from]", "2001-01-01")
    p2.screenshot(path=f"{OUT}/08_alerts_signed_in.png", full_page=True)

    # save report -> list -> open -> export -> delete
    p2.goto(f"{BASE}/demo?view=reports")
    p2.wait_for_selector("text=Save situation report")
    p2.get_by_role("button", name="Save situation report").first.click()
    p2.get_by_role("dialog").get_by_label("Title").fill("Riverbend morning check")
    p2.get_by_role("dialog").get_by_role("button", name="Save report").click()
    p2.wait_for_selector("[data-testid=report-list] >> text=Riverbend morning check")
    p2.locator("[data-testid=report-list] button", has_text="Riverbend morning check").click()
    det = p2.inner_text("[data-testid=report-detail]")
    check("report_detail_shows_measurements_and_sources", "Stage 4.15 m | Warning level 4.5 m" in det and "Measurements at the time of saving" in det and "Demo data" in det, det[:300])
    with p2.expect_download() as dl:
        p2.click("[data-testid=export-report]")
    path = dl.value.path()
    exported = json.load(open(path))
    check("report_export_json", exported["title"] == "Riverbend morning check" and exported["dataMode"] == "demo" and exported["inputsJson"]["river_gauge_m"]["value"] == 4.15)
    p2.fill("[data-testid=report-search]", "nothing-matches-this")
    check("report_search", "No reports match" in p2.inner_text("main"))
    p2.fill("[data-testid=report-search]", "")
    p2.screenshot(path=f"{OUT}/09_reports.png", full_page=True)
    p2.on("dialog", lambda d: d.accept())
    p2.locator("[data-testid=report-list] button", has_text="Riverbend morning check").click()
    p2.get_by_role("button", name="Delete").click()
    p2.wait_for_timeout(800)
    check("report_delete", p2.locator("[data-testid=report-list] >> text=Riverbend morning check").count() == 0)
    ctx2.close()

    # ---------------- responsive
    for w, h, name in [(820, 1180, "tablet"), (390, 844, "mobile")]:
        c = b.new_context(viewport={"width": w, "height": h})
        pm = c.new_page()
        pm.goto(f"{BASE}/demo"); pm.wait_for_selector("text=river gauge"); pm.wait_for_timeout(1200)
        overflow = pm.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
        pm.screenshot(path=f"{OUT}/10_{name}_overview.png", full_page=True)
        pm.get_by_role("button", name="Open navigation").click()
        pm.wait_for_timeout(300)
        pm.screenshot(path=f"{OUT}/11_{name}_drawer.png")
        pm.locator("[role=dialog] [data-nav=alerts]").click()
        pm.wait_for_selector("[data-alert-id]")
        overflow2 = pm.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
        check(f"{name}_no_horizontal_overflow_and_drawer_nav", overflow <= 0 and overflow2 <= 0 and "view=alerts" in pm.url, f"overflow={overflow},{overflow2}")
        c.close()
    b.close()

check("no_console_errors", not errors, json.dumps(errors[:5]))
# Expected failures: the operational view asks for operational data and gets 503 by design.
expected = [x for x in bad if x[0] == 503 and "mode=operational" in x[1]]
unexpected = [x for x in bad if x not in expected]
check("no_unexpected_http_errors", not unexpected, json.dumps(sorted(set(unexpected))) + f" | expected operational 503s: {len(expected)}")
print(json.dumps(results, indent=1))
failed = [k for k, v in results.items() if not v["pass"]]
print("FAILED:", failed)
sys.exit(1 if failed else 0)
