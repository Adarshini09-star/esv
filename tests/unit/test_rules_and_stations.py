"""Station status, documented alert rules, forecast horizons and readings provenance."""
import os
import sys

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from backend.main import app, LOCATIONS, LOCATION_BASELINES  # noqa: E402
from backend.services.alert_rules import gauge_status, ALERT_RULES, APPROACH_MARGIN_M  # noqa: E402

client = TestClient(app)


@pytest.mark.parametrize("stage,expected", [
    (2.9, "normal"), (4.0, "approaching"), (4.49, "approaching"), (4.5, "warning"), (5.49, "warning"),
    (5.5, "danger"), (9.0, "danger"), (None, "unknown"),
])
def test_gauge_status_boundaries(stage, expected):
    assert gauge_status(stage, 4.5, 5.5) == expected


def test_every_site_has_labelled_demo_thresholds():
    for loc in client.get("/locations?mode=demo").json()["items"]:
        t, g = loc["thresholds"], loc["gauge"]
        assert t["warning_level_m"] < t["danger_level_m"]
        assert "not an official level" in t["source"]
        assert g["source_type"] == "demo" and g["observed_at"] is None
        assert g["stage_m"] == LOCATION_BASELINES[loc["id"]]["river_gauge_m"]


def test_summary_counts_match_station_statuses():
    body = client.get("/locations?mode=demo").json()
    statuses = [i["gauge"]["status"] for i in body["items"]]
    s = body["summary"]
    assert s["stations_total"] == len(LOCATIONS)
    assert s["active_flood_warnings"] == sum(st in ("warning", "danger") for st in statuses)
    assert s["stations_approaching_warning"] == statuses.count("approaching")
    assert s["forecasts_requiring_attention"] is None  # no horizon model exists


def test_every_alert_comes_from_a_documented_rule():
    rule_ids = {r["id"] for r in client.get("/rules").json()["alert_rules"]}
    alerts = client.get("/alerts?mode=demo").json()["alerts"]
    assert alerts
    for a in alerts:
        assert a["rule_id"] in rule_ids
        rule = next(r for r in ALERT_RULES if r["id"] == a["rule_id"])
        assert a["recommended_action"] == rule["action"] and a["responsible_role"] == rule["role"]
        assert a["threshold"]["source"]
        assert a["observed_at"] is None and a["data_mode"] == "demo" and a["is_scenario"] is False


def test_stage_alerts_match_station_status():
    items = {i["id"]: i for i in client.get("/locations?mode=demo").json()["items"]}
    alerts = client.get("/alerts?mode=demo").json()["alerts"]
    mapping = {"STAGE-APPROACH": "approaching", "STAGE-WARNING": "warning", "STAGE-DANGER": "danger"}
    for a in alerts:
        if a["rule_id"] in mapping:
            assert items[a["station_id"]]["gauge"]["status"] == mapping[a["rule_id"]]
    for sid, i in items.items():
        if i["gauge"]["status"] != "normal":
            assert any(a["station_id"] == sid and a["rule_id"].startswith("STAGE-") for a in alerts)


def test_alerts_sorted_by_severity():
    order = client.get("/rules").json()["severity_order"]
    sev = [order.index(a["severity"]) for a in client.get("/alerts?mode=demo").json()["alerts"]]
    assert sev == sorted(sev)


def test_alerts_require_demo_mode():
    assert client.get("/alerts").status_code == 503


def test_forecast_horizons_are_unavailable_not_filled():
    f = client.get("/risk/riverbend?mode=demo").json()["forecast"]
    assert [h["hours"] for h in f["horizons"]] == [24, 48, 72]
    for h in f["horizons"]:
        assert h["available"] is False and h["warning_probability"] is None and h["danger_probability"] is None
    assert f["current_conditions_model"]["horizon_hours"] is None
    assert f["current_conditions_model"]["training_data"] == "synthetic"
    assert f["danger_level_supported"] is False


def test_readings_carry_value_unit_source_time_status():
    for r in client.get("/risk/riverbend?mode=demo").json()["readings"].values():
        assert set(r) >= {"value", "unit", "source", "observed_at", "status", "source_type"}
        assert r["status"] == "demo" and r["observed_at"] is None


def test_scenario_gauge_and_alerts_are_marked_scenario():
    w = client.post("/risk/riverbend/what-if?mode=demo", json={"river_gauge_m": 5.7, "rainfall_24h_mm": 130}).json()
    assert w["baseline"]["gauge"]["status"] == "approaching"
    assert w["scenario"]["gauge"]["status"] == "danger"
    ids = [a["rule_id"] for a in w["scenario"]["alerts"]]
    assert "STAGE-DANGER" in ids and "RAIN-VERY-HEAVY" in ids
    assert all(a["is_scenario"] for a in w["scenario"]["alerts"])
    assert not any(a["is_scenario"] for a in w["baseline"]["alerts"])
