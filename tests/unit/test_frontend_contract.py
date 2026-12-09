"""
Contract between the dashboard and the API. Finds every `riskData.<path>` the components read (including
through local aliases such as `const de = riskData.decision_engine`) and checks the path exists in a real
demo /risk response for every site. This is the class of bug that made every site show 4.15 m and 45 mm.
"""
import os
import pathlib
import re
import sys

import pytest
from fastapi.testclient import TestClient

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from backend.main import app, LOCATIONS  # noqa: E402

client = TestClient(app)
COMPONENTS = list((ROOT / "components").rglob("*.tsx"))
ARRAY_METHODS = {"slice", "map", "length", "filter", "find", "toFixed", "replace", "toLocaleString",
                 "toLowerCase", "toUpperCase", "trim", "includes", "split", "sort"}


def used_paths():
    """
    Collect field paths read from the /risk response. Roots: `riskData` and `risk.data`. Aliases such as
    `const d = risk.data` and then `const g = d.gauge` are followed; an alias is only taken when the
    right-hand side is a plain property chain ending the statement (so `d.readings[row.key]` is ignored).
    """
    paths = set()
    for f in COMPONENTS:
        src = f.read_text(encoding="utf-8")
        roots = {"riskData": "", "risk.data": ""}
        changed = True
        while changed:
            changed = False
            for alias, base, rest in re.findall(r"const (\w+) = (riskData|risk\.data|\w+)((?:\.\w+)*)[ \t]*(?:\n|;)", src):
                if base in roots and alias not in roots:
                    roots[alias] = ".".join(x for x in [roots[base], rest.lstrip(".")] if x)
                    changed = True
        for name, prefix in roots.items():
            for chain in re.findall(rf"(?<![\w.]){re.escape(name)}\??\.([\w?.]+)", src):
                parts = [p for p in chain.replace("?", "").split(".") if p]
                kept = []
                for p in parts:
                    if p in ARRAY_METHODS or p[0].isupper():
                        break
                    kept.append(p)
                full = ".".join(x for x in [prefix, ".".join(kept)] if x)
                if full and not full.startswith("data"):
                    paths.add((f.name, full))
    return sorted(paths)


PATHS = used_paths()


def resolve(obj, path):
    for part in path.split("."):
        if isinstance(obj, list):
            obj = obj[0] if obj else {}
        if not isinstance(obj, dict) or part not in obj:
            return False
        obj = obj[part]
    return True


def test_found_some_paths():
    assert len(PATHS) > 20


@pytest.mark.parametrize("site", [l["id"] for l in LOCATIONS])
def test_every_field_the_dashboard_reads_exists(site):
    data = client.get(f"/risk/{site}?mode=demo").json()
    missing = [f"{fname}: riskData.{p}" for fname, p in PATHS if not resolve(data, p)]
    assert not missing, "Dashboard reads fields the API does not return:\n" + "\n".join(missing)


def test_what_if_fields_exist():
    w = client.post("/risk/riverbend/what-if?mode=demo", json={"rainfall_24h_mm": 90}).json()
    for p in ["baseline.composite_flood_score", "scenario.composite_flood_score", "scenario.flood_ml_probability",
              "baseline.flood_ml_probability", "scenario.heat.heat_index_c", "scenario.heat.within_valid_range",
              "scenario.heat.score", "scenario.overall_level", "scenario.dominant_hazard", "scenario.decision",
              "scenario.recommendations", "baseline.overall_level", "deltas.delta_composite_flood_score",
              "deltas.delta_probability_pct", "assumptions", "is_scenario"]:
        assert resolve(w, p), p


def test_alert_and_history_fields_exist():
    a = client.get("/alerts/riverbend?mode=demo").json()["alerts"][0]
    for k in ("id", "rule_id", "station_id", "station_name", "severity", "hazard", "title", "condition",
              "measurement", "threshold", "recommended_action", "responsible_role", "evaluated_at", "observed_at"):
        assert k in a
    h = client.get("/history/riverbend?mode=demo").json()["points"][0]
    for k in ("timestamp", "rainfall_mm", "river_gauge_m", "soil_saturation_pct"):
        assert k in h
