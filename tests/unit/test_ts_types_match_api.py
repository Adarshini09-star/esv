"""
The TypeScript interfaces in lib/api.ts must name exactly the keys the backend returns (no invented fields,
no silently missing ones), for the shapes the redesigned dashboard depends on.
"""
import pathlib
import re
import sys

import pytest
from fastapi.testclient import TestClient

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from backend.main import app  # noqa: E402

client = TestClient(app)
SRC = (ROOT / "lib" / "api.ts").read_text(encoding="utf-8")


def ts_fields(name: str) -> set:
    m = re.search(rf"export interface {name}\b[^{{]*\{{(.*?)\n\}}", SRC, re.S)
    assert m, f"interface {name} not found"
    body = m.group(1)
    depth, fields, line_start = 0, set(), True
    for line in body.splitlines():
        if depth == 0:
            fm = re.match(r"\s*(\w+)\??:", line)
            if fm:
                fields.add(fm.group(1))
        depth += line.count("{") - line.count("}")
    return fields


def samples():
    risk = client.get("/risk/riverbend?mode=demo").json()
    locs = client.get("/locations?mode=demo").json()
    alerts = client.get("/alerts?mode=demo").json()
    return {
        "Gauge": risk["gauge"],
        "Location": locs["items"][0],
        "StationSummary": locs["summary"],
        "LocationsResponse": locs,
        "Reading": risk["readings"]["river_gauge_m"],
        "ForecastHorizon": risk["forecast"]["horizons"][0],
        "Forecast": risk["forecast"],
        "Alert": alerts["alerts"][0],
        "AlertsResponse": alerts,
        "AlertRule": client.get("/rules").json()["alert_rules"][0],
        "RulesResponse": client.get("/rules").json(),
    }


SAMPLES = samples()


@pytest.mark.parametrize("name", list(SAMPLES))
def test_ts_interface_fields_exist_in_api(name):
    missing = ts_fields(name) - set(SAMPLES[name])
    assert not missing, f"{name}: TypeScript declares fields the API does not return: {missing}"


@pytest.mark.parametrize("name", ["Gauge", "StationSummary", "Reading", "ForecastHorizon", "Alert", "AlertRule"])
def test_api_fields_declared_in_ts(name):
    undeclared = set(SAMPLES[name]) - ts_fields(name)
    assert not undeclared, f"{name}: API returns fields missing from the TypeScript type: {undeclared}"
