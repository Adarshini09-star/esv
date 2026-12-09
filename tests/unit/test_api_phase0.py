"""Phase 0 backend behaviour. Runs without a database or server: python -m pytest tests/unit -v"""
import os
import sys

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from backend.main import app, LOCATIONS  # noqa: E402
from backend.services.environmental_engine import calculate_heat_stress  # noqa: E402

client = TestClient(app)
SITES = [loc["id"] for loc in LOCATIONS]
DATA_ENDPOINTS = ["locations", "environmental/riverbend", "risk/riverbend", "history/riverbend", "alerts/riverbend"]


# ---- Data modes ------------------------------------------------------------------------------

@pytest.mark.parametrize("path", DATA_ENDPOINTS)
@pytest.mark.parametrize("query", ["", "?mode=operational"])
def test_operational_or_missing_mode_is_refused(path, query):
    r = client.get(f"/{path}{query}")
    assert r.status_code == 503
    assert r.json()["detail"]["code"] == "operational_data_unavailable"


def test_what_if_requires_demo_mode():
    r = client.post("/risk/riverbend/what-if", json={"rainfall_24h_mm": 100})
    assert r.status_code == 503
    assert r.json()["detail"]["code"] == "operational_data_unavailable"


@pytest.mark.parametrize("path", DATA_ENDPOINTS)
def test_invalid_mode_rejected(path):
    assert client.get(f"/{path}?mode=live").status_code == 422


def test_health_reports_modes_and_synthetic_model():
    h = client.get("/health").json()
    assert h["data_modes"] == {"demo": "available", "operational": "not_configured"}
    assert h["model"]["training_data"] == "synthetic"
    # Quarantined on 2026-12-01: the synthetic model is not loaded (override tested in test_legacy_quarantine.py)
    assert h["ml_model_loaded"] is False
    assert h["legacy_synthetic_model"]["status"] == "quarantined"


# ---- Labelling --------------------------------------------------------------------------------

@pytest.mark.parametrize("path", DATA_ENDPOINTS)
def test_demo_responses_are_labelled(path):
    body = client.get(f"/{path}?mode=demo").json()
    assert body["data_mode"] == "demo"
    assert body["provenance"]["source_type"] == "demo"


@pytest.mark.parametrize("site", SITES)
def test_risk_response_labels_and_no_fabricated_fields(site):
    d = client.get(f"/risk/{site}?mode=demo").json()
    assert d["observed_at"] is None
    assert "updated_at" not in d
    assert all(v["source_type"] == "demo" for v in d["readings"].values())
    ml = d["flood"]["ml_prediction"]
    assert "model_confidence" not in ml
    assert ml["model"]["training_data"] == "synthetic"
    assert ml["calibrated"] is False
    assert d["decision_engine"]["actionable"] is False
    assert d["feature_influence"]["is_shap"] is False
    assert "explainable_ai" not in d


def test_ml_metrics_carry_synthetic_provenance():
    # Quarantined: the synthetic model's metrics are not served (410). Provenance is still published by /health.
    r = client.get("/ml/metrics")
    assert r.status_code == 410 and r.json()["detail"]["code"] == "legacy_model_quarantined"
    assert r.json()["detail"]["quarantine"]["synthetic_model"] is True
    h = client.get("/health").json()
    assert h["model"]["training_data"] == "synthetic"


def test_history_is_labelled_synthetic():
    h = client.get("/history/riverbend?mode=demo").json()
    assert h["series_type"] == "synthetic"
    assert all("risk" not in p for p in h["points"])


def test_alerts_have_no_invented_times_or_system_messages():
    for site in SITES:
        a = client.get(f"/alerts/{site}?mode=demo").json()
        for alert in a["alerts"]:
            assert alert["observed_at"] is None and alert["evaluated_at"]
            assert alert["data_mode"] == "demo"
            assert "integrity" not in alert["condition"].lower()
            assert "timestamp" not in alert
            assert alert["rule_id"] and alert["recommended_action"] and alert["responsible_role"]


# ---- Removed scores and corrected decisions ----------------------------------------------------

