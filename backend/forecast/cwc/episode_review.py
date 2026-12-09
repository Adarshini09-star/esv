"""Exceedance episodes that cross temporal-block labels (report only; technical preparation, 3 December 2026).

An episode is readiness._episodes(): positive occurrence samples of one physical station (station_group) whose issue
days are at most H/24 days apart. crossing_episodes() lists every episode whose samples fall in more than one block of
splits.temporal_block (train / validation / test / gap / outside), and proposed_episode_blocks() shows - without
applying it - which samples WOULD move if each episode were kept whole in the block of its first day (the rule that
splits.episode_consistent_blocks already applies to INDOFLOODS episodes). Nothing here changes a split, a label, the
30-day gap or the protected test block; the result is for docs/forecast/FLOOD_EPISODE_BOUNDARY_REVIEW.md and team review.
"""
from __future__ import annotations

import pandas as pd

from ..readiness import _episodes
from ..splits import temporal_block


def crossing_episodes(samples: pd.DataFrame, horizon_h: int) -> pd.DataFrame:
    """samples: gauge_id, station_group, issue_date, cls (positive|negative|unknown|...). One row per crossing episode."""
    p = samples[samples["cls"] == "positive"].copy()
    if p.empty:
        return pd.DataFrame(columns=["episode", "gauge_id", "first_day", "last_day", "days", "samples", "blocks"])
    p["episode"] = _episodes(p, horizon_h // 24)
    p["block"] = temporal_block(pd.to_datetime(p["issue_date"])).values
    n = p.groupby("episode")["block"].nunique()
    x = p[p["episode"].isin(n[n > 1].index)]
    rows = []
    for ep, g in x.groupby("episode"):
        a, b = g["issue_date"].min(), g["issue_date"].max()
        rows.append({"episode": ep, "gauge_id": ",".join(sorted(g["gauge_id"].astype(str).unique())), "first_day": a, "last_day": b,
                     "days": (pd.Timestamp(b) - pd.Timestamp(a)).days + 1, "samples": int(len(g)),
                     "blocks": "; ".join(f"{k}: {v}" for k, v in g["block"].value_counts().sort_index().items())})
    return pd.DataFrame(rows).sort_values(["first_day", "episode"]).reset_index(drop=True)


def proposed_episode_blocks(samples: pd.DataFrame, horizon_h: int) -> pd.DataFrame:
    """For positive samples: current block, the block of their episode's first day, and whether they would move.
    PROPOSAL ONLY: no caller uses this to assign blocks."""
    p = samples[samples["cls"] == "positive"].copy()
    p["episode"] = _episodes(p, horizon_h // 24)
    p["block"] = temporal_block(pd.to_datetime(p["issue_date"])).values
    first = p.sort_values("issue_date").groupby("episode")["block"].first()
    p["episode_home_block"] = p["episode"].map(first)
    p["would_move"] = (p["block"] != p["episode_home_block"]) & (p["block"] != "gap")
    return p[["gauge_id", "station_group", "issue_date", "episode", "block", "episode_home_block", "would_move"]]
