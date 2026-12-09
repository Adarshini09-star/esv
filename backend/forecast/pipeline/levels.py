"""River-level features (contract). Real values exist only after a CWC delivery passes validation.

level_features() is the implementation the future models will use. It takes validated readings
(columns gauge_id, obs_time [tz-aware], level_m, quality) and dated thresholds, and never reads a reading after the
issue time t. Until a validated delivery exists, `ObservationsUnavailable` is raised by the loader
(backend/forecast/observations.py) and the API reports observations_unavailable. Nothing here invents a reading.

Quality policy (backend/forecast/quality.py): the "primary" policy uses good readings only; "including_estimated" also
uses estimated readings and sets level_uses_estimated = 1. Suspect and missing readings are never used. Excluded
readings are not interpolated or carried forward: features that would need them are NaN.

Thresholds are resolved per date (threshold_in_force). No date in force, or more than one, gives no threshold:
the latest published value is never substituted for a historical date.
"""
from __future__ import annotations

from datetime import date, datetime

import numpy as np
import pandas as pd

from ..quality import QUALITY_ORDER, check_policy, eligible_mask

MAX_AGE_H = 36           # level_m is NaN if the newest eligible reading is older than this
PAIR_TOLERANCE_H = 12    # a "1 day ago" reading must lie within 12 h of t - 24 h
MIN_DAYS_FOR_MAX_30D = 15

LEVEL_COLUMNS = ["level_m", "level_obs_time", "level_age_hours", "level_minus_warning_m", "level_change_1d_m",
                 "level_change_3d_m", "level_change_7d_m", "level_max_30d_m", "level_readings_30d",
                 "level_readings_excluded_30d", "level_uses_estimated", "level_quality_worst_30d"]


def _latest_at_or_before(r: pd.DataFrame, when: pd.Timestamp, tolerance_h: float | None) -> pd.Series | None:
    c = r[r["obs_time"] <= when]
    if c.empty:
        return None
    row = c.iloc[-1]
    if tolerance_h is not None and (when - row["obs_time"]) > pd.Timedelta(hours=tolerance_h):
        return None
    return row


def threshold_in_force(thresholds: pd.DataFrame | None, gauge_id: str, day: date | datetime | pd.Timestamp,
                       column: str = "warning_level_m") -> tuple[float | None, str]:
    """(value, status) for the IST date `day`. status: ok | missing (no period covers the date, or no table) |
    ambiguous (more than one period covers it) | no_value (the period has no value for this column)."""
    if thresholds is None or thresholds.empty:
        return None, "missing"
    ts = pd.Timestamp(day)
    d = ts.tz_convert("Asia/Kolkata").tz_localize(None).normalize() if ts.tzinfo else ts.normalize()
    th = thresholds[thresholds["gauge_id"].astype(str) == str(gauge_id)]
    ef = pd.to_datetime(th["effective_from"], errors="coerce"); et = pd.to_datetime(th["effective_to"], errors="coerce")
    hit = th[(ef <= d) & (et.isna() | (et >= d))]
    if len(hit) == 0:
        return None, "missing"
    if len(hit) > 1:
        return None, "ambiguous"
    v = pd.to_numeric(hit.iloc[0][column], errors="coerce")
    return (None, "no_value") if pd.isna(v) else (float(v), "ok")


