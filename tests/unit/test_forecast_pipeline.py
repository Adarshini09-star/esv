"""Shared feature pipeline: timestamp boundaries, rainfall accumulation, missing rainfall, no future leakage, the
feature dictionary, forbidden features, provenance, and the river-level feature contract.

Rainfall tests use real IPED rows (tests/fixtures/forecast/iped_excerpt.csv) and compare against the IPED event extractor's
own output. River-level tests build small arrays inside each test, labelled as test fixtures; they are not observations.
"""
import math
import pathlib
import sys

import numpy as np
import pandas as pd
import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from backend.forecast.config import RAIN_LAG_DAYS                                     # noqa: E402
from backend.forecast import feature_dictionary as FD                                   # noqa: E402
from backend.forecast.config import ARTIFACTS, IST                                       # noqa: E402
from backend.forecast.pipeline.build import assemble, check_columns, issue_time_utc      # noqa: E402
from backend.forecast.pipeline.calendar import calendar_features                         # noqa: E402
from backend.forecast.pipeline.levels import LEVEL_COLUMNS, level_features               # noqa: E402
from backend.forecast.pipeline.rainfall import rainfall_features                         # noqa: E402

FIX = ROOT / "tests/fixtures/forecast"


@pytest.fixture(scope="module")
def iped():
    d = pd.read_csv(FIX / "iped_excerpt.csv", dtype={"gauge_id": str})
    d["date"] = pd.to_datetime(d["date"])
    return d


@pytest.fixture(scope="module")
def ref():
    r = pd.read_csv(FIX / "iped_event_features_excerpt.csv", dtype={"gauge_id": str})
    r["issue_date"] = pd.to_datetime(r["event_start_date"])
    return r


def one(iped, gauge, day):
    return rainfall_features(iped, pd.DataFrame({"gauge_id": [gauge], "issue_date": [pd.Timestamp(day)]})).iloc[0]


# ---------------------------------------------------------------- equivalence with the existing IPED extractor
def test_reproduces_the_iped_event_extractor(iped, ref):
    """The feature DEFINITIONS reproduce the event extractor when evaluated at its lag (1 day). Production uses
    config.RAIN_LAG_DAYS = 2 with the 08:00 IST issue time (tested below)."""
    f = rainfall_features(iped, ref[["gauge_id", "issue_date"]], lag=1)
    pairs = {"rain_1d_mm": "API_1d_mm", "rain_3d_mm": "API_3d_mm", "rain_5d_mm": "API_5d_mm", "rain_7d_mm": "API_7d_mm",
             "rain_10d_mm": "API_10d_mm", "api_k085_mm": "API_decay_k85_mm", "api_k090_mm": "API_decay_k90_mm",
             "rain_spread_mean_10d_mm": "antecedent_mean_std_10d_mm"}
    assert len(ref) >= 15
    for mine, theirs in pairs.items():
        np.testing.assert_allclose(f[mine].values, ref[theirs].values, rtol=0, atol=1e-9, err_msg=mine)


# ---------------------------------------------------------------- accumulation and timestamp boundaries
def test_accumulations_are_sums_of_the_previous_days_only(iped, ref):
    r = ref.iloc[0]
    g = iped[iped["gauge_id"] == r["gauge_id"]].set_index("date")["pcp_mean_mm"]
    D = r["issue_date"]
    f = one(iped, r["gauge_id"], D)
    L = RAIN_LAG_DAYS
    assert L == 2                                                               # 08:00 issue: IPED day D-1 may not be complete
    for k in (1, 3, 5, 7, 10, 30):
        days = [D - pd.Timedelta(days=L + i) for i in range(k)]
        assert f[f"rain_{k}d_mm"] == pytest.approx(sum(g[d] for d in days), abs=1e-9), k
    api = sum(g[D - pd.Timedelta(days=L + i)] * 0.85 ** (i + 1) for i in range(10))
    assert f["api_k085_mm"] == pytest.approx(api, abs=1e-9)
    assert f["iped_latest_day_used"] == D - pd.Timedelta(days=L)
    assert f["rain_spread_1d_mm"] == pytest.approx(iped[(iped.gauge_id == r["gauge_id"]) & (iped.date == D - pd.Timedelta(days=L))]["pcp_std_mm"].iloc[0])


def test_issue_day_and_later_rainfall_never_used(iped, ref):
    """Changing IPED on day D-1 (still accumulating at 08:00 IST on D), day D or any later day must not change a feature."""
    r = ref.iloc[1]
    D = r["issue_date"]
    base = one(iped, r["gauge_id"], D)
    future = iped.copy()
    later = (future["gauge_id"] == r["gauge_id"]) & (future["date"] >= D - pd.Timedelta(days=RAIN_LAG_DAYS - 1))
    assert later.any()
    future.loc[later, ["pcp_mean_mm", "pcp_std_mm"]] = 9999.0
    changed = one(future, r["gauge_id"], D)
    cols = [f.name for f in FD.FEATURES if f.group in ("rainfall", "rainfall_quality")]
    for c in cols:
        a, b = base[c], changed[c]
        assert (a == b) or (isinstance(a, float) and math.isnan(a) and math.isnan(b)), c
    # ...whereas changing day D-2 (the newest usable day) does change it
    past = iped.copy()
    past.loc[(past.gauge_id == r["gauge_id"]) & (past.date == D - pd.Timedelta(days=RAIN_LAG_DAYS)), "pcp_mean_mm"] += 10.0
    assert one(past, r["gauge_id"], D)["rain_1d_mm"] == pytest.approx(base["rain_1d_mm"] + 10.0)


