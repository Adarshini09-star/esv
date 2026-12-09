"""CWC data contract (templates, validator, publication, loader) and the /forecast API.

The validator tests write small deliveries into a temporary folder. Every one is labelled TEST FIXTURE in delivery.json,
validated with allow_test_fixture=True (a switch the command line never sets), and the observations loader refuses to
serve it to the application. No fixture is ever written to data/cwc/.
"""
import hashlib
import json
import math
import pathlib
import sys

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from backend.forecast import observations                                                # noqa: E402
from backend.forecast.cwc import schema                                                  # noqa: E402
from backend.forecast.cwc.validate import publish, validate                              # noqa: E402
from backend.forecast.config import CWC_DIR                                              # noqa: E402

import backend.main as main                                                              # noqa: E402
client = TestClient(main.app)
REPO_CWC = ROOT / "data" / "cwc"                       # the repository folder (CWC_DIR points to an empty folder in unit tests)
TEMPLATES = REPO_CWC / "templates"


# ---------------------------------------------------------------- templates and schema
def test_templates_are_headers_only():
    for f, cols in schema.FILES.items():
        lines = (TEMPLATES / f).read_text(encoding="utf-8").splitlines()
        assert lines == [",".join(c.name for c in cols)], f                       # one header line, no data
    assert (TEMPLATES / "hourly_observations.csv").read_text(encoding="utf-8").splitlines() == [",".join(c.name for c in schema.FILES["observations.csv"])]
    d = json.loads((TEMPLATES / "delivery.json").read_text(encoding="utf-8"))
    assert set(d) == set(schema.DELIVERY_FIELDS) and all(v == "" for v in d.values())
    js = json.loads((REPO_CWC / "schema" / "cwc_contract.schema.json").read_text(encoding="utf-8"))
    assert js == json.loads(json.dumps(schema.as_json()))                          # generated file matches the code
    assert schema.REQUEST_PERIOD == ("1991-01-01", "2020-12-31")


def test_any_delivery_in_the_repository_is_real_and_never_approves_training():
    """Unit tests run against an empty CWC folder (conftest.py), so the API reports no observations here; a delivery
    installed in the repository (3 December 2026: CWC NWDP) must be real, not a fixture, and must not approve training."""
    assert observations.status()["available"] is False
    rep = REPO_CWC / "validated" / "VALIDATION_REPORT.json"
    if rep.exists():
        r = json.loads(rep.read_text(encoding="utf-8"))
        assert r["test_fixture"] is False and r["training_approved"] is False
        d = json.loads((REPO_CWC / "received" / "delivery.json").read_text(encoding="utf-8")).get("source", "").lower()
        assert not any(w in d for w in ("fixture", "synthetic", "simulated", "dummy", "fake"))


# ---------------------------------------------------------------- validator (TEST FIXTURE deliveries in tmp)
def _delivery(tmp: pathlib.Path, **over) -> pathlib.Path:
    """TEST FIXTURE - not observations. Gauge 739 (Anandapur) with made-up values near its warning level 37.44 m."""
    r = tmp / "received"; r.mkdir(parents=True, exist_ok=True)
    json.dump({"source": "TEST FIXTURE for unit tests", "licence": "none: test fixture", "provided_to": "-", "delivered_on": "2026-12-01",
               "period": "2005-08-01 to 2005-08-03", "contact": "-", "notes": "not observations"}, open(r / "delivery.json", "w"))
    pd.DataFrame({"gauge_id": ["739"], "cwc_station_code": ["TEST-739"], "station_name": ["Anandapur"], "river": ["Baitarni"],
                  "latitude": [21.2111], "longitude": [86.1206], "datum": ["test datum"], "datum_changes": ["none known"],
                  "station_type": ["river"]}).to_csv(r / "stations.csv", index=False)
    obs = pd.DataFrame({"gauge_id": ["739"] * 3, "cwc_station_code": ["TEST-739"] * 3,
                        "obs_time": ["2005-08-01T08:00:00+05:30", "2005-08-02T08:00:00+05:30", "2005-08-03T08:00:00+05:30"],
                        "obs_date": ["2005-08-01", "2005-08-02", "2005-08-03"], "level_m": ["36.10", "36.90", ""],
                        "reading_type": ["single_reading"] * 3, "quality": ["good", "good", "missing"], "quality_source": ["", "", ""], "remark": ["", "", "not observed"]})
    for k, v in over.pop("obs", {}).items():
        obs[k] = v
    obs.to_csv(r / "observations.csv", index=False)
    pd.DataFrame({"gauge_id": ["739"] * 3, "date": ["2005-08-01", "2005-08-02", "2005-08-03"], "readings_expected": [1, 1, 1],
                  "readings_received": [1, 1, 0], "missing_reason": ["", "", "not observed"]}).to_csv(r / "availability.csv", index=False)
    pd.DataFrame({"gauge_id": ["739"], "cwc_station_code": ["TEST-739"], "warning_level_m": [37.44], "danger_level_m": [38.36],
                  "highest_flood_level_m": [""], "datum": ["test datum"], "effective_from": ["1990-01-01"], "effective_to": [""],
                  "remark": [""]}).to_csv(r / "thresholds.csv", index=False)
    return r