def thresholds_for_days(thresholds: pd.DataFrame | None, gauge_ids: pd.Series, days: pd.Series,
                        column: str = "warning_level_m") -> tuple[pd.Series, pd.Series]:
    """Vectorised threshold_in_force for many (gauge_id, IST date) pairs: same statuses, same values (a unit test
    compares them pair by pair)."""
    idx = gauge_ids.index
    val = pd.Series(np.nan, index=idx, dtype=float); stat = pd.Series("missing", index=idx, dtype=object)
    if thresholds is None or thresholds.empty:
        return val, stat
    d = pd.to_datetime(days, errors="coerce").dt.normalize()
    q = pd.DataFrame({"gauge_id": gauge_ids.astype(str).values, "d": d.values, "_i": np.arange(len(idx))})
    th = thresholds.assign(gauge_id=thresholds["gauge_id"].astype(str), _ef=pd.to_datetime(thresholds["effective_from"], errors="coerce"),
                           _et=pd.to_datetime(thresholds["effective_to"], errors="coerce"), _v=pd.to_numeric(thresholds[column], errors="coerce"))
    j = q.merge(th[["gauge_id", "_ef", "_et", "_v"]], on="gauge_id", how="inner")
    j = j[(j["_ef"] <= j["d"]) & (j["_et"].isna() | (j["_et"] >= j["d"]))]
    n = j.groupby("_i").size()
    first = j.drop_duplicates("_i").set_index("_i")["_v"]
    pos = np.arange(len(idx))
    hits = n.reindex(pos).fillna(0).values
    v = first.reindex(pos).values
    stat_v = np.where(hits == 0, "missing", np.where(hits > 1, "ambiguous", np.where(pd.isna(v), "no_value", "ok")))
    stat_v = np.where(pd.isna(d.values), "missing", stat_v)
    val_v = np.where(stat_v == "ok", v, np.nan)
    return pd.Series(val_v, index=idx, dtype=float), pd.Series(stat_v, index=idx, dtype=object)


def warning_in_force(thresholds: pd.DataFrame | None, gauge_id: str, t) -> float | None:
    return threshold_in_force(thresholds, gauge_id, t)[0]


def level_features(readings: pd.DataFrame, gauge_id: str, t: datetime | pd.Timestamp,
                   thresholds: pd.DataFrame | None = None, policy: str = "primary") -> dict:
    check_policy(policy)
    t = pd.Timestamp(t)
    if t.tzinfo is None:
        raise ValueError("issue time must be timezone-aware")
    r = readings[readings["gauge_id"].astype(str) == str(gauge_id)].copy()
    r["obs_time"] = pd.to_datetime(r["obs_time"], utc=True)
    r = r[r["obs_time"] <= t].sort_values("obs_time")                # nothing after the issue time, ever
    if "quality" not in r:
        r["quality"] = "missing"
    r["quality"] = r["quality"].astype("string").str.strip().str.lower()
    ok = eligible_mask(r, policy)
    use = r[ok]
    out = {c: np.nan for c in LEVEL_COLUMNS}
    out["level_obs_time"] = None
    win_all = r[r["obs_time"] > t - pd.Timedelta(days=30)]
    win = use[use["obs_time"] > t - pd.Timedelta(days=30)]
    out["level_readings_30d"] = int(win["obs_time"].dt.tz_convert("Asia/Kolkata").dt.date.nunique())     # days with an eligible reading
    out["level_readings_excluded_30d"] = int(len(win_all) - len(win))
    q = [x if x in QUALITY_ORDER else "missing" for x in win_all["quality"].fillna("missing").tolist()]
    out["level_quality_worst_30d"] = max(q, key=QUALITY_ORDER.index) if q else "missing"
    used_estimated = False
    now = _latest_at_or_before(use, t, MAX_AGE_H)
    if now is not None:
        used_estimated |= now["quality"] == "estimated"
        out["level_m"] = float(now["level_m"])
        out["level_obs_time"] = now["obs_time"].isoformat()
        out["level_age_hours"] = (t - now["obs_time"]).total_seconds() / 3600
        w = warning_in_force(thresholds, gauge_id, now["obs_time"])
        out["level_minus_warning_m"] = np.nan if w is None else out["level_m"] - w
        for k, hours in ((1, 24), (3, 72), (7, 168)):
            past = _latest_at_or_before(use, t - pd.Timedelta(hours=hours), PAIR_TOLERANCE_H)
            if past is not None:
                used_estimated |= past["quality"] == "estimated"
                out[f"level_change_{k}d_m"] = out["level_m"] - float(past["level_m"])
    if out["level_readings_30d"] >= MIN_DAYS_FOR_MAX_30D:
        out["level_max_30d_m"] = float(win["level_m"].astype(float).max())
        used_estimated |= bool((win["quality"] == "estimated").any())
    out["level_uses_estimated"] = int(bool(used_estimated))
    return out
