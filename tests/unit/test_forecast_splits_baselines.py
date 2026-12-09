"""Split framework, grouping, datum-suspect and regulated handling, baselines and evaluation utilities."""
import pathlib
import sys

import numpy as np
import pandas as pd
import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from backend.forecast import splits as S                                                 # noqa: E402
from backend.forecast.baselines import (LABEL, ClimatologyBaseline, LinearTrendBaseline, PersistenceBaseline,  # noqa: E402
                                        event_frequency_table, training_event_frequency)
from backend.forecast.config import ARTIFACTS                                            # noqa: E402
from backend.forecast.evaluation import calibrated, classification_metrics, regression_metrics, reliability_bins  # noqa: E402
from backend.forecast.observations import ObservationsUnavailable                        # noqa: E402

CAT = pd.read_csv(ARTIFACTS / "station_catalog.csv", dtype={"gauge_id": str, "station_group": str}).set_index("gauge_id")
STATIONS = pd.read_csv(ROOT / "backend/research/data/stations.csv", dtype={"gauge_id": str})
EVENTS = pd.read_csv(ROOT / "backend/research/data/events.csv", dtype={"gauge_id": str})


# ---------------------------------------------------------------- temporal blocks
def test_blocks_and_30_day_gaps():
    d = pd.Series(pd.to_datetime(["1991-01-02", "2010-11-30", "2010-12-02", "2011-01-30", "2011-01-31", "2012-06-01",
                                  "2015-12-01", "2016-01-31", "2016-02-01", "2020-12-31", "2021-03-01", "1985-07-01"]))
    b = S.temporal_block(d).tolist()
    # gaps are [boundary - 30 d, boundary + 30 d): 2010-12-02..2011-01-30 and 2015-12-02..2016-01-30
    assert b == ["train", "train", "gap", "gap", "validation", "validation", "validation", "test", "test", "test", "outside", "outside"]
    assert S.temporal_block(pd.Series(pd.to_datetime(["2015-12-02", "2016-01-30"]))).tolist() == ["gap", "gap"]
    with pytest.raises(ValueError):
        S.temporal_block(d, gap_days=10)
    assert S.SPLIT_GAP_DAYS >= 30


def test_no_random_row_splitting_and_test_guard():
    src = (ROOT / "backend/forecast/splits.py").read_text(encoding="utf-8")
    for banned in ("train_test_split", "ShuffleSplit", "shuffle=True", "np.random.permutation", "sample(frac"):
        assert banned not in src, banned
    with pytest.raises(RuntimeError):
        S.assert_not_test(pd.Series(["train", "validation", "test"]))
    S.assert_not_test(pd.Series(["train", "validation"]))


def test_feature_windows_never_cross_into_a_later_block():
    """With 30-day gaps, a kept sample's 30-day rainfall window and 48 h target window never reach another block
    (they may end inside a gap, which no sample uses)."""
    days = pd.Series(pd.date_range("2009-06-01", "2016-06-30", freq="D"))
    b = S.temporal_block(days)
    kept = days[b.isin(["train", "validation", "test"])]
    kb = b[b.isin(["train", "validation", "test"])]
    win_start = S.temporal_block(kept - pd.Timedelta(days=30)); tgt_end = S.temporal_block(kept + pd.Timedelta(days=2))
    assert ((win_start.values == kb.values) | (win_start.values == "gap")).all()
    assert ((tgt_end.values == kb.values) | (tgt_end.values == "gap")).all()


# ---------------------------------------------------------------- episodes
def test_episodes_keep_a_flood_in_one_block():
    ev = pd.DataFrame({"gauge_id": ["G", "G", "H"], "start_date": ["2010-12-28", "2012-07-10", "2005-08-01"],
                       "end_date": ["2011-01-05", "2012-07-12", "2005-08-03"]})
    eps = S.episodes(ev, horizon_h=48)
    assert len(eps) == 3
    samples = pd.DataFrame({"gauge_id": ["G"] * 4 + ["H"], "issue_date": pd.to_datetime(["2010-11-20", "2012-07-08", "2012-07-12", "2012-07-20", "2005-08-02"])})
    ep = S.assign_episodes(samples, eps)
    assert ep.iloc[0] is None and ep.iloc[1] == ep.iloc[2] and ep.iloc[3] is None and ep.iloc[4] is not None
    blk = S.episode_consistent_blocks(samples, eps)
    assert blk.tolist() == ["train", "validation", "validation", "validation", "train"]
    # an episode that starts in training and runs past the boundary: its later samples are dropped, not leaked
    ev2 = pd.DataFrame({"gauge_id": ["G"], "start_date": ["2010-11-20"], "end_date": ["2011-03-15"]})
    s2 = pd.DataFrame({"gauge_id": ["G", "G"], "issue_date": pd.to_datetime(["2010-11-25", "2011-03-10"])})
    assert S.episode_consistent_blocks(s2, S.episodes(ev2, 48)).tolist() == ["train", "dropped_episode"]


