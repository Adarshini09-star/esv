"""Phase 2 corrections: availability and eligibility validation, river-level quality policy, strict 08:00 IST issue
time, dated thresholds, and the occurrence-label eligibility contract.

Every reading below is a TEST FIXTURE built inside this file (imaginary values for gauge 739 or 'T1'); none is an
observation, none is written to data/cwc/, and the validator refuses such deliveries unless allow_test_fixture=True.
"""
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
from backend.forecast import issue_time as IT                                            # noqa: E402
from backend.forecast.cwc import eligibility as EL                                       # noqa: E402
from backend.forecast.cwc.validate import publish, validate                              # noqa: E402
from backend.forecast import observations                                                # noqa: E402
from backend.forecast.labels import label_many, occurrence_label, training_label         # noqa: E402
from backend.forecast.pipeline.levels import level_features, threshold_in_force          # noqa: E402
from backend.forecast.quality import QUALITY_POLICY, eligible_mask                       # noqa: E402
import backend.main as main                                                              # noqa: E402

client = TestClient(main.app)
IST8 = "T08:00:00+05:30"


# ================================================================ fixture builders (TEST FIXTURE values only)
def obs_rows(gauge, days, levels, qualities, time=IST8):
    out = []
    for d, lv, q in zip(days, levels, qualities):
        out.append({"gauge_id": gauge, "cwc_station_code": f"TEST-{gauge}", "obs_time": f"{d}{time}", "obs_date": d,
                    "level_m": "" if lv is None else f"{lv}", "reading_type": "single_reading", "quality": q,
                    "quality_source": "", "remark": ""})
    return pd.DataFrame(out)


def avail_rows(gauge, days, expected, received, reasons=None):
    reasons = reasons or [""] * len(days)
    return pd.DataFrame({"gauge_id": gauge, "date": days, "readings_expected": expected, "readings_received": received, "missing_reason": reasons})


def stations_df(gauge="739", datum_changes="none known"):
    return pd.DataFrame({"gauge_id": [gauge], "cwc_station_code": [f"TEST-{gauge}"], "station_name": ["Anandapur"], "river": ["Baitarni"],
                         "latitude": [21.2111], "longitude": [86.1206], "datum": ["test datum"], "datum_changes": [datum_changes], "station_type": ["river"]})


def thresholds_df(gauge="739", rows=(("37.44", "1990-01-01", ""),)):
    return pd.DataFrame([{"gauge_id": gauge, "cwc_station_code": f"TEST-{gauge}", "warning_level_m": w, "danger_level_m": "38.36",
                          "highest_flood_level_m": "", "datum": "test datum", "effective_from": f, "effective_to": t, "remark": ""} for w, f, t in rows])


def write_delivery(tmp, ob, av, st=None, th=None):
    r = tmp / "received"; r.mkdir(parents=True, exist_ok=True)
    json.dump({"source": "TEST FIXTURE for unit tests", "licence": "none: test fixture", "provided_to": "-", "delivered_on": "2026-12-01",
               "period": "test", "contact": "-", "notes": "not observations"}, open(r / "delivery.json", "w"))
    (st if st is not None else stations_df()).to_csv(r / "stations.csv", index=False)
    ob.to_csv(r / "observations.csv", index=False)
    av.to_csv(r / "availability.csv", index=False)
    (th if th is not None else thresholds_df()).to_csv(r / "thresholds.csv", index=False)
    return r


DAYS = ["2005-08-01", "2005-08-02", "2005-08-03", "2005-08-04"]


# ================================================================ 1. availability, counts, eligibility
def test_complete_delivery_builds_eligibility_and_is_training_ready_except_for_being_a_fixture(tmp_path):
    rep, tables = validate(write_delivery(tmp_path, obs_rows("739", DAYS, [36.0, 36.2, 36.4, 36.1], ["good"] * 4),
                                          avail_rows("739", DAYS, [1] * 4, [1] * 4)), allow_test_fixture=True)
    assert rep.passed, rep.errors
    e = tables["gauge_day_eligibility.csv"]
    assert len(e) == 4 and e["eligible_negative"].all() and (e["coverage_status"] == "complete").all()
    assert rep.stats["eligibility"]["eligible_negative"] == 4
    tr = rep.stats["training_readiness"]
    assert set(tr) == {"occurrence_24h", "occurrence_48h", "level_24h", "level_48h"}
    assert all(v["status"] == "blocked" and v["training_approved"] is False and "Test fixture: never real training data" in v["blockers"]
               for v in tr.values())


