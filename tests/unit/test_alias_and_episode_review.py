"""Station-alias tools (cwc/aliases.py) and the episode-boundary review helper (cwc/episode_review.py). Report-only and
opt-in utilities; synthetic data."""
import pandas as pd

from backend.forecast.cwc import aliases as A
from backend.forecast.cwc import episode_review as E


def series(gid, n=10, base=5.0, start="2020-01-01"):
    d = pd.date_range(start, periods=n)
    return pd.DataFrame({"gauge_id": gid, "obs_time": d.strftime("%Y-%m-%dT08:00:00+05:30"), "level_m": base + d.day / 10, "quality": "good"})


def test_identical_series_are_found_and_different_ones_are_not():
    df = pd.concat([series("208"), series("294"), series("562", base=9.0), series("700", base=9.0, n=9)], ignore_index=True)
    r = A.identical_series(df)
    assert r.to_dict("records") == [{"gauge_id_a": "208", "gauge_id_b": "294", "readings": 10}]


def test_the_proposal_file_lists_both_cwc_alias_pairs_and_nothing_is_approved():
    m = A.load_proposal()
    pairs = m[m["relation"] == "alias_same_cwc_series"][["gauge_id", "proposed_canonical_id"]].values.tolist()
    assert sorted(pairs) == [["294", "208"], ["636", "562"]]
    assert set(m["status"]) == {"proposed"}


def test_dedupe_changes_nothing_until_the_mapping_is_approved():
    s = pd.DataFrame({"gauge_id": ["208", "294", "208", "294", "294"],
                      "issue_date": ["2020-01-01", "2020-01-01", "2020-01-02", "2020-01-02", "2020-01-03"], "cls": "negative"})
    m = A.load_proposal()
    kept, dropped = A.dedupe_samples(s, m)
    assert len(kept) == 5 and dropped.empty                           # status "proposed": nothing applied
    m.loc[m["gauge_id"] == "294", "status"] = "approved"
    kept, dropped = A.dedupe_samples(s, m)
    assert dropped["gauge_id"].tolist() == ["294", "294"] and kept["issue_date"].tolist() == ["2020-01-01", "2020-01-02", "2020-01-03"]
    assert s["gauge_id"].tolist() == ["208", "294", "208", "294", "294"]   # input untouched


def samples(gid, start, n, cls="positive", group=None):
    d = pd.date_range(start, periods=n).strftime("%Y-%m-%d")
    return pd.DataFrame({"gauge_id": gid, "station_group": group or gid, "issue_date": d, "cls": cls})


def test_crossing_episodes_and_proposed_blocks_are_reported_not_applied():
    s = pd.concat([samples("617", "2015-11-20", 80), samples("1", "2012-07-01", 5), samples("2", "2016-03-01", 3, "negative")], ignore_index=True)
    c = E.crossing_episodes(s, 24)
    assert len(c) == 1 and c.iloc[0]["gauge_id"] == "617" and "validation" in c.iloc[0]["blocks"] and "test" in c.iloc[0]["blocks"]
    p = E.proposed_episode_blocks(s, 24)
    moved = p[p["would_move"]]
    assert set(moved["block"]) == {"test"} and set(moved["episode_home_block"]) == {"validation"}
    assert not p.loc[p["block"] == "gap", "would_move"].any()


def test_aliases_in_one_station_group_form_one_episode():
    s = pd.concat([samples("562", "2016-07-01", 3, group="562"), samples("636", "2016-07-04", 3, group="562")], ignore_index=True)
    p = E.proposed_episode_blocks(s, 24)
    assert p["episode"].nunique() == 1