# ---------------------------------------------------------------- groups, unseen gauges, sub-basins
def test_562_and_636_are_one_station_everywhere():
    a, b = CAT.loc["562"], CAT.loc["636"]
    assert a["station_group"] == b["station_group"] and a["sub_basin"] == b["sub_basin"]
    assert a["holdout_unseen_gauge"] == b["holdout_unseen_gauge"] and a["holdout_unseen_subbasin"] == b["holdout_unseen_subbasin"]


def test_holdouts_move_whole_groups_and_are_deterministic():
    for col, grp in (("holdout_unseen_gauge", "station_group"), ("holdout_unseen_subbasin", "sub_basin")):
        per_group = CAT.groupby(grp)[col].nunique()
        assert (per_group == 1).all(), col
    g = S.holdout_groups(CAT["station_group"]); assert g == S.holdout_groups(CAT["station_group"])
    assert 0.1 <= CAT["holdout_unseen_gauge"].mean() <= 0.35
    assert set(CAT.loc[CAT["holdout_unseen_gauge"] == 1, "station_group"]) == g


def test_subbasin_proxy():
    sb = S.subbasin(pd.DataFrame({"basin": ["Krishna", "Krishna", None], "river": ["Krishna/Bhima/Sina", "Krishna/ Bhima", "Sankosh"]}))
    assert sb.tolist() == ["Krishna | krishna/bhima", "Krishna | krishna/bhima", "Unassigned | sankosh"]


# ---------------------------------------------------------------- datum-suspect and regulated
def test_datum_suspect_gauges_and_events_match_the_audit():
    assert int(CAT["datum_suspect"].sum()) == 11
    ev = pd.read_csv(ARTIFACTS / "datum_suspect_events.csv")
    assert len(ev) == 170 and ev["EventID"].is_unique
    v2 = pd.read_csv(ROOT / "backend/v2/artifacts/historical_events.csv", dtype={"GaugeID": str})
    flagged = set(ev["EventID"])
    over20 = set(v2.loc[v2["exceedance_m"] > 20, "EventID"])
    assert over20 <= flagged
    sus_g = {"INDOFLOODS-gauge-" + g for g in CAT.index[CAT["datum_suspect"] == 1]}
    assert set(v2.loc[v2["GaugeID"].isin(sus_g), "EventID"]) <= flagged


def test_regulated_stations_are_flagged_for_separate_reporting():
    reg = CAT[CAT["is_regulated"] == 1]
    assert len(reg) == 13 and set(reg["station_type"]) == {"reservoir", "barrage"}
    assert (CAT.loc[CAT["station_type"] == "river", "is_regulated"] == 0).all()


# ---------------------------------------------------------------- training-only statistics
def test_scaler_fits_on_training_rows_only():
    X = pd.DataFrame({"a": [1.0, 2.0, 3.0, 100.0]}); b = pd.Series(["train", "train", "train", "validation"])
    with pytest.raises(ValueError):
        S.TrainOnlyScaler().fit(X, b)
    sc = S.TrainOnlyScaler().fit(X[b == "train"], b[b == "train"])
    assert sc.mean_["a"] == pytest.approx(2.0)
    assert sc.transform(X)["a"].iloc[3] == pytest.approx((100 - 2) / 1.0)


# ---------------------------------------------------------------- baselines
def test_event_frequency_table_is_correct_and_labelled():
    ev = pd.DataFrame({"gauge_id": ["X", "X", "X"], "start_date": ["2001-07-03", "2001-07-20", "2003-07-09"]})
    st = pd.DataFrame({"gauge_id": ["X"], "record_start": ["2000-01-01"], "record_end": ["2004-06-30"]})
    t = event_frequency_table(ev, st).set_index("month")
    assert t.loc[7, "record_years"] == 4 and t.loc[7, "events_started"] == 3 and t.loc[7, "years_with_event"] == 2
    assert t.loc[7, "share_of_years_with_event"] == pytest.approx(0.5) and t.loc[6, "record_years"] == 5
    assert t.attrs["label"] == LABEL == "Historical event frequency — not a validated probability of future flooding."