def test_every_day_of_the_observation_period_must_be_in_availability(tmp_path):
    ob = obs_rows("739", ["2005-08-01", "2005-08-04"], [36.0, 36.1], ["good", "good"])
    av = avail_rows("739", ["2005-08-01", "2005-08-04"], [1, 1], [1, 1])                 # 2nd and 3rd not represented
    rep, _ = validate(write_delivery(tmp_path, ob, av), allow_test_fixture=True)
    assert not rep.passed and any("not represented" in e for e in rep.errors)


def test_readings_without_an_availability_row_are_rejected(tmp_path):
    ob = obs_rows("739", DAYS[:2], [36.0, 36.1], ["good", "good"])
    rep, _ = validate(write_delivery(tmp_path, ob, avail_rows("739", DAYS[:1], [1], [1])), allow_test_fixture=True)
    assert not rep.passed and any("no availability row" in e for e in rep.errors)


@pytest.mark.parametrize("exp,rec,msg", [([1, 1], [2, 1], "exceeds readings_expected"), (["x", 1], [1, 1], "not whole numbers"),
                                         ([1, -1], [1, 0], "not whole numbers")])
def test_count_fields_are_checked(tmp_path, exp, rec, msg):
    ob = obs_rows("739", DAYS[:2], [36.0, 36.1], ["good", "good"])
    rep, _ = validate(write_delivery(tmp_path, ob, avail_rows("739", DAYS[:2], exp, rec)), allow_test_fixture=True)
    assert not rep.passed and any(msg in e for e in rep.errors), rep.errors


def test_inconsistent_counts_are_quarantined_not_trusted(tmp_path):
    ob = obs_rows("739", DAYS[:3], [36.0, 36.1, 36.2], ["good"] * 3)
    av = avail_rows("739", DAYS[:3], [1, 1, 1], [1, 0, 1])                              # declares 0 but a reading is present
    rep, tables = validate(write_delivery(tmp_path, ob, av), allow_test_fixture=True)
    assert rep.passed and any("quarantined" in w for w in rep.warnings)
    e = tables["gauge_day_eligibility.csv"].set_index("date")
    assert e.loc["2005-08-02", "coverage_status"] == "quarantined_count_mismatch"
    assert not e.loc["2005-08-02", "eligible_negative"] and not e.loc["2005-08-02", "eligible_positive_evidence"]
    assert e.loc["2005-08-01", "eligible_negative"]


def test_missing_reasons_are_kept_and_gaps_never_become_eligible(tmp_path):
    ob = obs_rows("739", DAYS, [36.0, None, None, 36.3], ["good", "missing", "missing", "good"])
    av = avail_rows("739", DAYS, [1, 1, 1, 1], [1, 0, 0, 1], ["", "gauge washed away", "", ""])
    rep, tables = validate(write_delivery(tmp_path, ob, av), allow_test_fixture=True)
    assert rep.passed, rep.errors
    e = tables["gauge_day_eligibility.csv"].set_index("date")
    assert e.loc["2005-08-02", "missing_reason"] == "gauge washed away"
    assert e.loc["2005-08-03", "missing_reason"] == "not given" and any("no missing_reason" in w for w in rep.warnings)
    assert list(e["eligible_negative"]) == [True, False, False, True]
    assert set(e.loc[["2005-08-02", "2005-08-03"], "coverage_status"]) == {"none"}


def test_partial_days_are_excluded(tmp_path):
    days = DAYS[:2]
    ob = pd.concat([obs_rows("739", days, [36.0, 36.1], ["good", "good"], "T08:00:00+05:30"),
                    obs_rows("739", days[:1], [36.05], ["good"], "T13:00:00+05:30")])
    rep, tables = validate(write_delivery(tmp_path, ob, avail_rows("739", days, [2, 2], [2, 1], ["", "13:00 not read"])), allow_test_fixture=True)
    assert rep.passed, rep.errors
    e = tables["gauge_day_eligibility.csv"].set_index("date")
    assert e.loc["2005-08-01", "coverage_status"] == "complete" and e.loc["2005-08-02", "coverage_status"] == "partial"
    assert not e.loc["2005-08-02", "eligible_negative"] and e.loc["2005-08-02", "eligible_positive_evidence"]


