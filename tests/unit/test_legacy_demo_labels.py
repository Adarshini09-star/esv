"""Stage 6 final review, Decision 3: the legacy Phase 0 dashboard is relabelled as a simulated demo (code and features kept)."""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[2]
SRC = {p: p.read_text(encoding="utf-8") for p in list((ROOT / "components").rglob("*.tsx")) + list((ROOT / "components").rglob("*.ts")) + list((ROOT / "app").rglob("*.tsx"))}
LABELS = (ROOT / "components" / "ts" / "legacy-labels.ts").read_text(encoding="utf-8")
SHELL = (ROOT / "components" / "ts" / "shell.tsx").read_text(encoding="utf-8")


def test_required_labels_defined():
    for s in ("Legacy Phase 0 Demo", "Simulated Demo Alerts", "Simulated Scenario Views", "Legacy Demo",
              "fictional or simulated", "not connected to the historical research data", "not a flood-warning system"):
        assert s in LABELS, s


def test_old_operational_wording_removed_everywhere():
    for p, s in SRC.items():
        for bad in ("Flood early warning", "flood early-warning", "Active flood warnings", "Open demo mode", "Flood forecasts", 'title="Flood forecast"', "Forecast horizon"):
            assert bad not in s, (p.name, bad)


def test_shell_brand_disclaimer_and_navigation():
    assert "{LEGACY.brand[mode]}" in SHELL and 'data-testid="legacy-disclaimer"' in SHELL and 'data-testid="demo-banner"' in SHELL
    # research is the first, primary navigation item; the legacy views follow under their own heading
    i_research, i_heading, i_views = SHELL.index('data-nav-primary="research"'), SHELL.index('data-testid="legacy-nav-heading"'), SHELL.index("{VIEWS.map(v => {")
    assert i_research < i_heading < i_views
    # the demo link sits in the secondary "Legacy Demo" section (Stage 8: archived at /legacy/demo)
    assert SHELL.index('data-testid="legacy-demo-section"') < SHELL.index('href="/legacy/demo"')
    assert 'href="/demo"' not in SHELL
    assert "viewLabel(v.key, mode)" in SHELL and "viewLabel(view, mode)" in SHELL


def test_pages_use_simulated_labels():
    ov = (ROOT / "components/ts/pages/overview.tsx").read_text(encoding="utf-8")
    fc = (ROOT / "components/ts/pages/forecasts.tsx").read_text(encoding="utf-8")
    al = (ROOT / "components/ts/pages/alerts.tsx").read_text(encoding="utf-8")
    assert "alertsLabel(mode)" in ov and "scenariosLabel(mode)" in ov and "h view" in ov
    assert "scenariosLabel(mode)" in fc and "Next ${x} h" not in fc
    assert "alertsLabel(mode)" in al and 'data-testid="simulated-alert"' in al
    ui = (ROOT / "components/ts/ui.tsx").read_text(encoding="utf-8")
    assert "label: 'Simulated demo value'" in ui


def test_auth_returns_to_a_safe_in_app_page_and_sign_in_has_no_legacy_link():
    """Stage 8: after sign-in the user returns to the page they came from (?next=), validated as an in-app path; the
    sign-in and sign-up pages no longer advertise the archived demo."""
    form = (ROOT / "components/auth-form.tsx").read_text(encoding="utf-8")
    assert "router.push(safeNext(next, '/reports'))" in form
    brand = (ROOT / "lib/brand.ts").read_text(encoding="utf-8")
    assert "raw.startsWith('/') && !raw.startsWith('//') && !raw.includes('\\\\')" in brand
    for page in ("app/sign-in/page.tsx", "app/sign-up/page.tsx", "components/platform/auth-frame.tsx"):
        src = (ROOT / page).read_text(encoding="utf-8")
        assert "/demo" not in src and "/legacy" not in src and "Legacy" not in src, page
        assert "prototype" not in src.lower() and "Console" not in src and "Analyst" not in src, page
    for page in ("app/sign-in/page.tsx", "app/sign-up/page.tsx"):
        assert "safeNext(" in (ROOT / page).read_text(encoding="utf-8"), page