def test_a_test_fixture_is_refused_by_default(tmp_path):
    rep, _ = validate(_delivery(tmp_path))
    assert not rep.passed and any("only real CWC observations" in e for e in rep.errors)


def test_a_conforming_delivery_passes_and_is_published_but_never_served(tmp_path):
    rec = _delivery(tmp_path)
    before = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in rec.iterdir()}
    rep, tables = validate(rec, allow_test_fixture=True)
    assert rep.passed, rep.errors
    assert rep.stats["observations.csv"]["readings_with_level"] == 2
    val = tmp_path / "validated"
    publish(rep, tables, rec, val)
    assert {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in rec.iterdir()} == before     # received files untouched
    report = json.loads((val / "VALIDATION_REPORT.json").read_text(encoding="utf-8"))
    assert report["passed"] and report["test_fixture"] is True
    assert observations.status(val)["available"] is False                                           # never served to the app
    assert "test fixture" in observations.status(val)["reason"]
    assert observations.status(val, allow_test_fixture=True)["available"] is True
    r = observations.readings("739", val, allow_test_fixture=True)
    assert len(r) == 3 and r["level_m"].isna().sum() == 1                                           # the missing reading stays missing
    (val / "observations.csv").write_text((val / "observations.csv").read_text(encoding="utf-8") + "\n")             # tampering is detected
    assert observations.status(val, allow_test_fixture=True)["available"] is False


@pytest.mark.parametrize("change,message", [
    ({"obs_time": ["2005-08-01T08:00:00", "2005-08-02T08:00:00+05:30", "2005-08-03T08:00:00+05:30"]}, "no UTC offset"),
    ({"obs_date": ["2005-08-02", "2005-08-02", "2005-08-03"]}, "obs_date is not obs_time's date"),
    ({"level_m": ["36.10", "abc", ""]}, "not numbers"),
    ({"level_m": ["36.10", "", ""]}, "not marked quality = missing"),
    ({"level_m": ["36.10", "36.90", "37.00"]}, "marked missing but carrying a level"),
    ({"level_m": ["136.10", "36.90", ""]}, "datum or unit problem"),
    ({"quality": ["good", "excellent", "missing"]}, "quality values outside"),
    ({"reading_type": ["single_reading", "instant", "single_reading"]}, "reading_type values outside"),
    ({"gauge_id": ["739", "99999", "739"]}, "not among the 155"),
    ({"obs_time": ["2005-08-01T08:00:00+05:30", "2005-08-01T08:00:00+05:30", "2005-08-03T08:00:00+05:30"],
      "obs_date": ["2005-08-01", "2005-08-01", "2005-08-03"]}, "duplicated"),
])
def test_validator_catches_contract_violations(tmp_path, change, message):
    rep, _ = validate(_delivery(tmp_path, obs=change), allow_test_fixture=True)
    assert not rep.passed and any(message in e for e in rep.errors), rep.errors


def test_validator_requires_files_and_delivery_metadata(tmp_path):
    rec = _delivery(tmp_path)
    (rec / "thresholds.csv").unlink(); (rec / "delivery.json").write_text(json.dumps({"source": "", "licence": ""}))
    rep, _ = validate(rec, allow_test_fixture=True)
    assert any("thresholds.csv is missing" in e for e in rep.errors) and any("'licence' is empty" in e for e in rep.errors)
    rep2, _ = validate(tmp_path / "nothing_here")
    assert not rep2.passed


