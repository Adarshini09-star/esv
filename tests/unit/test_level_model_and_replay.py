"""The trained 24-hour river-level model and the historical flood replay.

The unit suite runs against an EMPTY CWC folder (conftest.py). Tests of real values therefore run in a child process with
TERRASENSE_CWC_DIR pointing at the installed delivery, and are skipped when none is installed."""
import hashlib
import json
import os
import pathlib
import subprocess
import sys

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from backend.forecast import level_model as LM, registry  # noqa: E402
from backend.forecast.pipeline.level_history import add_history  # noqa: E402
from backend.main import app  # noqa: E402

client = TestClient(app)
MODEL = ROOT / "backend" / "forecast" / "models" / "level_24h"
DATA = ROOT / "data" / "cwc"
needs_data = pytest.mark.skipif(not (DATA / "validated" / "observations.parquet").exists(), reason="no CWC delivery installed")


def card():
    return json.loads((MODEL / "model_card.json").read_text(encoding="utf-8"))


# ---------------------------------------------------------------- the model card and file
def test_model_file_matches_its_card_and_only_the_24h_level_model_is_trained():
    c = card()
    assert hashlib.sha256((MODEL / c["artifact"]).read_bytes()).hexdigest() == c["artifact_sha256"]
    assert c["features"] == LM.FEATURE_SETS[c["feature_set"]]
    trained = {(m["task"], m["horizon_h"]) for m in registry.all_models() if m["trained"]}
    assert trained == {("level", 24)}


def test_card_reports_the_test_result_beside_the_no_change_baseline():
    t = card()["test"]
    for part in (t["primary"], t["primary"]["near_warning"], t["unseen_stations"], t["datum_consistent"]):
        assert part["mae"] > 0 and part["mae_persistence"] > 0 and part["n"] > 1000
    e = registry.model_status("level", 24)["evaluation"]
    assert e["groups"][0]["skill"] == pytest.approx(1 - e["groups"][0]["mae"] / e["groups"][0]["mae_persistence"])
    assert 0 < e["r2_of_change"] < 0.2                      # never advertised through the meaningless R2 of absolute levels


def test_no_input_identifies_the_gauge_or_the_period():
    banned = {"gauge_id", "latitude", "longitude", "level_m", "level_max_30d_m", "issue_year", "level_readings_30d", "level_quality_worst_30d"}
    assert not banned & set(card()["features"])


# ---------------------------------------------------------------- features
def _raw(levels, ref="A"):
    d = pd.date_range("2005-07-01", periods=len(levels), freq="D").strftime("%Y-%m-%d")
    s = pd.Series(levels, dtype=float)
    return pd.DataFrame({"gauge_id": "1", "issue_date": d, "level_m": s, "level_change_1d_m": s.diff(), "qc_datum_reference": ref})


def _sub(rows):
    return pd.DataFrame(rows, columns=["gauge_id", "obs_time", "level_m", "datum_reference"])


def test_history_never_reads_the_future():
    a = _raw(np.arange(40.0)); b = _raw(np.arange(40.0)); b.loc[35:, ["level_m", "level_change_1d_m"]] = 999.0
    fa, fb = add_history(a, _sub([])), add_history(b, _sub([]))
    cols = ["prev_change_1d_m", "abs_change_mean_7d_m", "abs_change_mean_30d_m"]
    pd.testing.assert_frame_equal(fa.loc[:34, cols], fb.loc[:34, cols])


def test_subdaily_change_needs_the_exact_reading_and_the_same_datum():
    raw = _raw([10.0, 12.0, 13.0])
    out = add_history(raw, _sub([("1", "2005-07-01T18:00:00+05:30", 11.0, "A"), ("1", "2005-07-02T18:00:00+05:30", 11.0, "B"),
                                 ("1", "2005-07-01T18:30:00+05:30", 5.0, "A")]))
    v = out["change_since_1800_m"].tolist()
    assert np.isnan(v[0]) and v[1] == pytest.approx(1.0) and np.isnan(v[2])          # missing; 12 - 11; other datum


