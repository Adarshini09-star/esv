"""
Static checks on the UI source: no unsupported claims, no hardcoded system-state text, no fallback numbers,
no shared credentials, no hardcoded auth secret, and no use of the deleted browser-side model.
"""
import pathlib
import re

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
UI_FILES = [p for d in ("app", "components", "lib") for p in (ROOT / d).rglob("*.ts*")]

BANNED = {
    "98% / 98.0% accuracy claim": r"98(\.0)?\s*%",
    "'Acc)' accuracy badge": r"Acc\)",
    "telemetered station count": r"Telemetered",
    "fixed update frequency": r"Every 60 Seconds",
    "fixed latency claim": r"(&lt;|<)\s*1[25]0?\s*ms",
    "live pipeline claim": r"Live Pipeline",
    "live inference claim": r"Live Inference",
    "hardcoded elevation": r"128m",
    "Shapley claim": r"Shapley",
    "'autonomous' claim": r"[Aa]utonomous",
    "cryptographic timestamp claim": r"[Cc]ryptographically",
    "Neon-specific claim in UI": r"\bNeon\b",
    "static threshold text": r"5\.50m",
    "static peak inflow text": r"Peak catchment inflow",
    "wet-bulb claim": r"[Ww]et-?[Bb]ulb",
    "transmission integrity claim": r"transmission integrity",
    "shared demo password": r"Password123",
    "shared demo account": r"admin@terrasense",
    "old hardcoded auth secret": r"9a4f20e8b1d34c7a6e5b8d2f10c9e7a4",
    "deleted browser-side model": r"simulation-engine|simulateWhatIfScenario|runMlFloodInference",
    "old guest link": r"\?guest=true\"",
}


@pytest.mark.parametrize("name,pattern", BANNED.items())
def test_banned_text_absent(name, pattern):
    hits = []
    for f in UI_FILES:
        for i, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            if re.search(pattern, line):
                hits.append(f"{f.relative_to(ROOT)}:{i}: {line.strip()[:120]}")
    assert not hits, f"{name} found:\n" + "\n".join(hits)


DASHBOARD = list((ROOT / "components").rglob("*.tsx"))


def test_no_numeric_fallbacks_for_api_values():
    """Patterns like `?? 68` or `|| 0.15` were used to show invented numbers when data was missing."""
    hits = []
    for f in DASHBOARD:
        for i, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            if re.search(r"(\?\?|\|\|)\s*\d+(\.\d+)?\b", line) and "riskData" in line or re.search(r"(\?\?|\|\|)\s*(\d{2,}|\d+\.\d+)\b", line):
                hits.append(f"{f.relative_to(ROOT)}:{i}: {line.strip()[:120]}")
    assert not hits, "Numeric fallbacks found:\n" + "\n".join(hits)


def test_simulation_engine_deleted():
    assert not (ROOT / "lib" / "simulation-engine.ts").exists()


def test_proxy_has_no_data_of_its_own():
    src = (ROOT / "app" / "api" / "py" / "[...slug]" / "route.ts").read_text(encoding="utf-8")
    for token in ("LOCATION_BASELINES", "rainfall_24h_mm", "flood_probability", "model_confidence"):
        assert token not in src


def test_rewrite_and_ignore_build_errors_removed():
    cfg = (ROOT / "next.config.mjs").read_text(encoding="utf-8")
    assert "ignoreBuildErrors" not in cfg
    assert "rewrites" not in cfg


def test_demo_banner_rendered_in_demo_mode():
    src = (ROOT / "components" / "ts" / "shell.tsx").read_text(encoding="utf-8")
    assert "mode === 'demo' && (" in src and 'data-testid="demo-banner"' in src
