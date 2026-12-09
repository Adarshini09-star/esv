"""CWC NWDP integration and the 08:00 IST forecasting configuration (3 December 2026).

Every reading in this file is a TEST FIXTURE built in memory for invented stations ('teststation-a') or for gauge ids
used only as keys; none is a CWC observation. The real delivery is checked by the validator, not by these tests.
The 15 required cases are marked R1..R15.
"""
import hashlib
import json
import pathlib
import shutil
import sys

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from backend.forecast import issue_time as IT, readiness, splits, targets                # noqa: E402
from backend.forecast.config import ARTIFACTS, ISSUE_TIME_OF_DAY_IST, RAIN_LAG_DAYS       # noqa: E402
from backend.forecast.cwc import eligibility as EL, nwdp                                 # noqa: E402
from backend.forecast.cwc.validate import publish, validate                              # noqa: E402
from backend.forecast.labels import occurrence_label, training_label                     # noqa: E402
import backend.main as main                                                              # noqa: E402

client = TestClient(main.app)
GM = pd.DataFrame({"gauge_id": ["739"], "st_lower": ["teststation-a"], "CWC_Station_variants": ["TESTSTATION-A"],
                   "CWC_River": ["test"], "CWC_Lat": [21.2111], "CWC_Lon": [86.1206]})


# ------------------------------------------------------------------ fixture builders
def raw(rows, stream="manual"):
    """Raw-extract rows: (time 'DD-MM-YYYY HH:MM', value text[, rl_zero, msl])."""
    out = []
    for r in rows:
        t, v = r[0], r[1]
        rl, msl = (r[2], r[3]) if len(r) > 2 else ("30.0000", "30.00")
        out.append({"st_lower": "teststation-a", "rl_zero_raw": rl, "msl_raw": msl, "time_raw": t, "value_raw": v, "source_file": f"test_{stream}.csv"})
    return pd.DataFrame(out)


def built(rows, stream="manual"):
    c = {}
    a = nwdp.to_gauges(nwdp.clean_stream(raw(rows, stream), stream, c), GM)
    a["reading_type"] = np.where((a["t"].dt.hour == 8) & (a["t"].dt.minute == 0), "single_reading", "hourly")
    return a, c


def daily(day0, n, value=36.0, hours=(8,), q="good", gauge="739", skip=(), ref="rl_zero=30.0000;msl=30.0000"):
    """Manual-style readings (contract columns) for n days from day0 at the given hours; days in `skip` absent."""
    rows = []
    for i, d in enumerate(pd.date_range(day0, periods=n, freq="D")):
        if i in skip:
            continue
        for h in hours:
            rows.append({"gauge_id": gauge, "obs_time": f"{d:%Y-%m-%d}T{h:02d}:00:00+05:30", "obs_date": f"{d:%Y-%m-%d}",
                         "level_m": value + 0.01 * i, "quality": q, "reading_type": "single_reading" if h == 8 else "hourly",
                         "datum_reference": ref})
    return pd.DataFrame(rows)


def elig(ob, expected=1, refs=None, th_warning=37.44, datum_changes="none known"):
    days = sorted(ob["obs_date"].unique())
    if refs:
        days = sorted(set(days) | set(refs))
    av = pd.DataFrame({"gauge_id": "739", "date": days, "readings_expected": expected,
                       "readings_received": [int(((ob["obs_date"] == d) & ob["level_m"].notna()).sum()) for d in days]})
    if refs is not None:
        av["datum_reference"] = [refs.get(d, "rl_zero=30.0000;msl=30.0000") for d in days]
    th = pd.DataFrame({"gauge_id": ["739"], "warning_level_m": [th_warning], "effective_from": ["1980-01-01"], "effective_to": [""]})
    st = pd.DataFrame({"gauge_id": ["739"], "datum_changes": [datum_changes]})
    return EL.build(ob, av, th, st), th


def iped(gauge="739", start="2004-01-01", end="2023-12-31"):
    d = pd.date_range(start, end, freq="D")
    return pd.DataFrame({"gauge_id": gauge, "date": d, "pcp_mean_mm": 1.0})


def pairs(ob, e, h, other=None, rain=True, warnings=None):
    return targets.scheduled_pairs(ob, e, h, other, iped() if rain else None, warnings or {"739": 37.44}).set_index("issue_date")