# ---------------------------------------------------------------- /forecast API
def test_meta_reports_what_is_trained_and_why_not():
    m = client.get("/forecast/meta").json()
    assert m["title"] == "Flood Forecasting Research" and m["status"].startswith("24-hour river-level model trained (experimental)")
    assert m["horizons_h"] == [24, 48] and m["live_data"] is False
    assert {(x["task"], x["horizon_h"]) for x in m["models"]} == {("occurrence", 24), ("occurrence", 48), ("level", 24), ("level", 48)}
    trained = [x for x in m["models"] if x["trained"]]
    assert [(x["task"], x["horizon_h"]) for x in trained] == [("level", 24)]
    assert all(x["status"] == "not_trained" and not x["validated"] and x["metrics"] is None for x in m["models"] if not x["trained"])
    assert all(x["calibrated"] is False for x in m["models"] if x["task"] == "occurrence")
    assert {r["code"] for r in m["unavailable_reasons"]} == {"observations_unavailable"}
    ds = {d["name"]: d for d in m["datasets"]}
    assert ds["CWC river-level observations"]["status"] == "not_received"
    assert ds["IPED daily catchment rainfall"]["coverage"].startswith("1991-01-01 to 2023-12-31")
    assert m["data_as_of"]["iped_last_day"] == "2023-12-31" and m["data_as_of"]["observations_validated_at"] is None
    assert m["definitions"]["splits"]["gap_days"] == 30 and m["event_frequency_label"].startswith("Historical event frequency")


def test_stations_baseline_and_observations():
    s = client.get("/forecast/stations").json()
    assert s["count"] == 155 and len(s["stations"]) == 155
    b = client.get("/forecast/stations/739/baseline").json()
    assert b["label"] == "Historical event frequency — not a validated probability of future flooding." and len(b["months"]) == 12
    assert "probability" not in json.dumps(b["months"])
    o = client.get("/forecast/stations/739/observations").json()
    assert o["available"] is False and o["code"] == "observations_unavailable" and o["readings"] == []
    assert client.get("/forecast/stations/99999/observations").status_code == 404
    assert client.get("/forecast/stations/99999/baseline").json()["code"] == "unknown_station"


def test_inputs_carry_provenance_and_never_reach_past_the_issue_time():
    j = client.get("/forecast/stations/739/inputs", params={"issue_time": "2014-08-05T08:00:00+05:30"}).json()
    kinds = {i["kind"] for i in j["inputs"]}
    assert kinds == {"historical_rainfall_iped", "calendar", "static_catchment", "station_metadata", "observed_level"}
    for i in j["inputs"]:
        assert set(i) >= {"name", "value", "unit", "kind", "source", "observed_at", "retrieved_at", "warnings"}, i
    rain = [i for i in j["inputs"] if i["kind"] == "historical_rainfall_iped"]
    assert all(i["observed_at"] == "2014-08-03" for i in rain)                     # D-2 at 08:00 IST: never D-1 (still accumulating), D or later
    r1 = next(i for i in rain if i["name"] == "rain_1d_mm")["value"]
    assert r1 is not None and r1 > 0
    lv = [i for i in j["inputs"] if i["kind"] == "observed_level"]
    assert lv and all(i["value"] is None and i["warnings"][0].startswith("unavailable") for i in lv)
    assert j["issue_time"] == "2014-08-05T08:00:00+05:30" and j["live_data"] is False
    early = client.get("/forecast/stations/739/inputs", params={"issue_time": "1980-08-05T08:00:00+05:30"}).json()
    assert all(i["value"] is None for i in early["inputs"] if i["kind"] == "historical_rainfall_iped" and i["name"].startswith("rain_") and i["name"].endswith("_mm"))
    assert any("IPED covers" in w for w in early["warnings"])


@pytest.mark.parametrize("task", ["occurrence", "level"])
@pytest.mark.parametrize("h", [24, 48])
def test_prediction_endpoints_answer_503_without_a_number(task, h):
    r = client.post(f"/forecast/{task}", json={"gauge_id": "739", "issue_time": "2014-08-05T08:00:00+05:30", "horizon_h": h})
    assert r.status_code == 503
    j = r.json()
    assert j["code"] == "observations_unavailable" and j["prediction"] is None and (j["model"]["status"] == "not_trained" or (task, h) == ("level", 24))
    assert "does not invent" in j["detail"] and j["live_data"] is False
    assert "level_m" in j["missing_inputs"]
    assert all(not b["available"] for b in j["baselines"] if "Historical event frequency" not in b["name"])
    def numbers(o, k=""):
        if isinstance(o, dict):
            return [x for kk, v in o.items() for x in numbers(v, kk)]
        if isinstance(o, list):
            return [x for v in o for x in numbers(v, k)]
        return [(k, o)] if k in ("prediction", "probability", "score", "predicted_level_m", "exceedance_m") and o is not None else []
    assert numbers(j) == []