def test_partial_historical_coverage_is_supported_honestly(tmp_path):
    """Only the days actually listed are judged; nothing assumes the whole 1991-2020 period was observed."""
    ob = obs_rows("739", ["2010-07-01", "2010-07-02"], [36.0, 36.1], ["good", "good"])
    rep, tables = validate(write_delivery(tmp_path, ob, avail_rows("739", ["2010-07-01", "2010-07-02"], [1, 1], [1, 1])), allow_test_fixture=True)
    assert rep.passed and len(tables["gauge_day_eligibility.csv"]) == 2
    assert "739" not in rep.stats["gauges_missing_from_delivery"] and len(rep.stats["gauges_missing_from_delivery"]) > 100


def test_published_eligibility_is_hashed_and_required(tmp_path):
    rec = write_delivery(tmp_path, obs_rows("739", DAYS, [36.0] * 4, ["good"] * 4), avail_rows("739", DAYS, [1] * 4, [1] * 4))
    rep, tables = validate(rec, allow_test_fixture=True)
    val = tmp_path / "validated"; publish(rep, tables, rec, val)
    rp = json.loads((val / "VALIDATION_REPORT.json").read_text(encoding="utf-8"))
    assert rp["files"]["gauge_day_eligibility.csv"]["derived"] is True and rp["training_approved"] is False
    assert all(v["status"] == "blocked" for v in rp["training_readiness"].values())
    e = observations.eligibility(val, allow_test_fixture=True)
    assert e["eligible_negative"].dtype == bool and e["eligible_negative"].all()
    rp["files"].pop("gauge_day_eligibility.csv"); (val / "VALIDATION_REPORT.json").write_text(json.dumps(rp))
    assert observations.status(val, allow_test_fixture=True)["available"] is False


# ================================================================ 4. stations, thresholds, datums
def test_observation_gauge_needs_a_station_record(tmp_path):
    ob = pd.concat([obs_rows("739", DAYS[:1], [36.0], ["good"]), obs_rows("29", DAYS[:1], [300.0], ["good"])])
    av = pd.concat([avail_rows("739", DAYS[:1], [1], [1]), avail_rows("29", DAYS[:1], [1], [1])])
    rep, _ = validate(write_delivery(tmp_path, ob, av), allow_test_fixture=True)
    assert not rep.passed and any("without a record in stations.csv: ['29']" in e for e in rep.errors)


def test_threshold_gaps_make_days_ineligible_not_defaulted(tmp_path):
    th = thresholds_df(rows=(("37.44", "2005-08-03", ""),))                            # nothing in force on 08-01 and 08-02
    rep, tables = validate(write_delivery(tmp_path, obs_rows("739", DAYS, [36.0] * 4, ["good"] * 4), avail_rows("739", DAYS, [1] * 4, [1] * 4), th=th),
                           allow_test_fixture=True)
    assert rep.passed and any("no unambiguous warning level" in w for w in rep.warnings)
    e = tables["gauge_day_eligibility.csv"].set_index("date")
    assert list(e["threshold_status"]) == ["missing", "missing", "ok", "ok"] and list(e["eligible_negative"]) == [False, False, True, True]
    assert e["warning_level_m"].iloc[:2].isna().all()                                 # the later value is not back-filled


def test_overlapping_threshold_periods_and_datum_mismatch_are_errors(tmp_path):
    th = thresholds_df(rows=(("37.44", "1990-01-01", "2005-08-02"), ("37.90", "2005-08-02", "")))
    rep, _ = validate(write_delivery(tmp_path, obs_rows("739", DAYS, [36.0] * 4, ["good"] * 4), avail_rows("739", DAYS, [1] * 4, [1] * 4), th=th),
                      allow_test_fixture=True)
    assert not rep.passed and any("overlapping" in e for e in rep.errors)
    th2 = thresholds_df(); th2["datum"] = "another datum"
    rep2, _ = validate(write_delivery(tmp_path / "b", obs_rows("739", DAYS, [36.0] * 4, ["good"] * 4), avail_rows("739", DAYS, [1] * 4, [1] * 4), th=th2),
                       allow_test_fixture=True)
    assert not rep2.passed and any("datum differs" in e for e in rep2.errors)