# ------------------------------------------------------------------ R1 exact 08:00 Manual selection
def test_r1_exact_0800_manual_observation_selection():
    a, c = built([("05-08-2014 08:00", "36.10"), ("05-08-2014 08:30", "36.40"), ("05-08-2014 13:00", "36.20"),
                  ("06-08-2014 08:30", "36.50")])
    single = a[a["reading_type"] == "single_reading"]
    assert single["obs_time"].tolist() == ["2014-08-05T08:00:00+05:30"] and single["level_m"].tolist() == [36.10]   # never averaged with 08:30
    assert c["hour8_readings_by_minute"] == {"0": 1, "30": 2}
    e = targets.exact_0800(a)
    assert e["date"].tolist() == ["2014-08-05"] and e["level_m"].tolist() == [36.10]       # 06-08 has only 08:30: no 08:00 reading


# ------------------------------------------------------------------ R2 Telemetry 08:30 never relabelled
def test_r2_telemetry_0830_is_not_an_exact_0800_reading():
    a, c = built([("05-08-2021 07:30", "36.0"), ("05-08-2021 08:30", "36.3"), ("05-08-2021 09:30", "36.4")], stream="telemetry")
    assert (a["obs_time"] == "2021-08-05T08:30:00+05:30").sum() == 1 and (a["stream"] == "telemetry").all()
    assert targets.exact_0800(a).empty                                                        # nothing at 08:00:00
    assert c["off_hour_readings"] == 3


# ------------------------------------------------------------------ R3 / R4 exact date joins
def test_r3_24h_target_is_the_next_days_0800_reading():
    ob = daily("2005-08-01", 5)
    e, _ = elig(ob)
    p = pairs(ob, e, 24)
    r = p.loc["2005-08-02"]
    assert r["status"] == "valid" and r["origin_time"].startswith("2005-08-02T08:00") and r["target_time"].startswith("2005-08-03T08:00")
    assert r["target_level_m"] == pytest.approx(36.02) and r[targets.TARGET_NAME] == pytest.approx(36.02) and r["horizon_h"] == 24


def test_r4_48h_target_is_the_0800_reading_two_days_later():
    ob = daily("2005-08-01", 5)
    e, _ = elig(ob)
    r = pairs(ob, e, 48).loc["2005-08-02"]
    assert r["status"] == "valid" and r["target_time"].startswith("2005-08-04T08:00") and r["target_level_m"] == pytest.approx(36.03)


# ------------------------------------------------------------------ R5 missing dates never create false pairs
def test_r5_missing_calendar_dates_never_create_pairs():
    ob = daily("2005-08-01", 10, skip=(2, 3, 4))           # 08-03 .. 08-05 absent
    e, _ = elig(ob)
    p24, p48 = pairs(ob, e, 24), pairs(ob, e, 48)
    assert p24.loc["2005-08-02", "exclusion_reason"] == "target_missing"          # a row shift would have paired it with 08-06
    assert p48.loc["2005-08-02", "exclusion_reason"] == "target_missing"
    assert p48.loc["2005-08-01", "exclusion_reason"] == "target_missing"
    assert p24.loc["2005-08-06", "status"] == "valid" and p24.loc["2005-08-06", "target_time"].startswith("2005-08-07")
    assert "shift(" not in pathlib.Path(targets.__file__).read_text(encoding="utf-8").replace("never by shifting rows", "")


# ------------------------------------------------------------------ R6 stream switching rejected
def test_r6_manual_to_telemetry_switch_is_rejected():
    ob = daily("2005-08-01", 5, skip=(2,))
    tel = daily("2005-08-03", 1, value=37.0).assign(reading_type="hourly")      # only Telemetry has 08-03 08:00
    all_days = {f"2005-08-0{i}": "rl_zero=30.0000;msl=30.0000" for i in range(1, 6)}
    e, _ = elig(ob, refs=all_days)                                                # availability lists 08-03 with 0 Manual readings
    p = pairs(ob, e, 24, other=tel)
    assert p.loc["2005-08-02", "exclusion_reason"] == "stream_mismatch" and pd.isna(p.loc["2005-08-02", targets.TARGET_NAME])
    assert p.loc["2005-08-03", "exclusion_reason"] == "stream_mismatch"           # origin only in Telemetry
    assert (p["stream"] == "manual").all()