# ---------------------------------------------------------------- the training table's content checksum
def test_content_checksum_ignores_the_build_time_but_not_the_data(tmp_path):
    from backend.forecast.pipeline.level_batch import table_content_sha256
    base = pd.DataFrame({"gauge_id": ["1", "2"], "issue_date": ["2005-07-01", "2005-07-02"], "level_m": [3.5, np.nan], "prov_built_at": "2026-12-04T06:52:31+00:00"})
    def h(df, name):
        p = tmp_path / name; df.to_parquet(p, index=False); return table_content_sha256(p), hashlib.sha256(p.read_bytes()).hexdigest()
    a, fa = h(base, "a.parquet")
    b, fb = h(base.assign(prov_built_at="2026-12-08T14:08:03+00:00"), "b.parquet")
    assert a == b and fa != fb                                                    # same data, different build time
    assert h(base.assign(level_m=[3.5, 0.0]), "c.parquet")[0] != a                # missing is not zero
    assert h(base.assign(level_m=[3.51, np.nan]), "d.parquet")[0] != a
    assert h(pd.concat([base, base.iloc[[0]]]), "e.parquet")[0] != a               # an extra row
    assert h(base.rename(columns={"level_m": "level_x"}), "f.parquet")[0] != a


# ---------------------------------------------------------------- without river data nothing is predicted or invented
def test_without_observations_there_is_no_prediction():
    r = client.post("/forecast/level", json={"gauge_id": "739", "issue_time": "2019-08-05T08:00:00+05:30", "horizon_h": 24})
    assert r.status_code == 503 and r.json()["prediction"] is None and r.json()["code"] == "observations_unavailable"


def test_replay_without_observations_keeps_the_event_and_says_why():
    j = client.get("/replay/events/739-75").json()
    assert j["readings"] == [] and j["readings_unavailable_reason"] and j["peak_level_m"] == 40.92
    assert j["disclaimer"].startswith("Illustration only — not a flood simulation.")
    assert client.get("/replay/events/nope").status_code == 400
    assert client.get("/replay/events/739-9999").status_code == 404


# ---------------------------------------------------------------- with the installed delivery
CHILD = r"""
import datetime as dt, json, sys
import numpy as np, pandas as pd
from fastapi.testclient import TestClient
from backend.main import app
from backend.forecast import level_model as LM
c = TestClient(app); out = {}
def post(g, d, h=24, **k):
    r = c.post("/forecast/level", json={"gauge_id": g, "issue_time": d + "T08:00:00+05:30", "horizon_h": h, **k}); j = r.json()
    return [r.status_code, j.get("code"), (j.get("prediction") or {}).get("level_m"), j.get("recorded_level_m"), j.get("in_sample")]
out["ok"] = post("739", "2019-08-06"); out["again"] = post("739", "2019-08-06"); out["fit_year"] = post("739", "2015-08-05")
out["missing"] = post("739", "1985-08-05"); out["no_rain"] = post("739", "2025-08-05"); out["untrained"] = post("739", "2019-08-06", 48)
out["scenario"] = post("739", "2019-08-06", mode="scenario"); out["wrong_time"] = c.post("/forecast/level", json={"gauge_id": "739", "issue_time": "2019-08-06T08:30:00+05:30", "horizon_h": 24}).status_code
e = LM._gauge_eligibility("739"); LM._gauge_eligibility.cache_clear()
orig = LM._gauge_eligibility
LM._gauge_eligibility = lambda g: e.assign(datum_status=e["datum_status"].where(e["date"] != "2019-08-06", "mixed_within_day"))
out["datum"] = post("739", "2019-08-06"); LM._gauge_eligibility = orig
man = LM.observations.readings("739")
bad = man.assign(quality=man["quality"].where(man["obs_date"].astype(str) != "2019-08-06", "suspect"))
real = LM.observations.readings; LM.observations.readings = lambda g: bad
out["suspect"] = post("739", "2019-08-06"); LM.observations.readings = real
ev = c.get("/replay/events/739-75").json()
raw = pd.concat([pd.read_parquet(f"data/cwc/validated/{f}.parquet", columns=["gauge_id", "obs_time", "level_m"], filters=[("gauge_id", "==", "739"), ("obs_date", ">=", ev["window"]["from"]), ("obs_date", "<=", ev["window"]["to"])]) for f in ("observations", "hourly_observations")])
known = dict(zip(raw["obs_time"], raw["level_m"]))
out["replay"] = [len(ev["readings"]), all(x["level_m"] == known[x["time"]] for x in ev["readings"]), len(known)]
out["unavailable"] = bool(c.get("/replay/events/1010-2").json()["readings_unavailable_reason"])
try:
    T = pd.read_parquet("data/derived/level_24h.parquet")
except FileNotFoundError:
    T = None
if T is not None:
    from backend.forecast.pipeline.level_history import add_history, load_subdaily
    from backend.forecast.config import CWC_VALIDATED
    g = T[T["gauge_id"].isin(["739", "372", "679"])]
    g = add_history(g, load_subdaily(CWC_VALIDATED / "hourly_observations.parquet", ["739", "372", "679"]))
    s = g[g["status"] == "valid"].sample(24, random_state=3); F = LM.FEATURE_SETS["recent_static"]
    A = LM.design_matrix(s, F).to_numpy()
    B = np.vstack([LM.design_matrix(LM.raw_row(a, dt.date.fromisoformat(str(b)[:10])), F).to_numpy() for a, b in zip(s["gauge_id"], s["issue_date"])])
    out["parity"] = bool(np.allclose(A, B, atol=1e-4, equal_nan=True))
print("RESULT" + json.dumps(out))
"""