def test_issue_time_is_0800_ist():
    t = issue_time_utc(pd.Series(pd.to_datetime(["2014-08-05"])))
    assert t.iloc[0].isoformat() == "2014-08-05T02:30:00+00:00"
    assert t.iloc[0].tz_convert(IST).strftime("%H:%M") == "08:00"


# ---------------------------------------------------------------- missing rainfall
def test_missing_day_makes_windows_missing_and_is_counted(iped, ref):
    r = ref.iloc[2]
    D = r["issue_date"]
    holed = iped[~((iped.gauge_id == r["gauge_id"]) & (iped.date == D - pd.Timedelta(days=5)))]    # remove day D-5
    f = one(holed, r["gauge_id"], D)
    assert not math.isnan(f["rain_3d_mm"])                                       # window D-4..D-2 unaffected
    for k in (5, 7, 10, 30):
        assert math.isnan(f[f"rain_{k}d_mm"]), k                                 # never filled with zero
    assert math.isnan(f["api_k085_mm"]) and math.isnan(f["api_k090_mm"])
    assert f["rain_missing_days_10d"] == 1 and f["rain_missing_days_30d"] == 1
    nanval = iped.copy()
    nanval.loc[(nanval.gauge_id == r["gauge_id"]) & (nanval.date == D - pd.Timedelta(days=3)), "pcp_mean_mm"] = np.nan
    g = one(nanval, r["gauge_id"], D)
    assert not math.isnan(g["rain_1d_mm"]) and math.isnan(g["rain_3d_mm"]) and g["rain_missing_days_10d"] == 1


def test_no_coverage_means_all_missing(iped):
    f = one(iped, "739", "1980-07-01")                                          # before IPED (1991)
    assert all(math.isnan(f[f"rain_{k}d_mm"]) for k in (1, 3, 5, 7, 10, 30))
    assert f["rain_missing_days_10d"] == 10 and f["rain_missing_days_30d"] == 30
    g = one(iped, "999", "2010-07-01")                                          # unknown gauge
    assert math.isnan(g["rain_10d_mm"]) and g["rain_missing_days_10d"] == 10


def test_first_days_of_the_record_count_earlier_days_as_missing(iped):
    g = iped[iped.gauge_id == "739"].sort_values("date")
    first = g["date"].min()
    f = one(iped, "739", first + pd.Timedelta(days=4))                          # only 3 usable days (<= D-2) exist
    assert f["rain_missing_days_10d"] == 7 and math.isnan(f["rain_10d_mm"]) and not math.isnan(f["rain_3d_mm"])


# ---------------------------------------------------------------- calendar
def test_calendar_features():
    c = calendar_features(pd.Series(pd.to_datetime(["2019-01-15", "2019-07-01", "2019-10-01"])))
    assert c["issue_month"].tolist() == [1, 7, 10] and c["is_monsoon"].tolist() == [0, 1, 0]
    assert c.loc[0, "month_sin"] == pytest.approx(0) and c.loc[0, "month_cos"] == pytest.approx(1)
    assert np.allclose(c["month_sin"] ** 2 + c["month_cos"] ** 2, 1)


# ---------------------------------------------------------------- dictionary, forbidden features, provenance
def test_every_feature_is_documented():
    for f in FD.FEATURES:
        assert f.unit and f.source and f.time_definition and f.missing, f.name
    names = [f.name for f in FD.FEATURES]
    assert len(names) == len(set(names))
    assert {"rain_1d_mm", "rain_3d_mm", "rain_5d_mm", "rain_7d_mm", "rain_10d_mm", "api_k085_mm", "api_k090_mm", "rain_spread_1d_mm",
            "issue_month", "month_sin", "month_cos", "is_monsoon", "issue_year", "catchment_area_km2", "catchment_relief",
            "drainage_density", "stream_order", "land_cover", "soil_type", "climate_class", "latitude", "station_type",
            "is_regulated", "stage_only", "warning_level_m", "level_m", "level_minus_warning_m", "level_change_1d_m",
            "level_change_3d_m", "level_change_7d_m", "level_max_30d_m", "level_readings_30d", "level_quality_worst_30d"} <= set(names)
    assert all(f.status == "contract_only" for f in FD.LEVEL)