# ------------------------------------------------------------------ R7 suspect excluded
def test_r7_suspect_quality_is_excluded_at_origin_and_target():
    ob = daily("2005-08-01", 5)
    ob.loc[ob["obs_date"] == "2005-08-03", "quality"] = "suspect"
    e, _ = elig(ob)
    p = pairs(ob, e, 24)
    assert p.loc["2005-08-02", "exclusion_reason"] == "target_quality" and p.loc["2005-08-03", "exclusion_reason"] == "origin_quality"
    a, c = built([("05-08-2014 08:00", "36.1"), ("05-08-2014 08:00", "36.9"), ("06-08-2014 08:00", "-999"), ("07-08-2014 08:00", "9999")])
    q = dict(zip(a["obs_date"], a["quality"]))
    assert q == {"2014-08-05": "suspect", "2014-08-06": "missing", "2014-08-07": "suspect"}     # conflicting duplicate, sentinel, out of bounds
    assert a.loc[a["obs_date"] == "2014-08-06", "level_m"].isna().all() and "raw value(s): -999" in a.loc[a["obs_date"] == "2014-08-06", "remark"].iloc[0]


def test_r7b_handover_suspect_flag_and_implausible_levels_mark_readings_suspect():
    a, c = built([("05-08-2014 08:00", "36.1"), ("06-08-2014 08:00", "36.2"), ("07-08-2014 08:00", "120.0")])
    flags = pd.DataFrame({"GaugeID": ["INDOFLOODS-gauge-739"], "date": ["2014-08-06"], "source_type": ["manual"], "quality_flag": ["SUSPECT_DATUM_OR_SPIKE"]})
    a = nwdp.apply_handover_flags(a, flags, c)
    a = nwdp.apply_plausibility(a, pd.read_csv(ARTIFACTS / "station_catalog.csv", dtype={"gauge_id": str}), c, "manual")
    assert dict(zip(a["obs_date"], a["quality"])) == {"2014-08-05": "good", "2014-08-06": "suspect", "2014-08-07": "suspect"}
    assert a["level_m"].tolist() == [36.1, 36.2, 120.0]                          # nothing shifted or replaced


# ------------------------------------------------------------------ R8 datum changes rejected
def test_r8_datum_changes_are_rejected():
    ob = daily("2005-08-01", 5, hours=range(24))
    refs = {d: ("rl_zero=30.0000;msl=30.0000" if d < "2005-08-04" else "rl_zero=29.0000;msl=30.0000") for d in ob["obs_date"].unique()}
    e, th = elig(ob, expected=24, refs=refs, datum_changes=nwdp.PER_DAY_NOTE + "a -> b")
    assert (e["datum_status"] == "ok").all()
    p = pairs(ob[ob["reading_type"] == "single_reading"], e, 24)
    assert p.loc["2005-08-03", "exclusion_reason"] == "datum" and p.loc["2005-08-02", "status"] == "valid"
    lab = occurrence_label(ob, e, th, "739", "2005-08-03T08:00:00+05:30", 24)
    assert lab.status == "unknown" and any("datum reference changes" in r for r in lab.reasons)
    assert occurrence_label(ob, e, th, "739", "2005-08-01T08:00:00+05:30", 24).status == "negative"
    a, c = built([("05-08-2014 08:00", "36.1", "30.0000", "30.00"), ("05-08-2014 13:00", "36.1", "29.0000", "30.00")])
    assert (a["quality"] == "suspect").all() and c["readings_on_datum_mixed_days"] == 2      # two datum records in one day


def test_r8b_gauge_679_has_an_unresolved_datum_and_no_warning_labels():
    a, _ = built([("05-08-2014 08:00", "36.1")])
    a["gauge_id"] = "679"
    gm = GM.assign(gauge_id="679")
    st, th = nwdp.stations_and_thresholds(a.assign(day_datum="rl_zero=30.0000;msl=30.0000"), gm,
                                          pd.read_csv(ARTIFACTS / "station_catalog.csv", dtype={"gauge_id": str}))
    assert st["datum_changes"].iloc[0].startswith("UNRESOLVED")
    assert EL.datum_status_by_gauge(st) == {"679": "unresolved"}


