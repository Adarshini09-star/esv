"""V2 exceedance model: loading, exact preprocessing, feature alignment, valid predictions, missing / invalid / extreme
inputs, API responses. Reference values come from the handover's own saved artifacts (not from this code).

Optional: set TERRASENSE_V2_HANDOVER=<path to TERRASENSE_MEMBER2_STAGE1_HANDOVER> to also compare the rebuilt feature
matrices with the handover's saved X_train_a / X_val_a / X_test_a for all 4,538 events.
"""
import datetime as dt
import hashlib
import json
import math
import os
import pathlib

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.v2 import service as S

ART = S.ART
RAIN = {f"T{i}d": 10.0 * i for i in range(1, 11)}


@pytest.fixture(scope="module")
def m():
    return S.get_model()


@pytest.fixture(scope="module")
def client():
    return TestClient(app)


def _all_rows(m):
    e = m.events.reset_index()
    rows = [m._row(r["gauge"], dt.date.fromisoformat(r["start_date"]), {t: r[t] for t in S.T_COLS}, int(r["flag_target_extreme"])) for _, r in e.iterrows()]
    return e, m.transform(rows)


# ---------------------------------------------------------------- loading and schema
def test_model_loads_with_exact_schema(m):
    assert type(m.model).__name__ == "XGBRegressor" and m.model.n_features_in_ == 170
    assert list(m.model.get_booster().feature_names) == m.cols and len(m.cols) == 170
    assert m.meta["target"] == "Exceedance (m)" and m.meta["split_a"]["n_numeric"] == 119 and m.meta["split_a"]["n_ohe"] == 51
    for banned in ("Warning Level", "Danger Level", "Peak Flood Level (m)"):
        assert banned not in m.cols and banned in m.meta["excluded_from_features"]
    assert len(m.profiles) == 155 and len(m.events) == 4538


def test_model_file_is_the_unmodified_handover_model():
    man = json.loads((ART / "MANIFEST.json").read_text(encoding="utf-8"))
    h = hashlib.sha256((ART / "xgb_temporal.pkl").read_bytes()).hexdigest()
    assert h == man["sources"]["model"]["sha256"] == man["outputs"]["xgb_temporal.pkl"]
    assert man["sources"]["model"]["path"] == "TRAINING_ARTIFACTS/models/v2/xgb_temporal.pkl"


def test_artifacts_missing_gives_model_unavailable(tmp_path):
    with pytest.raises(S.ModelUnavailable):
        S.V2Model(tmp_path)


# ---------------------------------------------------------------- exactness against the handover's saved outputs
def test_pipeline_reproduces_the_handovers_saved_predictions(m):
    ref = pd.read_csv(ART / "reference_predictions.csv")
    e, X = _all_rows(m)
    pred = pd.Series(m.predict_X(X), index=e["EventID"])
    d = np.abs(pred.reindex(ref.EventID).values - ref.saved_xgb_pred.values)
    assert len(ref) == 1289 and d.max() < 1e-5, d.max()


def test_reported_metrics_reproduce(m):
    s = m.summary()
    assert s["temporal_test_all"] == {"n": 597, "mae_m": 4.1041, "rmse_m": 12.1168, "r2": 0.5438}
    assert s["temporal_val_all"]["mae_m"] == 4.7595 and s["temporal_val_all"]["r2"] == 0.3888
    # Stage 1 audit findings (datum-consistent events; constant baseline)
    assert s["datum_suspect_events"] == 170
    assert s["temporal_test_datum_consistent"]["n"] == 539 and s["temporal_test_datum_consistent"]["r2"] == pytest.approx(-7.0612, abs=1e-3)
    assert s["temporal_val_datum_consistent"]["mae_m"] == pytest.approx(1.46, abs=0.01)
    assert s["constant_baseline_val_datum_consistent"]["mae_m"] == pytest.approx(1.12, abs=0.01)
    assert round(m.baseline_m, 2) == 0.84
    card = m.model_card()
    assert card["reported_metrics"]["temporal_test"]["R2"] == 0.5438 and card["reported_metrics"]["temporal_test"]["MAE"] == 4.1041