def test_unresolved_datum_changes_block_labels(tmp_path):
    st = stations_df(datum_changes="gauge zero lowered by 1.2 m in 2003")
    rep, tables = validate(write_delivery(tmp_path, obs_rows("739", DAYS, [36.0] * 4, ["good"] * 4), avail_rows("739", DAYS, [1] * 4, [1] * 4), st=st),
                           allow_test_fixture=True)
    assert rep.passed and any("Datum changes reported" in w for w in rep.warnings)
    e = tables["gauge_day_eligibility.csv"]
    assert (e["datum_status"] == "unresolved").all() and not e["eligible_negative"].any() and not e["eligible_positive_evidence"].any()


def test_threshold_in_force_by_date():
    th = pd.DataFrame({"gauge_id": ["T1", "T1", "T2", "T2"], "warning_level_m": [10.0, 11.0, 5.0, 5.5],
                       "effective_from": ["2000-01-01", "2010-01-01", "2000-01-01", "2004-01-01"], "effective_to": ["2009-12-31", None, None, None]})
    assert threshold_in_force(th, "T1", pd.Timestamp("2005-06-01")) == (10.0, "ok")        # historical value, not the latest
    assert threshold_in_force(th, "T1", pd.Timestamp("2015-06-01")) == (11.0, "ok")
    assert threshold_in_force(th, "T1", pd.Timestamp("1995-06-01")) == (None, "missing")
    assert threshold_in_force(th, "T2", pd.Timestamp("2006-06-01")) == (None, "ambiguous")
    assert threshold_in_force(None, "T1", pd.Timestamp("2005-06-01")) == (None, "missing")
    assert threshold_in_force(th, "T1", pd.Timestamp("2009-12-31T20:00:00Z")) == (11.0, "ok")   # 01:30 IST on 1 Jan 2010


# ================================================================ 2. quality policy
def _series(qualities, levels=None, start="2020-07-01", gauge="T1"):
    days = pd.date_range(start, periods=len(qualities), freq="D").strftime("%Y-%m-%d")
    levels = levels if levels is not None else [10.0 + 0.1 * i for i in range(len(qualities))]
    return pd.DataFrame({"gauge_id": gauge, "obs_time": [pd.Timestamp(f"{d}{IST8}") for d in days],
                         "level_m": [np.nan if q == "missing" else lv for q, lv in zip(qualities, levels)], "quality": qualities})


T = pd.Timestamp("2020-07-30T08:00:00+05:30")      # 30 daily readings 07-01..07-30 at 08:00 IST


def test_policy_table():
    assert QUALITY_POLICY == {"good": "primary", "estimated": "separate", "suspect": "excluded", "missing": "excluded"}
    df = pd.DataFrame({"level_m": [1, 2, 3, np.nan, 5], "quality": ["good", "estimated", "suspect", "missing", "weird"]})
    assert eligible_mask(df, "primary").tolist() == [True, False, False, False, False]
    assert eligible_mask(df, "including_estimated").tolist() == [True, True, False, False, False]
    with pytest.raises(ValueError):
        eligible_mask(df, "everything")


@pytest.mark.parametrize("q", ["estimated", "suspect", "missing"])
def test_latest_reading_not_good_falls_back_to_previous_good_without_interpolation(q):
    r = _series(["good"] * 29 + [q] + ["good"] * 0)                                   # 30 days; the newest (07-30) is not good
    f = level_features(r, "T1", T)
    assert f["level_m"] == pytest.approx(10.0 + 0.1 * 28)                              # 07-29's good reading, nothing interpolated
    assert f["level_age_hours"] == pytest.approx(24.0)
    assert f["level_readings_excluded_30d"] == 1 and f["level_uses_estimated"] == 0
    assert f["level_quality_worst_30d"] == q


def test_too_old_good_reading_gives_missing_not_a_carried_value():
    r = _series(["good"] * 27 + ["suspect", "suspect", "suspect"])
    f = level_features(r, "T1", T)
    assert math.isnan(f["level_m"]) and f["level_obs_time"] is None
    assert math.isnan(f["level_change_1d_m"]) and f["level_readings_excluded_30d"] == 3