# ------------------------------------------------------------------ R9 alias stations grouped
def test_r9_duplicate_physical_stations_are_grouped():
    cat = pd.read_csv(ARTIFACTS / "station_catalog.csv", dtype=str).set_index("gauge_id")
    assert cat.loc["208", "station_group"] == cat.loc["294", "station_group"]
    assert cat.loc["562", "station_group"] == cat.loc["636", "station_group"]
    held = splits.holdout_groups(cat["station_group"])
    for a, b in (("208", "294"), ("562", "636")):
        assert (cat.loc[a, "station_group"] in held) == (cat.loc[b, "station_group"] in held)      # both in train or both held out
        assert cat.loc[a, "holdout_unseen_gauge"] == cat.loc[b, "holdout_unseen_gauge"]
    g = readiness.station_groups()
    assert g["208"] == g["294"] and g["562"] == g["636"]


# ------------------------------------------------------------------ R10 IPED after 2023
def test_r10_no_rainfall_after_2023_is_marked_not_invented():
    ob = daily("2023-12-28", 8)
    e, _ = elig(ob)
    p = pairs(ob, e, 24)
    assert p.loc["2023-12-29", "status"] == "valid" and p.loc["2023-12-29", "rainfall_available"]
    late = p.loc["2024-01-03"]                                                        # newest usable IPED day 2024-01-01
    assert not late["rainfall_available"] and late["exclusion_reason"] == "rainfall_unavailable" and late["stage_only_valid"]
    assert pd.isna(late[targets.TARGET_NAME])
    assert RAIN_LAG_DAYS == 2 and p.loc["2024-01-01", "rainfall_available"]           # uses IPED day 2023-12-30


# ------------------------------------------------------------------ R11 / R12 labels with hourly coverage
def test_r11_positive_negative_and_unknown_labels():
    ob = daily("2005-08-01", 6, hours=range(24))
    ob.loc[(ob["obs_date"] == "2005-08-05") & (ob["obs_time"].str.contains("T14:")), "level_m"] = 38.0   # above warning 37.44
    e, th = elig(ob, expected=24)
    assert occurrence_label(ob, e, th, "739", "2005-08-01T08:00:00+05:30", 24).status == "negative"
    assert occurrence_label(ob, e, th, "739", "2005-08-05T08:00:00+05:30", 24).status == "positive"      # 14:00 on 08-05 is in the window
    assert occurrence_label(ob, e, th, "739", "2005-08-04T08:00:00+05:30", 24).status == "negative"      # window ends 08:00 on 08-05
    assert occurrence_label(ob, e, th, "739", "2005-08-06T08:00:00+05:30", 24).status == "unknown"      # 08-07 not observed


def test_r12_incomplete_windows_never_become_negative():
    ob = daily("2005-08-01", 4, hours=range(24))
    ob = ob[~((ob["obs_date"] == "2005-08-02") & ob["obs_time"].str.contains("T03:"))]                  # one hour missing
    e, th = elig(ob, expected=24)
    lab = occurrence_label(ob, e, th, "739", "2005-08-01T08:00:00+05:30", 24)
    assert lab.status == "unknown" and any("23 of 24" in r for r in lab.reasons)
    with pytest.raises(ValueError, match="never negative"):
        training_label(lab)
    s = readiness.assess_samples(ob, e, 24).set_index(["gauge_id", "issue_date"])
    assert s.loc[("739", "2005-08-01"), "occurrence"] == "unknown" and s.loc[("739", "2005-08-01"), "f_missing"]
    syn = daily("2005-08-01", 4, hours=(8, 13, 18))                                 # dry-season synoptic readings only
    e2, th2 = elig(syn, expected=24)
    assert occurrence_label(syn, e2, th2, "739", "2005-08-01T08:00:00+05:30", 24).status == "unknown"


# ------------------------------------------------------------------ R13 issue time
@pytest.mark.parametrize("value,ok", [
    ("2014-08-05T08:00:00+05:30", True), ("2014-08-05T02:30:00Z", True),
    ("2014-08-05T08:30:00+05:30", False), ("2014-08-05T03:00:00Z", False), ("2014-08-05T08:00:00", False),
    ("2014-08-05", False), ("2014-08-05T08:00:01+05:30", False), ("2014-08-05T07:59:00+05:30", False)])
