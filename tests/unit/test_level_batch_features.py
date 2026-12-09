"""Batch river-level feature builder (backend/forecast/pipeline/level_batch.py). Synthetic data only; no model, no
prediction. Each test names the requirement it covers."""
import numpy as np
import pandas as pd
import pytest

from backend.forecast import targets
from backend.forecast.config import RAIN_LAG_DAYS
from backend.forecast.pipeline import level_batch as LB
from backend.forecast.pipeline.levels import LEVEL_COLUMNS, level_features

G = "739"
REF = "rl_zero=30.0000;msl=30.0000"


def rows(day0, n, value=36.0, step=0.0, hh="08:00:00", q="good", gauge=G, skip=(), ref=REF, stream="manual"):
    out = []
    for i in range(n):
        if i in skip:
            continue
        d = (pd.Timestamp(day0) + pd.Timedelta(days=i)).strftime("%Y-%m-%d")
        out.append({"gauge_id": gauge, "obs_time": f"{d}T{hh}+05:30", "obs_date": d, "level_m": value + step * i,
                    "quality": q, "stream": stream, "datum_reference": ref, "source_file": "rwl_manual_test.csv"})
    return out


def frame(*parts):
    return pd.DataFrame([r for p in parts for r in p])


def thresholds(w=37.0, gauge=G):
    return pd.DataFrame({"gauge_id": [gauge], "warning_level_m": [w], "danger_level_m": [w + 1],
                         "effective_from": ["1990-01-01"], "effective_to": [None]})


def keys(*dates, gauge=G):
    return pd.DataFrame({"gauge_id": [gauge] * len(dates), "issue_date": list(dates)})


def elig_for(man, status="ok"):
    d = man[["gauge_id", "obs_date", "datum_reference"]].drop_duplicates(["gauge_id", "obs_date"]).rename(columns={"obs_date": "date"})
    return d.assign(datum_status=status)


def iped(start="2019-11-01", end="2020-03-31", gauge=G, skip=()):
    dates = pd.date_range(start, end)
    v = np.arange(1, len(dates) + 1, dtype=float)
    d = pd.DataFrame({"gauge_id": gauge, "date": dates, "pcp_mean_mm": v, "pcp_std_mm": 0.5, "missing_area_fraction": 0.0})
    return d[~d["date"].dt.strftime("%Y-%m-%d").isin(skip)].reset_index(drop=True)


# 1. exact 08:00 selection
def test_exact_0800_issue_reading_is_selected_and_0830_or_0759_never_is():
    man = frame(rows("2020-01-01", 10, 36.0), rows("2020-01-01", 10, 99.0, hh="08:30:00"), rows("2020-01-01", 10, 77.0, hh="07:59:00"))
    f = LB.level_features_batch(man, keys("2020-01-10"), thresholds())
    assert f["level_m"].iloc[0] == 36.0 and f["level_age_hours"].iloc[0] == 0.0
    assert f["level_obs_time"].iloc[0].startswith("2020-01-10T08:00:00")
    g =LB.level_features_batch(frame(rows("2020-01-01", 9), rows("2020-01-10", 1, 99.0, hh="08:30:00")), keys("2020-01-10"), thresholds())
    assert np.isnan(g["level_m"].iloc[0]) and g["qc_issue_reading"].iloc[0] == "missing"


# 2. missing issue-time observation
def test_missing_issue_reading_gives_nan_not_an_older_reading():
    man = frame(rows("2020-01-01", 12, 36.0, skip=(9,)))            # 2020-01-10 absent
    f = LB.level_features_batch(man, keys("2020-01-10"), thresholds()).iloc[0]
    assert np.isnan(f["level_m"]) and np.isnan(f["level_change_1d_m"]) and np.isnan(f["level_minus_warning_m"])
    assert f["level_obs_time"] is None and f["qc_issue_reading"] == "missing"


# 3. missing historical readings
def test_missing_past_reading_gives_nan_change_and_short_history_gives_nan_max():
    man = frame(rows("2020-01-01", 20, 36.0, step=0.1, skip=(16,)))   # 2020-01-17 (D-3 for D = 2020-01-20) absent
    f = LB.level_features_batch(man, keys("2020-01-20"), thresholds()).iloc[0]
    assert np.isclose(f["level_change_1d_m"], 0.1) and np.isnan(f["level_change_3d_m"]) and np.isclose(f["level_change_7d_m"], 0.7)
    assert f["level_readings_30d"] == 19 and np.isclose(f["level_max_30d_m"], 36.0 + 0.1 * 19)
    short = LB.level_features_batch(frame(rows("2020-01-01", 14)), keys("2020-01-14"), thresholds()).iloc[0]
    assert short["level_readings_30d"] == 14 and np.isnan(short["level_max_30d_m"])    # needs 15 days