@pytest.fixture(scope="module")
def real():
    env = {**os.environ, "TERRASENSE_CWC_DIR": str(DATA), "PYTHONUTF8": "1"}
    p = subprocess.run([sys.executable, "-c", CHILD], cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8", timeout=1800)   # reads the full CWC data; slow on a busy laptop
    assert "RESULT" in p.stdout, p.stderr[-3000:]
    return json.loads(p.stdout.split("RESULT", 1)[1])


@needs_data
def test_real_prediction_and_its_outcome(real):
    status, _, pred, recorded, in_sample = real["ok"]
    assert status == 200 and abs(pred - 33.48) < 3 and recorded == 34.75 and in_sample is False
    assert real["again"] == real["ok"]                       # deterministic
    assert real["fit_year"][0] == 200 and real["fit_year"][4] is True


@needs_data
@pytest.mark.parametrize("case,code,status", [("missing", "no_issue_reading", 422), ("no_rain", "rainfall_unavailable", 422), ("datum", "datum_inconsistent", 422),
                                              ("suspect", "issue_reading_not_good", 422), ("scenario", "scenario_not_supported", 422), ("untrained", "model_not_trained", 503)])
def test_refusals_never_carry_a_number(real, case, code, status):
    assert real[case][:3] == [status, code, None]


@needs_data
def test_wrong_issue_time_is_refused(real):
    assert real["wrong_time"] == 422


@needs_data
def test_replay_returns_exactly_the_recorded_readings(real):
    n, same, total = real["replay"]
    assert n == total > 200 and same
    assert real["unavailable"]


@needs_data
def test_training_and_serving_build_identical_features(real):
    if "parity" not in real:
        pytest.skip("data/derived/level_24h.parquet not built")
    assert real["parity"]


# ---------------------------------------------------------------- danger level shown beside a prediction (display only)
TH_739 = pd.DataFrame({"gauge_id": ["739", "739"], "warning_level_m": [37.0, 37.44], "danger_level_m": [38.0, 38.36],
                       "effective_from": ["1980-01-01", "2010-01-01"], "effective_to": ["2009-12-31", None]})


@pytest.mark.parametrize("table,issue,warning,expected", [
    (TH_739, "2014-08-25", 37.44, 38.36),                        # the level in force on the issue date
    (TH_739, "2005-08-25", 37.0, 38.0),                          # an older date gets the older value, never the latest
    (TH_739, "2014-08-25", None, None),                          # warning not comparable (datum/threshold rules) -> none
    (TH_739.drop(columns="danger_level_m"), "2014-08-25", 37.44, None),   # no danger column
    (TH_739.assign(danger_level_m=[38.0, None]), "2014-08-25", 37.44, None),  # no value for that period
    (None, "2014-08-25", 37.44, None),                           # no thresholds table
])
def test_danger_level_in_force(monkeypatch, table, issue, warning, expected):
    from datetime import date
    monkeypatch.setattr(LM.observations, "thresholds", lambda *a, **k: table)
    assert LM.danger_in_force("739", date.fromisoformat(issue), warning) == expected