def test_artifact_event_frequency_counts_every_event_and_training_version_uses_training_years():
    ef = pd.read_csv(ARTIFACTS / "event_frequency.csv", dtype={"gauge_id": str})
    assert ef["events_started"].sum() == len(EVENTS) == 4548
    defined = ef["record_years"] > 0
    assert ((ef.loc[defined, "share_of_years_with_event"] >= 0) & (ef.loc[defined, "share_of_years_with_event"] <= 1)).all()
    assert ef.loc[~defined, "share_of_years_with_event"].isna().all() and (ef.loc[~defined, "events_started"] == 0).all()   # no record: undefined, not 0
    tr = training_event_frequency(EVENTS[["gauge_id", "start_date"]], STATIONS[["gauge_id", "record_start", "record_end"]])
    in_train = EVENTS[pd.to_datetime(EVENTS["start_date"]).dt.year.between(1991, 2010)]
    assert tr["events_started"].sum() == len(in_train)


def test_level_baselines_are_unavailable_without_observations():
    empty = pd.DataFrame({"gauge_id": ["739"], "issue_month": [8], "level_m": [np.nan], "level_change_1d_m": [np.nan]})
    for B in (PersistenceBaseline, LinearTrendBaseline):
        with pytest.raises(ObservationsUnavailable):
            B(24).predict(empty)
    with pytest.raises(ObservationsUnavailable):
        ClimatologyBaseline(24).predict(empty)
    with pytest.raises(ObservationsUnavailable):
        ClimatologyBaseline(24).fit(pd.DataFrame({"gauge_id": [], "obs_time": [], "level_m": []}), pd.Series([], dtype=object))
    with pytest.raises(ValueError):
        PersistenceBaseline(12)


def test_level_baseline_arithmetic_on_a_test_fixture():
    """TEST FIXTURE values, not observations."""
    X = pd.DataFrame({"gauge_id": ["T1", "T1"], "issue_month": [8, 8], "level_m": [10.0, np.nan], "level_change_1d_m": [0.4, 0.1]})
    assert PersistenceBaseline(24).predict(X).iloc[0] == 10.0 and np.isnan(PersistenceBaseline(24).predict(X).iloc[1])
    assert LinearTrendBaseline(48).predict(X).iloc[0] == pytest.approx(10.8)
    r = pd.DataFrame({"gauge_id": ["T1"] * 3, "obs_time": pd.to_datetime(["2005-08-01T08:00+05:30", "2005-08-02T08:00+05:30", "2013-08-01T08:00+05:30"], utc=True),
                      "level_m": [1.0, 3.0, 50.0]})
    c = ClimatologyBaseline(24).fit(r, pd.Series(["train", "train", "validation"]))
    assert c.predict(X).iloc[0] == pytest.approx(2.0)                           # the validation-year reading is not used


# ---------------------------------------------------------------- evaluation
def test_classification_metrics():
    y = [0, 0, 0, 1, 1, 0, 1, 0]; s = [0.1, 0.2, 0.7, 0.8, 0.9, 0.3, 0.4, np.nan]
    m = classification_metrics(y, s, threshold=0.5)
    assert m["n"] == 7 and m["dropped_missing"] == 1
    assert m["precision"] == pytest.approx(2 / 3) and m["recall"] == pytest.approx(2 / 3) and m["false_alarm_ratio"] == pytest.approx(1 / 3)
    assert 0 < m["pr_auc"] <= 1 and m["brier"] is not None
    with pytest.raises(ValueError):
        classification_metrics([0, 2], [0.1, 0.2], 0.5)


def test_calibration_gate():
    rng = np.random.default_rng(0)
    p = rng.uniform(0, 1, 5000); y = (rng.uniform(0, 1, 5000) < p).astype(int)
    assert calibrated(y, p)["passed"] is True
    assert calibrated(y, np.clip(p * 0.3, 0, 1))["passed"] is False               # badly calibrated scores fail
    assert calibrated(y[:100], p[:100])["passed"] is False                         # too few samples
    assert len(reliability_bins(y, p)) == 10


def test_regression_metrics_and_skill_vs_persistence():
    y = np.array([1.0, 2.0, 3.0, 4.0]); pred = np.array([1.1, 2.1, 2.9, 4.2]); pers = np.array([0.0, 1.0, 2.0, 3.0])
    m = regression_metrics(y, pred, persistence=pers, warning_level=np.array([3.5] * 4))
    assert m["mae"] == pytest.approx(0.125) and m["mae_persistence"] == pytest.approx(1.0)
    assert m["skill_vs_persistence"] == pytest.approx(0.875) and m["r2"] > 0.9
    assert m["near_warning"]["n"] == 2