def test_estimated_is_used_only_by_the_separate_policy_and_flagged():
    r = _series(["good"] * 29 + ["estimated"])
    p = level_features(r, "T1", T, policy="primary")
    e = level_features(r, "T1", T, policy="including_estimated")
    assert p["level_m"] == pytest.approx(12.8) and p["level_uses_estimated"] == 0
    assert e["level_m"] == pytest.approx(12.9) and e["level_uses_estimated"] == 1 and e["level_readings_excluded_30d"] == 0
    assert p["level_readings_excluded_30d"] == 1


def test_suspect_spike_never_enters_max_or_changes():
    levels = [10.0] * 30; levels[25] = 99.0
    r = _series(["good"] * 25 + ["suspect"] + ["good"] * 4, levels)
    f = level_features(r, "T1", T)
    assert f["level_max_30d_m"] == pytest.approx(10.0)
    assert f["level_change_7d_m"] == pytest.approx(0.0) and f["level_readings_30d"] == 29


def test_change_features_skip_excluded_comparison_readings():
    r = _series(["good"] * 28 + ["suspect", "good"])                                  # the 1-day-ago reading (07-29) is suspect
    f = level_features(r, "T1", T)
    assert not math.isnan(f["level_m"]) and math.isnan(f["level_change_1d_m"])        # no substitute from 07-28
    assert not math.isnan(f["level_change_3d_m"])


def test_mixed_window_counts_and_rolling_max():
    q = ["good", "estimated", "suspect", "missing"] * 7 + ["good", "good"]
    r = _series(q, [10.0 + i for i in range(30)])
    f = level_features(r, "T1", T)
    assert f["level_readings_30d"] == 9                                               # good days inside (t - 30 d, t]
    assert f["level_readings_excluded_30d"] == 21 and math.isnan(f["level_max_30d_m"])   # fewer than 15 good days
    fe = level_features(r, "T1", T, policy="including_estimated")
    assert fe["level_readings_30d"] == 16 and fe["level_max_30d_m"] == pytest.approx(39.0) and fe["level_uses_estimated"] == 1
    assert f["level_quality_worst_30d"] == "missing"


# ================================================================ 3. issue time
@pytest.mark.parametrize("value,ok", [
    ("2014-08-05T08:00:00+05:30", True), ("2014-08-05T02:30:00Z", True), ("2014-08-05T02:30:00+00:00", True),
    ("2014-08-05T08:00:00", False), ("2014-08-05", False), ("2014-08-05T08:00:00+00:00", False),
    ("2014-08-05T09:00:00+05:30", False), ("2014-08-05T08:00:01+05:30", False), ("2014-08-05T07:59:00+05:30", False), ("nonsense", False),
])
def test_issue_time_validator(value, ok):
    if ok:
        assert IT.validate(value).isoformat() == "2014-08-05T08:00:00+05:30"
    else:
        with pytest.raises(IT.IssueTimeError):
            IT.validate(value)


@pytest.mark.parametrize("value,status", [
    ("2014-08-05T08:00:00+05:30", (200, 503)), ("2014-08-05T02:30:00Z", (200, 503)),
    ("2014-08-05T08:00:00", (422, 422)), ("2014-08-05T08:00:00+00:00", (422, 422)), ("2014-08-05T14:00:00+05:30", (422, 422)), ("2014-08-05", (422, 422)),
])
def test_api_enforces_issue_time_and_echoes_one_timestamp(value, status):
    g = client.get("/forecast/stations/739/inputs", params={"issue_time": value})
    p = client.post("/forecast/occurrence", json={"gauge_id": "739", "issue_time": value, "horizon_h": 24})
    assert (g.status_code, p.status_code) == status
    if status[0] == 200:
        assert g.json()["issue_time"] == p.json()["issue_time"] == "2014-08-05T08:00:00+05:30"
        assert all(i["observed_at"] == "2014-08-03" for i in g.json()["inputs"] if i["kind"] == "historical_rainfall_iped")   # D-2
    else:
        assert g.json()["code"] == p.json()["code"] == "invalid_issue_time"
    assert client.get("/forecast/stations/739/inputs", params={"issue_date": "2014-08-05"}).status_code == 422   # old date-only form refused