@pytest.mark.parametrize("site", SITES)
def test_water_and_soil_scores_removed(site):
    d = client.get(f"/risk/{site}?mode=demo").json()
    assert "water_quality" not in d and "soil" not in d
    assert set(d["decision_engine"]["composite_scores"]) == {"Flood", "Heat Stress", "Air Quality"}
    for k in ("ph", "turbidity_ntu", "dissolved_oxygen_mg_l", "conductivity_us_cm", "tds_mg_l", "vegetation_cover_pct", "compaction_kpa"):
        assert k not in d["sensor_readings"]


def test_harbor_coast_no_longer_critical_from_water_quality():
    d = client.get("/risk/harbor-coast?mode=demo").json()["decision_engine"]
    assert d["overall_level"] != "Critical"
    assert d["dominant_hazard"] != "Water Quality"


def test_heat_never_produces_flood_directive():
    d = client.get("/risk/east-valley?mode=demo").json()["decision_engine"]
    assert d["dominant_hazard"] == "Heat Stress"
    assert "barrier" not in d["decision"].lower() and "flood" not in d["decision"].lower()


def test_decision_weights_reported_as_used():
    d = client.get("/risk/riverbend?mode=demo").json()
    w = d["flood"]["weights"]
    # Quarantined: the flood score is the rule-based index alone, and the weights say so
    assert (w["flood_rule_index"], w["flood_model_probability"]) == (1.0, 0.0) and "quarantined" in w["note"]
    assert d["flood"]["ml_prediction"]["flood_probability"] is None
    assert d["flood"]["combined_score"] == d["flood"]["current_risk"]["score"]


# ---- Heat index validity --------------------------------------------------------------------

def test_heat_index_inside_range_is_scored():
    h = calculate_heat_stress(34.2, 62)
    assert h["within_valid_range"] is True and isinstance(h["score"], int)


def test_heat_index_outside_chart_range_is_not_scored():
    h = calculate_heat_stress(44, 85)  # previously produced a heat index of ~116 °C
    assert h["within_valid_range"] is False
    assert h["score"] is None and h["level"] == "Indeterminate"


def test_out_of_range_heat_is_excluded_from_decision():
    w = client.post("/risk/riverbend/what-if?mode=demo", json={"temperature_c": 44, "humidity_pct": 85}).json()
    assert w["scenario"]["heat"]["within_valid_range"] is False
    assert w["scenario"]["dominant_hazard"] != "Heat Stress"
    assert w["deltas"]["delta_heat_score"] is None


# ---- What-if ------------------------------------------------------------------------------------

def test_what_if_is_labelled_scenario():
    w = client.post("/risk/riverbend/what-if?mode=demo", json={"rainfall_24h_mm": 100}).json()
    assert w["is_scenario"] is True and w["data_mode"] == "demo"


def test_what_if_keeps_antecedent_rain():
    base = client.get("/risk/riverbend?mode=demo").json()["sensor_readings"]
    w = client.post("/risk/riverbend/what-if?mode=demo", json={"rainfall_24h_mm": 120}).json()
    antecedent = base["rainfall_72h_mm"] - base["rainfall_24h_mm"]
    assert w["scenario"]["inputs"]["rainfall_72h_mm"] == pytest.approx(120 + antecedent)
    assert w["assumptions"]


def test_what_if_rejects_72h_below_24h():
    r = client.post("/risk/riverbend/what-if?mode=demo", json={"rainfall_24h_mm": 100, "rainfall_72h_mm": 50})
    assert r.status_code == 422


def test_what_if_increase_raises_flood_score():
    w = client.post("/risk/riverbend/what-if?mode=demo",
                    json={"rainfall_24h_mm": 110.0, "river_gauge_m": 5.8, "soil_saturation_pct": 95.0}).json()
    assert w["deltas"]["delta_composite_flood_score"] > 0
    assert w["deltas"]["delta_probability_pct"] is None            # synthetic model quarantined: no number
    assert w["scenario"]["flood_ml_probability"] is None and w["baseline"]["flood_ml_probability"] is None


def test_unknown_location_404():
    assert client.get("/risk/nowhere?mode=demo").status_code == 404


# ---- CORS ---------------------------------------------------------------------------------------

def test_cors_allows_frontend_origin_only():
    ok = client.get("/health", headers={"Origin": "http://localhost:3000"})
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:3000"
    bad = client.get("/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in bad.headers
    assert "access-control-allow-credentials" not in ok.headers
