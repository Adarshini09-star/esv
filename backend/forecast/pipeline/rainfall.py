"""Rainfall features from IPED daily catchment rainfall, for any (gauge_id, issue date D).

Generalises M1/IPED/scripts/event_feature_extractor.py from flood-event start dates to every daily issue time, with the
same definitions (lag 1 = IPED day D-1; API decay weights k^1 .. k^10). The newest IPED day used is D-1
(config.RAIN_LAG_DAYS); see backend/forecast/config.py for why. Missing days are never filled.
"""
from __future__ import annotations

import pathlib

import numpy as np
import pandas as pd

from ..config import IPED_PATH, RAIN_LAG_DAYS

WINDOWS = (1, 3, 5, 7, 10, 30)
DECAY = {"085": 0.85, "090": 0.90}
COLUMNS = ["gauge_id", "date", "pcp_mean_mm", "pcp_std_mm", "missing_area_fraction"]


class IpedUnavailable(Exception):
    pass


def load_iped(path: pathlib.Path | str = IPED_PATH, gauges: list[str] | None = None) -> pd.DataFrame:
    """IPED daily catchment table with a string gauge_id and a daily date. Raises IpedUnavailable if absent."""
    path = pathlib.Path(path)
    if not path.exists():
        raise IpedUnavailable(f"IPED file not found at {path}. Copy iped_daily_catchment.parquet from the Member 1 handover "
                              f"(IPED/) to that path, or set TERRASENSE_IPED_PATH.")
    try:
        filters = [("GaugeID", "in", [str(g) for g in gauges])] if gauges else None
        d = pd.read_parquet(path, columns=["GaugeID", "date", "pcp_mean_mm", "pcp_std_mm", "missing_area_fraction"], filters=filters)
    except ImportError as e:  # pyarrow missing
        raise IpedUnavailable(f"Reading IPED needs pyarrow ({e}). Run: pip install -r requirements.txt") from e
    d = d.rename(columns={"GaugeID": "gauge_id"})
    d["gauge_id"] = d["gauge_id"].astype(str)
    d["date"] = pd.to_datetime(d["date"]).dt.normalize()
    return d[COLUMNS]


def _per_gauge(g: pd.DataFrame, lag: int) -> pd.DataFrame:
    """Daily calendar for one gauge with every feature indexed by issue date D (values use days <= D - lag)."""
    g = g.drop_duplicates("date").set_index("date").sort_index()
    cal = pd.date_range(g.index.min(), g.index.max() + pd.Timedelta(days=lag), freq="D")
    g = g.reindex(cal)                                         # absent days become NaN (missing, never zero)
    p = g["pcp_mean_mm"].shift(lag)                           # p at D = IPED day D - lag
    s = g["pcp_std_mm"].shift(lag)
    maf = g["missing_area_fraction"].shift(lag)
    out = pd.DataFrame(index=cal)
    for k in WINDOWS:
        out[f"rain_{k}d_mm"] = p.rolling(k, min_periods=k).sum()          # NaN if any day in the window is missing
    for tag, k in DECAY.items():
        acc = sum(p.shift(j) * k ** (j + 1) for j in range(10))           # lag j+1 weighted k^(j+1)
        out[f"api_k{tag}_mm"] = acc                                        # NaN propagates if any lag is missing
    out["rain_spread_1d_mm"] = s
    out["rain_spread_mean_10d_mm"] = s.rolling(10, min_periods=1).mean()   # nanmean, as in the event extractor
    out["rain_missing_days_10d"] = p.isna().rolling(10, min_periods=1).sum()
    out["rain_missing_days_30d"] = p.isna().rolling(30, min_periods=1).sum()
    # days before the start of the record count as missing
    first = np.arange(len(out))
    out["rain_missing_days_10d"] += np.clip(10 - (first + 1), 0, None)
    out["rain_missing_days_30d"] += np.clip(30 - (first + 1), 0, None)
    out["rain_missing_area_fraction_10d"] = maf.rolling(10, min_periods=1).mean()
    out["iped_latest_day_used"] = (cal - pd.Timedelta(days=lag))
    return out


def rainfall_features(daily: pd.DataFrame, issue: pd.DataFrame, lag: int = RAIN_LAG_DAYS) -> pd.DataFrame:
    """issue: columns gauge_id (str), issue_date (date). Returns one row per issue row, same order, with every rainfall
    feature, the latest IPED day used, and NaN where IPED has no coverage."""
    issue = issue.copy()
    issue["issue_date"] = pd.to_datetime(issue["issue_date"]).dt.normalize()
    parts = []
    for gid, g in daily.groupby("gauge_id", sort=False):
        f = _per_gauge(g, lag)
        f.index.name = "issue_date"
        f = f.reset_index()
        f["gauge_id"] = gid
        parts.append(f)
    feats = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=["gauge_id", "issue_date"])
    out = issue.merge(feats, on=["gauge_id", "issue_date"], how="left")
    for k in (10, 30):                                          # no coverage at all: every day in the window is missing
        out[f"rain_missing_days_{k}d"] = out[f"rain_missing_days_{k}d"].fillna(k)
    return out
