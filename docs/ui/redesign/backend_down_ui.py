import re, json
from playwright.sync_api import sync_playwright
OUT="/home/claude/terrasense/docs/ui/redesign"
views=["overview","monitoring","forecasts","stations","scenario","alerts","methodology"]
res={}
with sync_playwright() as p:
    b=p.chromium.launch(); pg=b.new_page(viewport={"width":1440,"height":1000})
    for v in views:
        pg.goto(f"http://localhost:3000/demo?view={v}"); pg.wait_for_timeout(2500)
        main=pg.locator("main").inner_text()
        unavailable=pg.locator('[data-testid="data-unavailable"]').count()
        # measurement-like numbers: digits followed by a unit
        nums=re.findall(r"\b\d+(?:\.\d+)?\s?(?:mm|m\b|%|°C)", main)
        res[v]={"unavailable_states":unavailable,"measurements_found":nums[:8]}
        if v in("overview","scenario"): pg.screenshot(path=f"{OUT}/12_backend_down_{v}.png")
    side=pg.locator("aside").first.inner_text()
    res["sidebar_backend"]= "Unreachable" in side or "unreachable" in side.lower()
    b.close()
print(json.dumps(res,indent=1))
