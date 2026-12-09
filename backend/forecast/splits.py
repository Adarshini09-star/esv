"""Split and grouping framework for both forecasting tasks. No random row-level splitting anywhere.

1. Temporal blocks (config): train 1991-2010, validation 2011-2015, test 2016-2020, with a gap of SPLIT_GAP_DAYS on both
   sides of each boundary; samples inside a gap are dropped. The test block is for one final evaluation only:
   `assert_not_test()` guards model selection code.
2. Episodes: samples near a recorded flood (INDOFLOODS start-end, widened by the horizon and a lead) share an episode id;
   an episode belongs to the block of its first day, and its samples in other blocks are dropped.
3. Physical groups: `station_group` from the station table (562 and 636 are one station; 4 other duplicate pairs and
   8 neighbouring stations are grouped). Unseen-gauge holdouts always move whole groups.
4. Sub-basins: harmonised basin + first tributary of the river path (e.g. "Krishna/Bhima"), a proxy because no river
   network is available. Sub-basin holdouts move whole sub-basins.
5. Datum-suspect gauges and events (Phase 1 audit: 11 gauges, 170 events) and regulated stations (reservoir, barrage)
   are flagged for exclusion or separate reporting; they are never silently mixed in.
6. Preprocessing statistics are fitted on the training block only (`TrainOnlyScaler`).
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass

import numpy as np
import pandas as pd

from .config import SPLIT_GAP_DAYS, TEST_YEARS, TRAIN_YEARS, VALIDATION_YEARS, LONGEST_FEATURE_WINDOW_DAYS, HORIZONS_H

BLOCKS = {"train": TRAIN_YEARS, "validation": VALIDATION_YEARS, "test": TEST_YEARS}
assert SPLIT_GAP_DAYS >= LONGEST_FEATURE_WINDOW_DAYS and SPLIT_GAP_DAYS * 24 >= max(HORIZONS_H)


def boundaries() -> list[pd.Timestamp]:
    return [pd.Timestamp(f"{VALIDATION_YEARS[0]}-01-01"), pd.Timestamp(f"{TEST_YEARS[0]}-01-01")]


def temporal_block(issue_date: pd.Series, gap_days: int = SPLIT_GAP_DAYS) -> pd.Series:
    """'train' | 'validation' | 'test' | 'gap' | 'outside' for each issue date."""
    if gap_days < SPLIT_GAP_DAYS:
        raise ValueError(f"gap must be at least {SPLIT_GAP_DAYS} days")
    d = pd.to_datetime(issue_date).dt.normalize()
    y = d.dt.year
    out = pd.Series("outside", index=d.index, dtype=object)
    for name, (a, b) in BLOCKS.items():
        out[(y >= a) & (y <= b)] = name
    g = pd.Timedelta(days=gap_days)
    for b in boundaries():
        out[(d >= b - g) & (d < b + g)] = "gap"
    return out


def assert_not_test(blocks: pd.Series) -> None:
    """Call in any tuning or model-selection code path. The 2016-2020 block must not influence model choice."""
    if (blocks == "test").any():
        raise RuntimeError("Test-block samples reached a model-selection step")


def episodes(events: pd.DataFrame, horizon_h: int, lead_days: int = 3) -> pd.DataFrame:
    """events: gauge_id, start_date, end_date (INDOFLOODS). Returns gauge_id, episode_id, first_day, last_day: the span in
    which an issue date's forecast window can touch the event. Overlapping spans at one gauge are merged."""
    e = events[["gauge_id", "start_date", "end_date"]].copy()
    e["first_day"] = pd.to_datetime(e["start_date"]) - pd.Timedelta(days=lead_days) - pd.Timedelta(hours=horizon_h)
    e["last_day"] = pd.to_datetime(e["end_date"]).fillna(pd.to_datetime(e["start_date"]))
    e["first_day"] = e["first_day"].dt.normalize()
    rows = []
    for gid, g in e.sort_values(["gauge_id", "first_day"]).groupby("gauge_id"):
        cur = None
        for r in g.itertuples():
            if cur and r.first_day <= cur[1]:
                cur[1] = max(cur[1], r.last_day)
            else:
                if cur: rows.append((gid, *cur))
                cur = [r.first_day, r.last_day]
        if cur: rows.append((gid, *cur))
    out = pd.DataFrame(rows, columns=["gauge_id", "first_day", "last_day"])
    out["episode_id"] = out["gauge_id"] + ":" + out["first_day"].dt.strftime("%Y-%m-%d")
    return out


