"""Datum-shift screening (backend/forecast/cwc/datum_screen.py): report only, synthetic data."""
import numpy as np
import pandas as pd
import pytest

from backend.forecast.cwc import datum_screen as DS

REF_A = "rl_zero=10.0000;msl=0.0000"
REF_B = "rl_zero=20.0000;msl=0.0000"


def series(start="2010-01-01", years=6, base=50.0, amp=3.0, shift_at=None, shift=0.0, ref_after=None, gauge="1",
           noise=0.2, seed=0, stream="manual"):
    rng = np.random.default_rng(seed)
    dates = pd.date_range(start, periods=int(365.25 * years), freq="D")
    lev = base + amp * np.sin(2 * np.pi * (dates.dayofyear - 150) / 365.25) + rng.normal(0, noise, len(dates))
    refs = np.full(len(dates), REF_A, dtype=object)
    if shift_at:
        after = dates >= pd.Timestamp(shift_at)
        lev = lev + np.where(after, shift, 0.0)
        if ref_after:
            refs[after] = ref_after
    return pd.DataFrame({"gauge_id": gauge, "obs_time": dates.strftime("%Y-%m-%dT08:00:00+05:30"), "level_m": lev,
                         "quality": "good", "stream": stream, "datum_reference": refs})


def test_an_undocumented_10_m_step_is_reported_with_dates_counts_and_both_periods():
    df = series(shift_at="2013-07-01", shift=-10.0)
    res = DS.screen(df)
    s = res["shifts"]
    assert len(s) == 1
    r = s.iloc[0]
    assert r["suspected_shift_month"] in ("2013-06", "2013-07", "2013-08") and abs(r["shift_m"] + 10) < 1.0
    assert r["sustained_3y"] and r["before_n"] >= DS.MIN_OBS and r["after_n"] >= DS.MIN_OBS
    assert r["classification"] == "statistically suspected (not documented)" and not r["metadata_documents_change"]
    assert r["before_median_m"] - r["after_median_m"] > 8


def test_seasonal_cycle_and_noise_alone_are_not_reported():
    assert DS.screen(series(amp=6.0, noise=0.5))["shifts"].empty


def test_a_step_recorded_in_datum_reference_is_classified_as_documented():
    s = DS.screen(series(shift_at="2013-07-01", shift=-10.0, ref_after=REF_B))["shifts"]
    assert len(s) == 1 and s.iloc[0]["classification"] == "documented in metadata"
    assert REF_B in s.iloc[0]["datum_reference_after"]


def test_stations_csv_text_is_reported_but_does_not_by_itself_mark_a_step_documented():
    st = pd.DataFrame({"gauge_id": ["1"], "datum_changes": ["recorded per day ...: rl_zero=10 -> rl_zero=20"]})
    s = DS.screen(series(shift_at="2013-07-01", shift=-10.0), st)["shifts"].iloc[0]
    assert s["stations_csv_datum_changes"].startswith("recorded per day") and not s["metadata_documents_change"]


def test_a_single_flood_season_is_reported_as_not_sustained_when_it_triggers_at_all():
    df = series(years=8)
    d = pd.to_datetime(df["obs_time"].str[:10])
    df.loc[(d >= "2014-06-01") & (d < "2014-10-01"), "level_m"] += 6.0
    s = DS.screen(df)["shifts"]
    assert s.empty or not s["sustained_3y"].any()


def test_isolated_spike_and_flat_line_are_listed():
    df = series(years=3)
    df.loc[400, "level_m"] += 40.0
    df.loc[600:650, "level_m"] = 47.0
    res = DS.screen(df)
    assert res["spikes"]["date"].tolist() == [df.loc[400, "obs_time"][:10]]
    fl = res["flat_lines"]
    assert len(fl) == 1 and fl.iloc[0]["n"] == 51


def test_the_input_is_never_modified_and_suspect_or_telemetry_rows_are_not_screened():
    df = series(shift_at="2013-07-01", shift=-10.0)
    df.loc[5, "quality"] = "suspect"
    before = df.copy(deep=True)
    DS.screen(df)
    pd.testing.assert_frame_equal(df, before)
    assert len(DS.good_0800(df)) == len(df) - 1
    with pytest.raises(ValueError, match="Manual stream only"):
        DS.screen(pd.concat([df, series(stream="telemetry")]))


def test_each_gauge_is_screened_independently():
    a = series(gauge="1", shift_at="2013-07-01", shift=-10.0)
    b = series(gauge="2", base=200.0)
    s = DS.screen(pd.concat([a, b], ignore_index=True))
    assert set(s["shifts"]["gauge_id"]) == {"1"} and set(s["coverage"]["gauge_id"]) == {"1", "2"}