# 4. missing rainfall and 5. D-2 rainfall selection
def test_rainfall_uses_day_d_minus_2_and_missing_rain_stays_missing():
    man = frame(rows("2020-01-01", 40))
    e = elig_for(man)
    ip = iped(skip=("2020-01-25",))
    tab = LB.regression_table(man, e, thresholds(), 24, ip)
    day = lambda d: tab[tab["issue_date"] == d].iloc[0]
    expect = float(ip.loc[ip["date"] == pd.Timestamp("2020-01-18"), "pcp_mean_mm"].iloc[0])
    assert RAIN_LAG_DAYS == 2 and day("2020-01-20")["rain_1d_mm"] == expect
    assert day("2020-01-20")["prov_rainfall_window"].endswith("2020-01-18 (D-2)")
    assert np.isnan(day("2020-01-27")["rain_1d_mm"])                       # D-2 = 2020-01-25 is missing
    assert day("2020-01-27")["exclusion_reason"] == "rainfall_unavailable"   # pair kept, marked, not counted usable
    assert np.isnan(day("2020-01-28")["rain_3d_mm"])                       # window D-4..D-2 contains the gap


# 6. datum inconsistency
def test_change_and_max_never_cross_a_datum_change():
    man = frame(rows("2020-01-01", 20, 10.0), rows("2020-01-21", 20, 50.0, ref="rl_zero=40.0000;msl=30.0000"))
    f = LB.level_features_batch(man, keys("2020-01-22", "2020-02-09"), thresholds(60.0)).reset_index(drop=True)
    a, b = f.iloc[0], f.iloc[1]
    assert np.isnan(a["level_change_3d_m"]) and bool(a["qc_datum_break_3d"]) and a["level_change_1d_m"] == 0.0
    assert a["level_readings_30d"] == 2 and a["qc_other_datum_days_30d"] == 20 and np.isnan(a["level_max_30d_m"])
    assert b["level_readings_30d"] == 20 and b["level_max_30d_m"] == 50.0          # only same-datum readings
    e = elig_for(man); e.loc[e["date"] == "2020-02-09", "datum_status"] = "unresolved"
    g = LB.level_features_batch(man, keys("2020-02-09"), thresholds(60.0), e).iloc[0]
    assert np.isnan(g["level_minus_warning_m"]) and g["qc_warning_status"] == "datum_not_ok" and g["level_m"] == 50.0


# 7. suspect observations
def test_suspect_and_estimated_readings_are_never_used_under_the_primary_policy():
    man = frame(rows("2020-01-01", 19, 36.0), rows("2020-01-20", 1, 99.0, q="suspect"), rows("2020-01-21", 1, 98.0, q="estimated"))
    f = LB.level_features_batch(man, keys("2020-01-20", "2020-01-21", "2020-01-22"), thresholds()).reset_index(drop=True)
    assert np.isnan(f.loc[0, "level_m"]) and f.loc[0, "qc_issue_reading"] == "not_eligible"
    assert np.isnan(f.loc[1, "level_m"]) and f.loc[1, "level_quality_worst_30d"] == "suspect"
    assert f.loc[1, "level_readings_excluded_30d"] == 2 and f.loc[1, "level_max_30d_m"] == 36.0   # 99 and 98 never enter
    inc = LB.level_features_batch(man, keys("2020-01-21"), thresholds(), policy="including_estimated").iloc[0]
    assert inc["level_m"] == 98.0 and inc["level_uses_estimated"] == 1


# 8. Manual / Telemetry separation
def test_telemetry_rows_are_refused_and_never_fill_a_manual_gap():
    man = frame(rows("2020-01-01", 10))
    tel = frame(rows("2020-01-01", 10, 50.0, stream="telemetry"))
    with pytest.raises(ValueError, match="Manual stream only"):
        LB.level_features_batch(pd.concat([man, tel]), keys("2020-01-10"), thresholds())
    gap = frame(rows("2020-01-01", 12, skip=(9,)))
    e = elig_for(frame(rows("2020-01-01", 12)))                       # the eligibility table still lists 2020-01-10
    tab = LB.regression_table(gap, e, thresholds(), 24, iped(), other_stream=tel)
    r = tab[tab["issue_date"] == "2020-01-10"].iloc[0]
    assert r["exclusion_reason"] == "stream_mismatch" and np.isnan(r["level_m"])


# 9. no future data
def test_future_readings_never_change_a_feature():
    past = frame(rows("2020-01-01", 31, 36.0, step=0.05))
    fut = frame(rows("2020-01-01", 31, 36.0, step=0.05), rows("2020-02-01", 30, 80.0))
    k = keys("2020-01-31", "2020-01-25")
    a = LB.level_features_batch(past, k, thresholds()); b = LB.level_features_batch(fut, k, thresholds())
    pd.testing.assert_frame_equal(a, b)
    assert b["level_max_30d_m"].max() < 80.0