def test_target_derived_and_outdated_features_are_excluded():
    names = {f.name for f in FD.FEATURES}
    assert "flag_target_extreme" in FD.FORBIDDEN_FEATURES and not (names & set(FD.FORBIDDEN_FEATURES))
    static = pd.read_csv(ARTIFACTS / "static_features.csv")
    bad = [c for c in static.columns if any(w in c.lower() for w in ("gdp", "hdi", "night", "road", "urban", "population", "elongation"))]
    assert bad == []
    with pytest.raises(ValueError):
        check_columns(pd.DataFrame(columns=["gauge_id", "issue_date", "issue_time", "flag_target_extreme"]))
    with pytest.raises(ValueError):
        check_columns(pd.DataFrame(columns=["gauge_id", "issue_date", "issue_time", "an_undocumented_feature"]))


def test_assembled_rows_carry_provenance_and_empty_level_contract(iped, ref):
    static = pd.read_csv(ARTIFACTS / "static_features.csv", dtype={"gauge_id": str})
    station = pd.read_csv(ARTIFACTS / "station_features.csv", dtype={"gauge_id": str})
    df = assemble(ref[["gauge_id", "issue_date"]], iped, static, station, iped_label="IPED (fixture excerpt)")
    assert len(df) == len(ref)
    for c in ("prov_rainfall", "prov_rainfall_window", "prov_static", "prov_station", "prov_level", "prov_built_at"):
        assert df[c].notna().all(), c
    assert (df["prov_level"] == "unavailable: CWC observations not received").all()
    assert df[[c for c in LEVEL_COLUMNS if c != "level_quality_worst_30d"]].isna().all().all()     # no invented levels
    assert (df["prov_rainfall_window"] == (df["issue_date"] - pd.Timedelta(days=2)).dt.strftime("IPED days up to %Y-%m-%d (D-2)")).all()
    assert df["catchment_area_km2"].notna().all()


# ---------------------------------------------------------------- river-level contract (test fixture arrays only)
def _fixture_readings():
    """TEST FIXTURE - not an observation. Daily 08:00 IST readings for an imaginary gauge 'T1'."""
    days = pd.date_range("2020-07-01", "2020-08-10", freq="D")
    t = [pd.Timestamp(f"{d.date()}T08:00:00+05:30") for d in days]
    return pd.DataFrame({"gauge_id": "T1", "obs_time": t, "level_m": np.arange(len(t), dtype=float) * 0.1 + 10.0, "quality": "good"})


def test_level_features_use_only_readings_up_to_t():
    r = _fixture_readings()
    t = pd.Timestamp("2020-08-01T08:00:00+05:30")
    th = pd.DataFrame({"gauge_id": ["T1"], "warning_level_m": [12.0], "effective_from": ["2000-01-01"], "effective_to": [None]})
    f = level_features(r, "T1", t, th)
    assert f["level_m"] == pytest.approx(13.1)                                 # 31 days after 07-01 at 0.1 m/day
    assert f["level_minus_warning_m"] == pytest.approx(1.1)
    assert f["level_change_1d_m"] == pytest.approx(0.1) and f["level_change_3d_m"] == pytest.approx(0.3) and f["level_change_7d_m"] == pytest.approx(0.7)
    assert f["level_age_hours"] == pytest.approx(0.0)                          # the exact 08:00 reading is the issue reading
    r2 = r.copy(); r2.loc[r2["obs_time"] > t, "level_m"] = 999.0                  # later readings change nothing
    assert level_features(r2, "T1", t, th) == f
    assert f["level_max_30d_m"] == pytest.approx(13.1) and f["level_readings_30d"] == 30


def test_level_features_missing_stays_missing():
    r = _fixture_readings()
    t = pd.Timestamp("2020-08-01T08:00:00+05:30")
    f = level_features(r[r["obs_time"] < pd.Timestamp("2020-07-30T00:00:00+05:30")], "T1", t)     # newest reading > 36 h old
    assert math.isnan(f["level_m"]) and f["level_obs_time"] is None and math.isnan(f["level_change_1d_m"])
    f2 = level_features(r, "T1", t)                                             # no thresholds known
    assert math.isnan(f2["level_minus_warning_m"]) and not math.isnan(f2["level_m"])
    f3 = level_features(r.iloc[0:0], "T1", t)
    assert f3["level_quality_worst_30d"] == "missing" and f3["level_readings_30d"] == 0
    with pytest.raises(ValueError):
        level_features(r, "T1", pd.Timestamp("2020-08-01T08:00:00"))             # naive time refused


def test_threshold_revisions_apply_by_date():
    r = _fixture_readings()
    th = pd.DataFrame({"gauge_id": ["T1", "T1"], "warning_level_m": [12.0, 13.0],
                       "effective_from": ["2000-01-01", "2020-07-20"], "effective_to": ["2020-07-19", None]})
    assert level_features(r, "T1", pd.Timestamp("2020-07-10T08:00:00+05:30"), th)["level_minus_warning_m"] == pytest.approx(10.9 - 12.0)
    assert level_features(r, "T1", pd.Timestamp("2020-08-01T08:00:00+05:30"), th)["level_minus_warning_m"] == pytest.approx(13.1 - 13.0)
