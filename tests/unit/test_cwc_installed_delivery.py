"""Checks of the REAL CWC delivery installed in data/cwc/ (skipped when none is installed). Read-only."""
import hashlib
import json
import pathlib
import sys

import pandas as pd
import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
VAL = ROOT / "data" / "cwc" / "validated"
REP = VAL / "VALIDATION_REPORT.json"
pytestmark = pytest.mark.skipif(not REP.exists(), reason="no CWC delivery installed in data/cwc/validated")


@pytest.fixture(scope="module")
def report():
    return json.loads(REP.read_text(encoding="utf-8"))


def test_installed_delivery_passed_is_real_and_hash_intact(report):
    from backend.forecast import observations
    assert report["passed"] and not report["test_fixture"] and report["training_approved"] is False
    for name, h in report["files"].items():
        if "validated_sha256" in h:
            assert hashlib.sha256((VAL / name).read_bytes()).hexdigest() == h["validated_sha256"], name
    assert observations.status(VAL)["available"] is True
    assert "NWDP" in json.loads((VAL / "delivery.json").read_text(encoding="utf-8"))["source"]


def test_installed_delivery_covers_137_gauges_and_lists_18_unavailable(report):
    st = pd.read_csv(VAL / "stations.csv", dtype=str)
    assert len(st) == 137 and len(report["stats"]["gauges_missing_from_delivery"]) == 18
    assert st.loc[st["gauge_id"] == "679", "datum_changes"].str.startswith("UNRESOLVED").all()


def test_installed_primary_readings_are_exact_0800_manual_only():
    ob = pd.read_parquet(VAL / "observations.parquet", columns=["obs_time", "stream", "reading_type"])
    assert ob["obs_time"].str.slice(11, 19).eq("08:00:00").all() and (ob["stream"] == "manual").all()
    hr = pd.read_parquet(VAL / "hourly_observations.parquet", columns=["obs_time", "stream"])
    assert not hr["obs_time"].str.slice(11, 19).eq("08:00:00").any() and (hr["stream"] == "manual").all()
    tl = pd.read_parquet(VAL / "telemetry_observations.parquet", columns=["stream"])
    assert (tl["stream"] == "telemetry").all()


def test_installed_readiness_has_four_independent_entries_never_approved(report):
    tr = report["training_readiness"]
    assert set(tr) == {"occurrence_24h", "occurrence_48h", "level_24h", "level_48h"}
    for k, v in tr.items():
        assert v["training_approved"] is False and v["status"] in ("blocked", "requirements_met_pending_review")
        assert v["review_notes"] and v["counts"]["candidate_samples"] > 0
        if v["task"] == "occurrence":
            c = v["counts"]
            assert c["positive"] + c["negative"] + c["unknown"] + c["labelled_but_no_rainfall"] == c["candidate_samples"]
        else:
            assert "Not the maximum level" in v["target"]