@pytest.mark.skipif(not os.environ.get("TERRASENSE_V2_HANDOVER"), reason="set TERRASENSE_V2_HANDOVER to compare with the saved X matrices")
def test_rebuilt_matrices_equal_saved_matrices(m):
    root = pathlib.Path(os.environ["TERRASENSE_V2_HANDOVER"]) / "TRAINING_ARTIFACTS/splits"
    e, X = _all_rows(m)
    X.index = e["EventID"]
    mr = pd.read_parquet(root / "indofloods_model_ready.parquet")
    for part, f in (("train", "X_train_a"), ("val", "X_val_a"), ("test", "X_test_a")):
        saved = pd.read_parquet(root / f"v2/{f}.parquet").reset_index(drop=True)
        mine = X.loc[mr[mr.split == part].EventID].reset_index(drop=True)
        assert list(saved.columns) == list(mine.columns)
        assert float(np.abs(mine.values - saved.values.astype(float)).max()) == 0.0, part


# ---------------------------------------------------------------- derived features follow the training definitions
def test_derived_features_match_training_definitions(m):
    r = m._row("739", dt.date(2018, 11, 3), {**RAIN, "T1d": 0.0, "T10d": 2500.0}, 0)
    assert r["flood_month"] == 11 and r["flood_season"] == "PostMonsoon" and r["flood_year"] == 2018
    assert r["flag_precip_zero_T1d"] == 1.0 and r["flag_precip_extreme_T10d"] == 1.0
    start = dt.date.fromisoformat(m.profiles.loc["739", "gauge_start_date"])
    assert r["gauge_data_age_days"] == (dt.date(2018, 11, 3) - start).days and r["flag_age_negative"] == 0.0
    X = m.transform([r])
    assert list(X.columns) == m.cols and not X.isna().any().any()
    assert X.filter(like="flood_season_").sum(axis=1).iloc[0] == 1.0


# ---------------------------------------------------------------- valid predictions
def test_historical_event_prediction(m):
    r = m.predict_historical("739-75")
    assert r["prediction"]["exceedance_m"] == pytest.approx(1.8264, abs=1e-4)
    assert r["observed"]["exceedance_m"] == pytest.approx(3.48, abs=1e-4) and r["observed"]["split"] == "val"
    assert r["inputs"]["is_live"] is False and r["live_data"] is False and "historical record" in r["inputs"]["source"]
    tr = m.predict_historical(m.events[m.events.split == "train"].index[0])
    assert tr["warnings"][0].startswith("In-sample")


def test_scenario_prediction_is_labelled_manual_and_finite(m):
    r = m.predict_scenario("739", "2018-08-10", RAIN)
    assert math.isfinite(r["prediction"]["exceedance_m"]) and r["prediction"]["range_m"] is None
    assert r["inputs"]["source"].startswith("Manually entered scenario (not live data") and r["inputs"]["is_live"] is False
    assert r["baseline"]["constant_median_exceedance_m"] == pytest.approx(0.84, abs=0.005)
    assert any("outside the training period" in w for w in r["warnings"])


def test_rainfall_changes_the_estimate_monotonically_enough(m):
    lo = m.predict_scenario("739", "2005-08-10", {f"T{i}d": 1.0 * i for i in range(1, 11)})["prediction"]["exceedance_m"]
    hi = m.predict_scenario("739", "2005-08-10", {f"T{i}d": 60.0 * i for i in range(1, 11)})["prediction"]["exceedance_m"]
    assert hi != lo                                            # rainfall is a real input, not ignored


def test_flag_varies_gauge_reports_a_small_range(m):
    r = m.predict_scenario("372", "2005-08-10", RAIN)
    lo, hi = r["prediction"]["range_m"]
    assert lo <= r["prediction"]["exceedance_m"] <= hi and hi - lo < 0.05


def test_datum_and_reservoir_cautions(m):
    w = " ".join(m.predict_scenario("679", "2005-08-10", RAIN)["warnings"])
    assert "Datum caution" in w
    res = m.profiles[m.profiles.station_type == "reservoir"].index[0]
    assert "operating levels" in " ".join(m.predict_scenario(res, "2005-08-10", RAIN)["warnings"])


