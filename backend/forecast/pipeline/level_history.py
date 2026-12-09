"""Short-term river behaviour known at the 08:00 issue time (used by the river-level model, training and serving alike).

From the exact-08:00 readings (level_change_1d_m, which is already datum-safe and never bridges a missing day):
    prev_change_1d_m        the 1-day change one day earlier (rising or falling faster?)
    abs_change_mean_7d_m    mean size of the 1-day changes over D-6 .. D   (at least 4 of them)
    abs_change_mean_30d_m   the same over D-29 .. D                        (at least 15)
From the other scheduled Manual readings, exact timestamps only, quality good, same datum_reference as the 08:00 reading:
    change_since_1300_m, change_since_1800_m    level at 08:00 D minus the reading at 13:00 / 18:00 on D-1
    change_since_0500_m                         level at 08:00 D minus the reading at 05:00 on D
Every reading used is at or before the issue time. A missing reading gives NaN; nothing is interpolated or substituted.
"""
from __future__ import annotations

import pathlib

import numpy as np
import pandas as pd

HISTORY = ["prev_change_1d_m", "abs_change_mean_7d_m", "abs_change_mean_30d_m"]
SUBDAILY = {"change_since_1300_m": ("13:00:00", 1), "change_since_1800_m": ("18:00:00", 1), "change_since_0500_m": ("05:00:00", 0)}


def load_subdaily(path: pathlib.Path, gauges: list[str] | None = None) -> pd.DataFrame:
    """Good Manual readings at exactly 05:00, 13:00 and 18:00 IST (Arrow filter, so the 7.4 M-row file is never loaded whole)."""
    import pyarrow.compute as pc
    import pyarrow.dataset as ds
    f = None
    for hhmm, _ in SUBDAILY.values():
        c = pc.ends_with(ds.field("obs_time"), pattern=f"T{hhmm}+05:30")
        f = c if f is None else f | c
    f = f & (ds.field("quality") == "good") & (ds.field("stream") == "manual")
    if gauges is not None:
        f = f & ds.field("gauge_id").isin([str(g) for g in gauges])
    t = ds.dataset(str(path)).to_table(columns=["gauge_id", "obs_time", "level_m", "datum_reference"], filter=f).to_pandas()
    t["gauge_id"] = t["gauge_id"].astype(str)
    return t.drop_duplicates(["gauge_id", "obs_time"])


def add_history(raw: pd.DataFrame, subdaily: pd.DataFrame) -> pd.DataFrame:
    """raw: one row per (gauge_id, issue_date) with the level_batch columns, including the 29 days before every date of
    interest. Returns raw plus the columns above (same order and index)."""
    out = raw.copy()
    d = pd.to_datetime(out["issue_date"])
    gid = out["gauge_id"].astype(str)
    for c in HISTORY:
        out[c] = np.nan
    for _, ix in out.groupby(gid, sort=False).groups.items():
        s = pd.Series(out.loc[ix, "level_change_1d_m"].astype(float).values, index=d.loc[ix].values)
        s = s.reindex(pd.date_range(s.index.min(), s.index.max(), freq="D"))
        a = s.abs()
        h = pd.DataFrame({"prev_change_1d_m": s.shift(1), "abs_change_mean_7d_m": a.rolling(7, min_periods=4).mean(),
                          "abs_change_mean_30d_m": a.rolling(30, min_periods=15).mean()})
        for c in HISTORY:
            out.loc[ix, c] = h[c].reindex(d.loc[ix].values).values
    look = subdaily.set_index(["gauge_id", "obs_time"])
    ref = out["qc_datum_reference"].astype(object).fillna("").astype(str)
    for c, (hhmm, back) in SUBDAILY.items():
        key = (d - pd.Timedelta(days=back)).dt.strftime("%Y-%m-%d") + f"T{hhmm}+05:30"
        r = look.reindex(pd.MultiIndex.from_arrays([gid, key]))
        same = (r["datum_reference"].astype(object).fillna("").astype(str).values == ref.values) & (ref.values != "")
        out[c] = np.where(same, out["level_m"].astype(float).values - r["level_m"].astype(float).values, np.nan)
    return out