# 10. 24 h and 48 h samples
def test_24h_and_48h_samples_pair_d_with_d_plus_1_and_d_plus_2_and_keep_scheduled_pairs_unchanged():
    man = frame(rows("2020-01-01", 40, 30.0, step=0.1))
    e = elig_for(man)
    for h in (24, 48):
        tab = LB.regression_table(man, e, thresholds(), h, iped())
        ref = targets.scheduled_pairs(man, e, h, None, iped())
        assert len(tab) == len(ref)
        pd.testing.assert_series_equal(tab["status"], ref["status"].reset_index(drop=True), check_names=False)
        r = tab[tab["issue_date"] == "2020-01-20"].iloc[0]
        assert r["target_date"] == (pd.Timestamp("2020-01-20") + pd.Timedelta(days=h // 24)).strftime("%Y-%m-%d")
        assert np.isclose(r["level_0800_next_m"] - r["level_m"], 0.1 * h / 24)
        assert r["level_m"] == r["origin_level_m"]


# 11. duplicates
def test_duplicate_exact_0800_records_are_refused():
    man = frame(rows("2020-01-01", 10), rows("2020-01-05", 1, 40.0))
    with pytest.raises(ValueError, match="more than one exact-08:00"):
        LB.level_features_batch(man, keys("2020-01-10"), thresholds())


# 12. exact calendar-date joins, not row shifts
def test_changes_use_calendar_dates_not_previous_rows():
    man = frame(rows("2020-01-01", 1, 10.0), rows("2020-03-01", 1, 20.0))       # two readings 60 days apart
    f = LB.level_features_batch(man, keys("2020-03-01"), thresholds(100.0)).iloc[0]
    assert np.isnan(f["level_change_1d_m"]) and np.isnan(f["level_change_7d_m"])   # a row shift would give +10 m


def test_valid_zero_change_is_zero_not_missing_and_keys_keep_their_order_and_index():
    man = frame(rows("2020-01-01", 20, 36.0))
    k = keys("2020-01-20", "2020-01-02", "2020-01-15").set_axis([7, 3, 9])
    f = LB.level_features_batch(man, k, thresholds())
    assert list(f.index) == [7, 3, 9] and f.loc[7, "level_change_1d_m"] == 0.0 and np.isnan(f.loc[3, "level_change_3d_m"])


def test_matches_the_per_sample_level_features_when_exact_readings_exist():
    man = frame(rows("2020-01-01", 45, 30.0, step=0.07))
    th = thresholds(31.0)
    f = LB.level_features_batch(man, keys("2020-02-10"), th).iloc[0]
    r = man.assign(obs_time=pd.to_datetime(man["obs_time"], utc=True))
    s = level_features(r, G, pd.Timestamp("2020-02-10 08:00", tz="Asia/Kolkata"), th)
    for c in LEVEL_COLUMNS:
        if c in ("level_obs_time", "level_quality_worst_30d"):
            continue
        assert np.isclose(float(f[c]), float(s[c]), equal_nan=True), c


def test_output_is_reproducible():
    man = frame(rows("2020-01-01", 40, 30.0, step=0.1))
    e = elig_for(man)
    a = LB.regression_table(man, e, thresholds(), 24, iped()); b = LB.regression_table(man.sample(frac=1, random_state=3), e, thresholds(), 24, iped())
    pd.testing.assert_frame_equal(a.drop(columns=["prov_builder"]), b.drop(columns=["prov_builder"]))


def test_feature_table_fills_the_level_columns_of_the_shared_feature_table():
    man = frame(rows("2020-01-01", 40, 30.0, step=0.1))
    static = pd.DataFrame({"gauge_id": [G], "catchment_area_km2": [100.0]})
    station = pd.DataFrame({"gauge_id": [G], "latitude": [12.0], "longitude": [77.0], "station_type": ["river"], "is_regulated": [0],
                            "stage_only": [0], "warning_level_m": [37.0], "danger_level_m": [38.0]})
    t = LB.feature_table(keys("2020-01-20", "2020-01-25"), man, thresholds(), iped(), static, station, built_at="test")
    assert t["level_m"].tolist() == [30.0 + 0.1 * 19, 30.0 + 0.1 * 24]
    assert t["rain_1d_mm"].notna().all() and t["prov_level"].str.contains("exact-08:00").all()
    assert "qc_issue_reading" in t and t["issue_time"].dt.strftime("%H:%M").eq("02:30").all()   # 08:00 IST in UTC