def test_r13_invalid_issue_timestamps_are_rejected(value, ok):
    assert ISSUE_TIME_OF_DAY_IST.strftime("%H:%M") == "08:00"
    if ok:
        assert IT.validate(value).isoformat() == "2014-08-05T08:00:00+05:30"
    else:
        with pytest.raises(IT.IssueTimeError):
            IT.validate(value)
    r = client.post("/forecast/level", json={"gauge_id": "739", "issue_time": value, "horizon_h": 24})
    assert r.status_code == (503 if ok else 422) and r.json().get("prediction") is None
    if ok:
        assert r.json()["issue_time"] == "2014-08-05T08:00:00+05:30"


# ------------------------------------------------------------------ R14 frozen models
FROZEN = {
    "backend/v2/artifacts/xgb_temporal.pkl": "10c5d9bb9f65d0cbc307be8ed5f432b44f67ef6b50548edace8e0782cb73cd57",
    "backend/v2/artifacts/feature_order.json": "b98e49ca2f397463bdbf6f410acd694cdddae3df7098486f7c9f57aef4511452",
    "backend/v2/artifacts/v2_meta.json": "0295cd3f3c89ecbd3a29ac1c3b4c7e17ba2320c21f64b3356136ebee81e15d6f",
    "backend/v2/artifacts/reference_predictions.csv": "18d3ecc9038f89f4e5978102f4b168c83ecb2703167a589101bf0dc4bee072ae",
    "backend/v2/service.py": "20fac59092c46195075b3ba3af67cb964bc6470cab82e4a4fb149adf06abeaf6",
    "backend/research/data/model/lr_setC_frozen.joblib": "89222322198152f635afb826cff8a7b7324f3e5702df9f933e2087aa088f94e2",
    "backend/models/flood_model.joblib": "ffe2404a289654f386c6da74ad562c5c8d649ceb2cac023acaf00a04adba56a1",
}


@pytest.mark.parametrize("path,sha", FROZEN.items())
def test_r14_frozen_model_files_are_unchanged(path, sha):
    assert hashlib.sha256((ROOT / path).read_bytes()).hexdigest() == sha
    if path.endswith("feature_order.json"):
        assert len(json.loads((ROOT / path).read_text(encoding="utf-8"))) == 170


def test_r14b_only_the_24h_level_model_is_trained_and_legacy_still_quarantined():
    from backend.forecast import registry
    assert [(m["task"], m["horizon_h"]) for m in registry.all_models() if m["trained"]] == [("level", 24)]
    assert client.get("/ml/metrics").status_code == 410


# ------------------------------------------------------------------ R15 four independent readiness results
def test_r15_four_readiness_results_are_calculated_independently():
    ob = daily("2005-07-01", 40, hours=range(24))
    ob.loc[(ob["obs_date"] == "2005-07-20") & ob["obs_time"].str.contains("T14:"), "level_m"] = 38.0
    e, th = elig(ob, expected=24)
    r = readiness.assess(ob, e, validated_real=True, test_fixture=False, groups={"739": "s739"}, iped=iped(), warnings={"739": 37.44},
                         manual_0800=ob[ob["reading_type"] == "single_reading"])
    assert list(r) == ["occurrence_24h", "level_24h", "occurrence_48h", "level_48h"]
    for h in (24, 48):
        smp = readiness.assess_samples(ob, e, h)
        assert r[f"occurrence_{h}h"]["counts"]["positive"] == int((smp["occurrence"] == "positive").sum())
        assert r[f"occurrence_{h}h"]["counts"]["negative"] == int((smp["occurrence"] == "negative").sum())
        pr = targets.scheduled_pairs(ob[ob["reading_type"] == "single_reading"], e, h, None, iped(), {"739": 37.44})
        assert r[f"level_{h}h"]["counts"]["usable"] == int((pr["status"] == "valid").sum())
    assert r["occurrence_24h"]["counts"] != r["occurrence_48h"]["counts"]
    assert r["level_24h"]["counts"] != r["level_48h"]["counts"]
    assert all(v["training_approved"] is False for v in r.values())