def assign_episodes(samples: pd.DataFrame, eps: pd.DataFrame) -> pd.Series:
    """Episode id for each (gauge_id, issue_date), or None outside every episode."""
    s = samples[["gauge_id", "issue_date"]].copy(); s["_i"] = np.arange(len(s)); s["issue_date"] = pd.to_datetime(s["issue_date"])
    m = s.merge(eps, on="gauge_id", how="inner")
    m = m[(m["issue_date"] >= m["first_day"]) & (m["issue_date"] <= m["last_day"])]
    out = pd.Series([None] * len(s), index=samples.index, dtype=object)
    out.iloc[m["_i"].values] = m["episode_id"].values
    return out


def episode_consistent_blocks(samples: pd.DataFrame, eps: pd.DataFrame, gap_days: int = SPLIT_GAP_DAYS) -> pd.Series:
    """Temporal block per sample, with every episode kept whole: samples of an episode outside the block of its first
    day become 'dropped_episode'."""
    blk = temporal_block(samples["issue_date"], gap_days)
    ep = assign_episodes(samples, eps)
    first_blk = temporal_block(eps["first_day"], gap_days).set_axis(eps["episode_id"])
    first_blk = first_blk[~first_blk.index.duplicated()]
    home = ep.map(first_blk)
    conflict = ep.notna() & (home != blk) & (blk != "gap")
    return blk.where(~conflict, "dropped_episode")


def subbasin(stations: pd.DataFrame) -> pd.Series:
    river = stations["river"].fillna("").str.replace(" ", "", regex=False).str.lower()
    first_trib = river.str.split("/").str[:2].str.join("/")
    return stations["basin"].fillna("Unassigned") + " | " + first_trib


def _stable_fraction(key: str, seed: int) -> float:
    return int(hashlib.sha256(f"{seed}:{key}".encode()).hexdigest()[:8], 16) / 0xFFFFFFFF


def holdout_groups(groups: pd.Series, fraction: float = 0.2, seed: int = 42) -> set:
    """Deterministic choice of whole groups to hold out (same answer on every machine)."""
    uniq = sorted(set(groups.dropna().astype(str)))
    return {g for g in uniq if _stable_fraction(g, seed) < fraction}


@dataclass
class GaugeFlags:
    datum_suspect_gauges: set
    datum_suspect_events: set
    regulated_gauges: set


def gauge_flags(station_features: pd.DataFrame, v2_profiles: pd.DataFrame, v2_events: pd.DataFrame, exceedance_limit_m: float = 20.0) -> GaugeFlags:
    """Phase 1 audit definitions. datum-suspect gauges: V2 datum_caution (every recorded peak > 2 m above warning).
    datum-suspect events: events at those gauges plus events more than 20 m above warning."""
    gauges = {g.replace("INDOFLOODS-gauge-", "") for g in v2_profiles.loc[v2_profiles["datum_caution"].astype(bool), "GaugeID"].astype(str)}
    ev_gauge = v2_events["GaugeID"].astype(str).str.replace("INDOFLOODS-gauge-", "", regex=False)
    sus = v2_events[ev_gauge.isin(gauges) | (v2_events["exceedance_m"] > exceedance_limit_m)]["EventID"].astype(str)
    reg = set(station_features.loc[station_features["is_regulated"] == 1, "gauge_id"].astype(str))
    return GaugeFlags(gauges, set(sus), reg)


class TrainOnlyScaler:
    """Standardisation fitted on training-block rows only; refuses to fit on anything else."""
    def fit(self, X: pd.DataFrame, blocks: pd.Series):
        if not (blocks == "train").all():
            raise ValueError("Preprocessing statistics may be fitted on training-block rows only")
        self.mean_ = X.mean(numeric_only=True); self.std_ = X.std(numeric_only=True).replace(0, 1.0)
        return self

    def transform(self, X: pd.DataFrame) -> pd.DataFrame:
        cols = self.mean_.index
        return (X[cols] - self.mean_) / self.std_