# ---------------------------------------------------------------- missing, invalid and extreme inputs (never filled in)
@pytest.mark.parametrize("rain,msg", [
    ({"T1d": 5.0}, "All ten rainfall windows are required"),
    ({**RAIN, "T5d": None}, "missing: T5d"),
    ({**RAIN, "T3d": -1.0}, "cannot be negative"),
    ({**RAIN, "T2d": float("nan")}, "finite number"),
    ({**RAIN, "T2d": float("inf")}, "finite number"),
    ({**RAIN, "T4d": "12"}, "finite number"),
    ({**RAIN, "T4d": True}, "finite number"),
    ({**RAIN, "T10d": 6000.0}, "plausibility limit"),
    ({**RAIN, "T6d": 5.0}, "cumulative totals"),
    ({**RAIN, "T11d": 3.0}, "Unexpected rainfall fields"),
])
def test_invalid_rainfall_is_rejected(m, rain, msg):
    with pytest.raises(S.InputError, match=msg):
        m.predict_scenario("739", "2005-08-10", rain)


@pytest.mark.parametrize("gauge,date,exc", [("abc", "2005-08-10", S.InputError), ("99999", "2005-08-10", S.NotFound),
                                            ("739", "2005-13-40", S.InputError), ("739", "1800-01-01", S.InputError)])
def test_invalid_station_or_date_is_rejected(m, gauge, date, exc):
    with pytest.raises(exc):
        m.predict_scenario(gauge, date, RAIN)


def test_extreme_but_valid_rainfall_warns(m):
    r = m.predict_scenario("739", "2005-08-10", {f"T{i}d": 400.0 * i for i in range(1, 11)})
    assert math.isfinite(r["prediction"]["exceedance_m"]) and any("largest training value" in w for w in r["warnings"])


# ---------------------------------------------------------------- API
def test_api_endpoints(client):
    meta = client.get("/v2/meta").json()
    assert meta["target"].startswith("Exceedance (m)") and meta["inputs"]["count"] == 170 and meta["live_data"] is False
    assert "Warning Level" in meta["inputs"]["not_inputs"]
    st = client.get("/v2/stations").json()
    assert st["count"] == 155 and json.dumps(st).count("NaN") == 0
    ev = client.get("/v2/events", params={"gauge_id": "739"}).json()["events"]
    assert len(ev) == 78 and {e["split"] for e in ev} <= {"train", "val", "test"}
    r = client.post("/v2/predict", json={"mode": "historical_event", "event_id": "739-75"})
    assert r.status_code == 200 and r.json()["prediction"]["exceedance_m"] == pytest.approx(1.8264, abs=1e-4)
    r = client.post("/v2/predict", json={"mode": "scenario", "gauge_id": "739", "start_date": "2018-08-10", "rainfall_mm": RAIN})
    assert r.status_code == 200 and r.json()["inputs"]["is_live"] is False


@pytest.mark.parametrize("body,status", [
    ({"mode": "scenario", "gauge_id": "739", "start_date": "2018-08-10", "rainfall_mm": {"T1d": 1}}, 422),
    ({"mode": "scenario", "gauge_id": "739", "start_date": "2018-08-10", "rainfall_mm": RAIN, "warning_level": 5.0}, 422),
    ({"mode": "scenario", "gauge_id": "739", "start_date": "2018-08-10", "rainfall_mm": RAIN, "peak_flood_level": 9.0}, 422),
    ({"mode": "scenario", "gauge_id": "99999", "start_date": "2018-08-10", "rainfall_mm": RAIN}, 404),
    ({"mode": "historical_event", "event_id": "739-9999"}, 404),
    ({"mode": "historical_event", "event_id": "x"}, 422),
    ({"mode": "forecast", "gauge_id": "739"}, 422),
    ({}, 422),
])
def test_api_rejects_bad_requests(client, body, status):
    assert client.post("/v2/predict", json=body).status_code == status


def test_api_unknown_gauge_events(client):
    assert client.get("/v2/events", params={"gauge_id": "99999"}).status_code == 404
    assert client.get("/v2/events", params={"gauge_id": "../x"}).status_code == 422