@pytest.mark.parametrize("body,status,code", [
    ({"gauge_id": "99999", "issue_time": "2014-08-05T08:00:00+05:30", "horizon_h": 24}, 404, "unknown_station"),
    ({"gauge_id": "739", "issue_time": "2014-08-05T08:00:00", "horizon_h": 24}, 422, "invalid_issue_time"),
    ({"gauge_id": "739", "issue_time": "2099-08-05T08:00:00+05:30", "horizon_h": 24}, 422, "invalid_input"),
    ({"gauge_id": "739", "issue_time": "2014-08-05T08:00:00+05:30", "horizon_h": 24,
      "inputs": [{"name": "rain_24h", "value": 30, "unit": "mm", "kind": "forecast_rainfall", "source": "Open-Meteo"}]}, 422, "input_kind_not_supported"),
    ({"gauge_id": "739", "issue_time": "2014-08-05T08:00:00+05:30", "horizon_h": 24,
      "inputs": [{"name": "level_m", "value": 36.0, "unit": "m", "kind": "observed_level", "source": "typed"}]}, 422, "observations_unavailable"),
    ({"gauge_id": "739", "issue_time": "2014-08-05T08:00:00+05:30", "horizon_h": 24, "mode": "scenario",
      "inputs": [{"name": "level_m", "value": 36.0, "unit": "m", "kind": "observed_level", "source": "typed"}]}, 422, "invalid_input"),
])
def test_prediction_request_validation(body, status, code):
    r = client.post("/forecast/occurrence", json=body)
    assert r.status_code == status and r.json()["code"] == code, r.json()


@pytest.mark.parametrize("body", [
    {"gauge_id": "739", "issue_time": "2014-08-05T08:00:00+05:30", "horizon_h": 12},
    {"gauge_id": "739", "issue_time": "2014-08-05T08:00:00+05:30", "horizon_h": 24, "mode": "current"},
    {"gauge_id": "739", "issue_time": "2014-08-05T08:00:00+05:30", "horizon_h": 24, "probability": 0.4},
    {"gauge_id": "abc", "issue_time": "2014-08-05T08:00:00+05:30", "horizon_h": 24},
    {"gauge_id": "739", "issue_time": "2014-08-05T08:00:00+05:30", "horizon_h": 24,
     "inputs": [{"name": "x", "value": None, "unit": "mm", "kind": "telepathy", "source": "?"}]},
])
def test_schema_rejections(body):
    assert client.post("/forecast/level", json=body).status_code == 422


# ---------------------------------------------------------------- V2 unchanged, other routes still working
def test_v2_model_file_and_outputs_unchanged():
    art = ROOT / "backend/v2/artifacts/xgb_temporal.pkl"
    assert hashlib.sha256(art.read_bytes()).hexdigest().startswith("10c5d9bb9f65d0cb")
    assert client.post("/v2/predict", json={"mode": "historical_event", "event_id": "739-75"}).json()["prediction"]["exceedance_m"] == 1.8264
    from backend.v2.service import get_model
    m = get_model()
    ref = pd.read_csv(ROOT / "backend/v2/artifacts/reference_predictions.csv")
    sample = ref.sample(60, random_state=0)
    for r in sample.itertuples():
        out = m.predict_historical(r.EventID.replace("INDOFLOODS-gauge-", ""))
        assert out["prediction"]["exceedance_m"] == pytest.approx(r.saved_xgb_pred, abs=1e-4), r.EventID
    src = "".join(p.read_text(encoding="utf-8") for p in (ROOT / "backend/v2").glob("*.py"))
    for imp in ("backend.forecast", "from ..forecast", "from backend import forecast", "pipeline.rainfall", "iped_daily"):
        assert imp not in src, imp                                                 # V2 does not use the new pipeline


def test_existing_routes_still_registered_and_working():
    assert client.get("/research/meta").status_code == 200
    assert client.get("/v2/meta").status_code == 200
    assert client.get("/v2/stations").status_code == 200
    paths = set(client.get("/openapi.json").json()["paths"])
    assert {"/weather/stations/{gauge_id}", "/ai/chat", "/forecast/meta", "/forecast/occurrence", "/forecast/level"} <= paths
    assert client.get("/weather/stations/abc").status_code == 422                  # weather validation unchanged (no network used)