def test_ui_sends_the_contract_timestamp_and_shows_the_api_value():
    api = (ROOT / "lib/forecast-api.ts").read_text(encoding="utf-8")
    view = (ROOT / "components/platform/forecast-view.tsx").read_text(encoding="utf-8")
    assert "export const issueTimeFor = (isoDate: string) => `${isoDate}T08:00:00+05:30`" in api and "issue_date=" not in api
    assert "issueTimeFor(issueDate)" in view and 'data-testid="forecast-issue-time"' in view and "inp.issue_time" in view


# ================================================================ 5. label eligibility
def _elig(gauge, days, **over):
    rows = []
    for d in days:
        r = {"gauge_id": gauge, "date": d, "readings_expected": 1, "readings_received_declared": 1, "readings_present": 1, "n_good": 1,
             "n_estimated": 0, "n_suspect": 0, "n_missing_rows": 0, "missing_reason": None, "count_check": "consistent",
             "coverage_status": "complete", "threshold_status": "ok", "warning_level_m": 12.0, "datum_status": "ok",
             "eligible_negative": True, "eligible_positive_evidence": True, "exclusion_reasons": ""}
        r.update(over.get(d, {}))
        rows.append(r)
    return pd.DataFrame(rows)


TH = pd.DataFrame({"gauge_id": ["T1"], "warning_level_m": [12.0], "effective_from": ["2000-01-01"], "effective_to": [None]})
D3 = ["2020-08-01", "2020-08-02", "2020-08-03"]
ISSUE = "2020-08-01T08:00:00+05:30"


def _readings(levels, qualities=None, days=D3):
    qualities = qualities or ["good"] * len(levels)
    return pd.DataFrame({"gauge_id": "T1", "obs_time": [f"{d}{IST8}" for d in days], "level_m": levels, "quality": qualities})


def test_positive():
    r = occurrence_label(_readings([11.0, 12.3, 11.0]), _elig("T1", D3), TH, "T1", ISSUE, 24)
    assert (r.status, r.label) == ("positive", 1) and training_label(r) == 1


def test_negative_requires_complete_clean_days():
    r = occurrence_label(_readings([11.0, 11.5, 11.0]), _elig("T1", D3), TH, "T1", ISSUE, 24)
    assert (r.status, r.label, r.eligible_readings_in_window) == ("negative", 0, 1) and training_label(r) == 0
    r48 = occurrence_label(_readings([11.0, 11.5, 11.9]), _elig("T1", D3), TH, "T1", ISSUE, 48)
    assert r48.status == "negative" and r48.eligible_readings_in_window == 2


@pytest.mark.parametrize("over,text", [
    ({"2020-08-02": {"coverage_status": "partial"}}, "coverage partial"),
    ({"2020-08-01": {"coverage_status": "none"}}, "coverage none"),
    ({"2020-08-02": {"coverage_status": "quarantined_count_mismatch", "count_check": "mismatch"}}, "quarantined"),
    ({"2020-08-02": {"n_suspect": 1}}, "suspect"),
    ({"2020-08-02": {"n_estimated": 1}}, "estimated"),
    ({"2020-08-02": {"threshold_status": "missing"}}, "warning level missing"),
    ({"2020-08-02": {"threshold_status": "ambiguous"}}, "warning level ambiguous"),
    ({"2020-08-02": {"datum_status": "unresolved"}}, "datum unresolved"),
])
def test_unknown_is_never_negative(over, text):
    r = occurrence_label(_readings([11.0, 11.5, 11.0]), _elig("T1", D3, **over), TH, "T1", ISSUE, 24)
    assert (r.status, r.label) == ("unknown", None) and any(text in x for x in r.reasons), r.reasons
    with pytest.raises(ValueError, match="never negative"):
        training_label(r)


def test_unknown_when_window_has_excluded_or_no_readings_or_no_eligibility_rows():
    r = occurrence_label(_readings([11.0, 11.5, 11.0], ["good", "suspect", "good"]), _elig("T1", D3), TH, "T1", ISSUE, 24)
    assert r.status == "unknown" and any("excluded by the quality policy" in x for x in r.reasons)
    r2 = occurrence_label(_readings([11.0, None, 11.0], ["good", "missing", "good"]), _elig("T1", D3), TH, "T1", ISSUE, 24)
    assert r2.status == "unknown" and any("no eligible reading" in x for x in r2.reasons)
    r3 = occurrence_label(_readings([11.0, 11.5, 11.0]), _elig("T1", D3[:1]), TH, "T1", ISSUE, 24)
    assert r3.status == "unknown" and any("not in the eligibility table" in x or "no gauge-day" in x for x in r3.reasons)


