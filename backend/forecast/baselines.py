"""Baselines for both tasks.

Occurrence
    event_frequency_table(): gauge x month historical event frequency from INDOFLOODS. Descriptive evidence only:
    LABEL says what it is. It is not a trained classifier and not a probability of future flooding.
River level (interfaces; unavailable until validated CWC readings exist)
    PersistenceBaseline:  future level = current observed level
    LinearTrendBaseline:  future level = current level + (last 24 h change) x horizon / 24 h
    ClimatologyBaseline:  gauge x month median daily level, fitted on training-block readings only
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .observations import ObservationsUnavailable
from .config import TRAIN_YEARS

LABEL = "Historical event frequency — not a validated probability of future flooding."


def _record_years(record_start, record_end, month: int, years: tuple[int, int] | None) -> list[int]:
    a, b = pd.Timestamp(record_start), pd.Timestamp(record_end)
    ys = []
    for y in range(a.year, b.year + 1):
        m0 = pd.Timestamp(year=y, month=month, day=1); m1 = m0 + pd.offsets.MonthEnd(0)
        if m1 >= a and m0 <= b and (years is None or years[0] <= y <= years[1]):
            ys.append(y)
    return ys


def event_frequency_table(events: pd.DataFrame, stations: pd.DataFrame, years: tuple[int, int] | None = None) -> pd.DataFrame:
    """events: gauge_id, start_date. stations: gauge_id, record_start, record_end.
    years: restrict to a year range (use config.TRAIN_YEARS when the table serves as a model baseline)."""
    ev = events[["gauge_id", "start_date"]].copy()
    ev["start_date"] = pd.to_datetime(ev["start_date"]); ev["year"] = ev["start_date"].dt.year; ev["month"] = ev["start_date"].dt.month
    rows = []
    for st in stations.itertuples():
        g = ev[ev["gauge_id"] == st.gauge_id]
        for m in range(1, 13):
            ys = _record_years(st.record_start, st.record_end, m, years)
            gm = g[(g["month"] == m) & g["year"].isin(ys)]
            n_years = len(ys)
            rows.append({"gauge_id": st.gauge_id, "month": m, "record_years": n_years, "events_started": len(gm),
                         "years_with_event": int(gm["year"].nunique()),
                         "share_of_years_with_event": (gm["year"].nunique() / n_years) if n_years else np.nan,
                         "events_per_year": (len(gm) / n_years) if n_years else np.nan})
    out = pd.DataFrame(rows)
    out.attrs["label"] = LABEL
    return out


def training_event_frequency(events, stations):
    return event_frequency_table(events, stations, years=TRAIN_YEARS)


class _LevelBaseline:
    name = "level baseline"
    requires = ("level_m",)

    def __init__(self, horizon_h: int):
        if horizon_h not in (24, 48):
            raise ValueError("horizon must be 24 or 48 hours")
        self.horizon_h = horizon_h

    def _check(self, X: pd.DataFrame):
        for c in self.requires:
            if c not in X or X[c].isna().all():
                raise ObservationsUnavailable(f"{self.name} needs observed river levels ({c}); none are available")

    def predict(self, X: pd.DataFrame) -> pd.Series:
        raise NotImplementedError


class PersistenceBaseline(_LevelBaseline):
    name = "persistence"

    def predict(self, X):
        self._check(X)
        return X["level_m"].copy()                   # NaN where the current level is missing: never filled


class LinearTrendBaseline(_LevelBaseline):
    name = "linear trend (last 24 h)"
    requires = ("level_m", "level_change_1d_m")

    def predict(self, X):
        self._check(X)
        return X["level_m"] + X["level_change_1d_m"] * (self.horizon_h / 24.0)


class ClimatologyBaseline(_LevelBaseline):
    name = "gauge x month median level"
    requires = ()

    def fit(self, readings: pd.DataFrame, blocks: pd.Series):
        """readings: gauge_id, obs_time, level_m; blocks: temporal block per reading (training rows only are used)."""
        if readings.empty or readings["level_m"].isna().all():
            raise ObservationsUnavailable("climatology needs observed river levels; none are available")
        r = readings[blocks == "train"]
        m = pd.to_datetime(r["obs_time"], utc=True).dt.tz_convert("Asia/Kolkata").dt.month
        self.table_ = r.assign(month=m).groupby(["gauge_id", "month"])["level_m"].median()
        return self

    def predict(self, X):
        if not hasattr(self, "table_"):
            raise ObservationsUnavailable("climatology baseline has not been fitted (no observed levels)")
        key = list(zip(X["gauge_id"], X["issue_month"]))
        return pd.Series([self.table_.get(k, np.nan) for k in key], index=X.index)