# ------------------------------------------------------------------ builder and Parquet delivery end to end
def test_builder_availability_requires_24_hourly_readings():
    a, _ = built([(f"05-08-2014 {h:02d}:00", "36.0") for h in range(24)] + [("05-08-2014 08:30", "36.0"),
                 ("06-08-2014 08:00", "36.1"), ("06-08-2014 13:00", "36.1"), ("06-08-2014 18:00", "36.1"), ("08-08-2014 08:00", "36.2")])
    av = nwdp.availability(a).set_index("date")
    assert av.loc["2014-08-05", ["readings_expected", "readings_received"]].tolist() == [25, 25]      # 24 hours + one 08:30
    assert av.loc["2014-08-06", ["readings_expected", "readings_received"]].tolist() == [24, 3]
    assert av.loc["2014-08-07", "readings_received"] == 0                                              # absent day listed, not skipped


def test_parquet_delivery_validates_and_publishes_byte_identical(tmp_path):
    rec = tmp_path / "received"; rec.mkdir()
    ob = daily("2005-08-01", 4, hours=range(24))
    ob = ob.assign(cwc_station_code="NWDP:teststation-a", quality_source="", remark="", stream="manual")
    ob[ob["reading_type"] == "single_reading"].to_parquet(rec / "observations.parquet", index=False)
    ob[ob["reading_type"] == "hourly"].to_parquet(rec / "hourly_observations.parquet", index=False)
    pd.DataFrame({"gauge_id": "739", "date": sorted(ob["obs_date"].unique()), "readings_expected": 24, "readings_received": 24,
                  "missing_reason": "", "datum_reference": "rl_zero=30.0000;msl=30.0000"}).to_parquet(rec / "availability.parquet", index=False)
    pd.DataFrame({"gauge_id": ["739"], "cwc_station_code": ["NWDP:teststation-a"], "station_name": ["Test"], "datum": ["test datum"],
                  "datum_changes": ["none known"]}).to_csv(rec / "stations.csv", index=False)
    pd.DataFrame({"gauge_id": ["739"], "cwc_station_code": ["NWDP:teststation-a"], "warning_level_m": [37.44], "datum": ["test datum"],
                  "effective_from": ["1980-01-01"], "effective_to": [""]}).to_csv(rec / "thresholds.csv", index=False)
    json.dump({"source": "TEST FIXTURE", "licence": "none", "delivered_on": "2026-12-03", "period": "test"}, open(rec / "delivery.json", "w"))
    rep, tables = validate(rec, allow_test_fixture=True)
    assert rep.passed, rep.errors
    assert rep.stats["formats"]["hourly_observations.csv"] == "parquet"
    val = tmp_path / "validated"; publish(rep, tables, rec, val)
    for f in ("observations.parquet", "hourly_observations.parquet", "availability.parquet"):
        assert (val / f).read_bytes() == (rec / f).read_bytes()
    rp = json.loads((val / "VALIDATION_REPORT.json").read_text(encoding="utf-8"))
    assert "gauge_day_eligibility.parquet" in rp["files"] and rp["training_approved"] is False
    assert all(v["status"] == "blocked" for v in rp["training_readiness"].values())              # a fixture never qualifies


def test_extract_script_keeps_raw_text_and_only_matched_stations(tmp_path):
    import subprocess
    src = tmp_path / "CWC_PREPROCESSING"; (src / "metadata").mkdir(parents=True); (src / "raw" / "manual").mkdir(parents=True)
    (src / "raw" / "telemetry").mkdir()
    pd.DataFrame({"GaugeID": ["INDOFLOODS-gauge-739"], "Matched": [True], "CWC_Station_lower": ["teststation-a"]}).to_csv(
        src / "metadata" / "station_matching_audit.csv", index=False)
    hdr = ("SlNo,Station,Agency,State LGD Code,State,District LGD Code,District,Tehsil,Block,Village,River,Basin,Tributary,Subtributary,"
           "SubSubtributary,Local River,Latitude,Longitude,Is_DischargeDataAvailable,RL_of_zeroGauge,MeanSeaLevel,Data Acquisition Time,"
           "River Water Level Manual Hourly (meter)\n")
    rows = ["1,TestStation-A,CWC,1,S,1,D,T,-,-,R,B,-,-,-,-,21.2,86.1,Yes,30.0000,30.00,05-08-2014 08:00,36.10\n",
            "2,OtherStation,CWC,1,S,1,D,T,-,-,R,B,-,-,-,-,21.2,86.1,Yes,30.0000,30.00,05-08-2014 08:00,99.00\n",
            "3,TestStation-A,CWC,1,S,1,D,T,-,-,R,B,-,-,-,-,21.2,86.1,Yes,30.0000,30.00,05-08-2014 08:30,-999\n"]
    (src / "raw" / "manual" / "rwl_manual_test.csv").write_text(hdr + "".join(rows) * 300)        # > 500 bytes
    out = tmp_path / "extract"
    script = ROOT / "backend" / "forecast" / "cwc" / "nwdp_extract.py"
    r = subprocess.run([sys.executable, str(script), str(src), str(out), "60"], capture_output=True, text=True)
    assert "ALL DONE" in r.stdout, r.stderr
    subprocess.run([sys.executable, str(script), "--merge", str(out)], check=True)
    m = pd.read_parquet(out / "cwc_manual_matched_raw.parquet")
    assert set(m["st_lower"]) == {"teststation-a"} and len(m) == 600
    assert set(m["value_raw"]) == {"36.10", "-999"} and set(m["time_raw"]) == {"05-08-2014 08:00", "05-08-2014 08:30"}    # text kept