def test_suspect_exceedance_is_not_a_positive_but_a_good_one_is_even_beside_suspect_readings():
    r = occurrence_label(_readings([11.0, 15.0, 11.0], ["good", "suspect", "good"]), _elig("T1", D3), TH, "T1", ISSUE, 24)
    assert r.status == "unknown"
    days = ["2020-08-01", "2020-08-02", "2020-08-02"]
    rd = pd.DataFrame({"gauge_id": "T1", "obs_time": ["2020-08-01" + IST8, "2020-08-02T06:00:00+05:30", "2020-08-02" + IST8],
                       "level_m": [11.0, 30.0, 12.5], "quality": ["good", "suspect", "good"]})
    r2 = occurrence_label(rd, _elig("T1", D3), TH, "T1", ISSUE, 24)
    assert r2.status == "positive"


def test_thresholds_are_applied_by_reading_date():
    th = pd.DataFrame({"gauge_id": ["T1", "T1"], "warning_level_m": [12.0, 11.2],
                       "effective_from": ["2000-01-01", "2020-08-02"], "effective_to": ["2020-08-01", None]})
    r = occurrence_label(_readings([11.0, 11.5, 11.0]), _elig("T1", D3), th, "T1", ISSUE, 24)
    assert r.status == "positive"                                                      # 11.5 >= 11.2 in force on 08-02
    r_old = occurrence_label(_readings([11.0, 11.5, 11.0]), _elig("T1", D3), TH, "T1", ISSUE, 24)
    assert r_old.status == "negative"                                                  # 11.5 < 12.0
    th_gap = pd.DataFrame({"gauge_id": ["T1"], "warning_level_m": [12.0], "effective_from": ["2000-01-01"], "effective_to": ["2020-08-01"]})
    r_gap = occurrence_label(_readings([11.0, 11.5, 11.0]), _elig("T1", D3, **{"2020-08-02": {"threshold_status": "missing"}}), th_gap, "T1", ISSUE, 24)
    assert r_gap.status == "unknown"


def test_estimated_policy_is_separate():
    rd = _readings([11.0, 12.4, 11.0], ["good", "estimated", "good"])
    el = _elig("T1", D3, **{"2020-08-02": {"n_good": 0, "n_estimated": 1, "eligible_negative": False, "eligible_positive_evidence": False}})
    assert occurrence_label(rd, el, TH, "T1", ISSUE, 24).status == "unknown"
    e = occurrence_label(rd, el, TH, "T1", ISSUE, 24, policy="including_estimated")
    assert e.status == "positive" and e.uses_estimated is True


def test_label_window_and_issue_time_rules():
    with pytest.raises(Exception):
        occurrence_label(_readings([11.0, 11.5, 11.0]), _elig("T1", D3), TH, "T1", "2020-08-01T09:00:00+05:30", 24)
    with pytest.raises(ValueError):
        occurrence_label(_readings([11.0, 11.5, 11.0]), _elig("T1", D3), TH, "T1", ISSUE, 12)
    rd = pd.DataFrame({"gauge_id": "T1", "obs_time": ["2020-08-01T08:00:00+05:30", "2020-08-02T08:00:00+05:30"], "level_m": [20.0, 11.0], "quality": ["good", "good"]})
    r = occurrence_label(rd, _elig("T1", D3[:2]), TH, "T1", ISSUE, 24)
    assert r.status == "negative" and r.readings_in_window == 1                       # t itself is excluded, t + H included


def test_label_many_drops_unknown_and_counts_it():
    keys = pd.DataFrame({"gauge_id": ["T1", "T1"], "issue_time": [ISSUE, "2020-08-02T08:00:00+05:30"]})
    el = _elig("T1", D3, **{"2020-08-03": {"coverage_status": "partial"}})
    df, counts = label_many(_readings([11.0, 11.5, 11.0]), el, TH, keys, 24)
    assert counts == {"positive": 0, "negative": 1, "unknown": 1}
    assert df["label"].tolist() == [0] and len(df) == 1
