"""Station-alias tools (report only and opt-in; technical preparation, 3 December 2026).

Two INDOFLOODS gauge-id pairs carry one and the same CWC NWDP series in the validated delivery: 208/294 (Nanipalsan)
and 562/636 (Gopalkheda). The station catalog already puts each pair in one station_group, so splits keep them
together; but every sample exists twice. docs/forecast/STATION_ALIAS_REVIEW.md documents the evidence.

Nothing in the project calls these functions. They never delete a gauge id, never edit a dataset and never change a
label, a split or a readiness count. dedupe_samples() returns a NEW frame and is only to be used once the team has
approved the canonical mapping (docs/forecast/CANONICAL_STATION_MAP_PROPOSAL.csv, status "proposed").
"""
from __future__ import annotations

import pathlib

import pandas as pd

from .. import targets

PROPOSAL = pathlib.Path(__file__).resolve().parents[3] / "docs" / "forecast" / "CANONICAL_STATION_MAP_PROPOSAL.csv"
COMPARE = ["obs_time", "level_m", "quality"]


def identical_series(manual: pd.DataFrame) -> pd.DataFrame:
    """Pairs of gauge ids whose exact-08:00 Manual series are identical (same timestamps, levels and quality flags).
    One row per pair with the number of readings. Report only."""
    r = targets.exact_0800(manual)
    sig = {}
    for gid, g in r.groupby("gauge_id"):
        key = pd.util.hash_pandas_object(g[["date", "level_m", "quality"]].sort_values("date").reset_index(drop=True), index=False).sum()
        sig.setdefault((len(g), int(key)), []).append(gid)
    rows = []
    for (n, _), ids in sig.items():
        ids = sorted(ids, key=lambda x: (len(x), x))
        for i in range(len(ids)):
            for j in range(i + 1, len(ids)):
                a, b = r[r["gauge_id"] == ids[i]], r[r["gauge_id"] == ids[j]]
                same = a[["date", "level_m", "quality"]].sort_values("date").reset_index(drop=True).equals(
                    b[["date", "level_m", "quality"]].sort_values("date").reset_index(drop=True))
                if same and n > 0:
                    rows.append({"gauge_id_a": ids[i], "gauge_id_b": ids[j], "readings": int(n)})
    return pd.DataFrame(rows, columns=["gauge_id_a", "gauge_id_b", "readings"])


def load_proposal(path: pathlib.Path = PROPOSAL) -> pd.DataFrame:
    return pd.read_csv(path, dtype=str)


def dedupe_samples(samples: pd.DataFrame, mapping: pd.DataFrame, approved_only: bool = True,
                   key: tuple = ("issue_date",)) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(kept, dropped): for each mapped alias, rows whose canonical id already has the same key are moved to `dropped`.
    Rows of an alias with no canonical twin are kept (with their own gauge id). By default only mapping rows whose status
    is 'approved' are applied, so the proposal file changes nothing until the team approves it."""
    m = mapping.copy()
    if approved_only:
        m = m[m["status"].str.strip().str.lower() == "approved"]
    m = m[m["gauge_id"] != m["proposed_canonical_id"]]
    alias_of = dict(zip(m["gauge_id"], m["proposed_canonical_id"]))
    s = samples.copy()
    s["_canon"] = s["gauge_id"].astype(str).map(alias_of).fillna(s["gauge_id"].astype(str))
    s["_is_alias"] = s["gauge_id"].astype(str).isin(alias_of)
    canon_keys = s.loc[~s["_is_alias"], ["_canon", *key]].drop_duplicates()
    hit = s[s["_is_alias"]].reset_index().merge(canon_keys, on=["_canon", *key], how="inner")["index"]
    drop = s.index.isin(hit)
    out = s.drop(columns=["_canon", "_is_alias"])
    return out[~drop], out[drop]