def test_split_gap_still_separates_blocks_with_0800_issue_and_two_day_rain_lag():
    """Smallest check of the split rule after the change: the earliest data a first post-boundary sample reads must come
    after the latest data any pre-boundary sample reads (its 48 h target)."""
    from backend.forecast.config import LONGEST_FEATURE_WINDOW_DAYS, SPLIT_GAP_DAYS, HORIZONS_H
    for B in splits.boundaries():
        blk = splits.temporal_block(pd.Series(pd.date_range(B - pd.Timedelta(days=40), B + pd.Timedelta(days=40))))
        days = pd.date_range(B - pd.Timedelta(days=40), B + pd.Timedelta(days=40))
        last_before = days[(blk.values != "gap") & (days < B)].max()
        first_after = days[(blk.values != "gap") & (days >= B)].min()
        last_data_before = last_before + pd.Timedelta(hours=max(HORIZONS_H))                 # target of the last earlier sample
        first_data_after = first_after - pd.Timedelta(days=LONGEST_FEATURE_WINDOW_DAYS + RAIN_LAG_DAYS - 1)   # oldest rainfall day read
        assert first_data_after > last_data_before, (B, first_data_after, last_data_before)
        assert (first_data_after - last_data_before).days >= 26 and SPLIT_GAP_DAYS == 30


# ------------------------------------------------------------------ final audit (3 December 2026)
def test_exact_0800_requires_zero_seconds_and_zero_fraction():
    ob = pd.DataFrame({"gauge_id": "739", "level_m": [36.0, 36.1, 36.2, 36.3, 36.4], "quality": "good",
                       "obs_time": ["2005-08-01T08:00:00.000000+05:30", "2005-08-02T08:00:00.000001+05:30",
                                    "2005-08-03T08:00:01+05:30", "2005-08-04T08:00:00+05:30", "2005-08-05T02:30:00Z"]})
    e = targets.exact_0800(ob)
    assert e["date"].tolist() == ["2005-08-01", "2005-08-04", "2005-08-05"]     # .000001 and :01 rejected; 02:30Z = 08:00 IST
    a, _ = built([("05-08-2014 08:00", "36.1")])
    assert targets.exact_0800(a)["date"].tolist() == ["2014-08-05"]


def test_window_maximum_target_is_gone_and_nothing_can_train_on_it():
    import backend.forecast.labels as labels
    assert not hasattr(labels, "level_target") and not hasattr(labels, "LevelTargetResult")
    ob = daily("2005-08-01", 4, hours=range(24))
    e, _ = elig(ob, expected=24)
    smp = readiness.assess_samples(ob, e, 24)
    assert not {"level", "level_target_m"} & set(smp.columns)
    backend = ROOT / "backend"
    for f in backend.rglob("*.py"):
        src = f.read_text(encoding="utf-8")
        assert "level_target(" not in src and "water_level_max_m" not in src.replace("water_level_max_m / water_level_mean_m are never used", ""), f
    from backend.forecast import registry
    assert "Not the maximum level" in registry.TASKS["level"]["target"] and registry.TASKS["level"]["target_name"] == targets.TARGET_NAME
