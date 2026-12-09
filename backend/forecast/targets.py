"""River-level regression target: the future SCHEDULED 08:00 IST observation (working decision, 3 December 2026).

For issue date D (issue time 08:00 IST on D) and horizon H in {24, 48} hours:
    origin  = the Manual reading at exactly 08:00:00 IST on D        (the current-level input)
    target  = the Manual reading at exactly 08:00:00 IST on D + H/24  (same gauge, same stream)
The target is ONE scheduled reading. It is not the maximum level during the 24 or 48 hours, and nothing here may be
described as such. water_level_max_m / water_level_mean_m are never used.

Pairs are formed by exact calendar-date joins (D -> D+1, D -> D+2), never by shifting rows, because the series has
missing dates: a row shift could pair 08:00 on D with a reading days or months later.

A candidate is every gauge-day D of the gauge's observation period (the eligibility table). It becomes a valid sample
only if all of the following hold; otherwise the FIRST failing reason, in this order, is recorded:
    origin_missing       no Manual reading at exactly 08:00:00 on D (absent, a missing placeholder, or only 08:30)
    origin_quality       the origin reading is not good (suspect / estimated)
    target_missing       no Manual reading at exactly 08:00:00 on D+H/24
    target_quality       the target reading is not good
    stream_mismatch      replaces origin_missing / target_missing when only the OTHER stream (Telemetry) has an exact
                         08:00 reading there: a pair would mix streams, which is rejected
    datum                origin or target day has a mixed / missing datum record, or their datum_reference differs
    rainfall_unavailable IPED has no rainfall for the newest usable day D - RAIN_LAG_DAYS (e.g. after 2023-12-31);
                         such pairs stay in the table as stage-only pairs (stage_only_valid) but are not primary samples
A gauge whose datum is "unresolved" against an external reference (gauge 679: CWC levels vs the INDOFLOODS warning
level) can still give level pairs, because origin and target share CWC's own datum; its target_minus_warning_m is
left empty, so it never counts as a near-warning sample.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .config import ISSUE_TIME_OF_DAY_IST, RAIN_LAG_DAYS

REASONS = ("origin_missing", "origin_quality", "target_missing", "target_quality", "stream_mismatch", "datum", "rainfall_unavailable")
TARGET_NAME = "level_0800_next_m"
TARGET_TEXT = ("River level at the next scheduled 08:00 IST Manual reading, {h} h after issue (metres, CWC Reduced Level). "
               "Not the maximum level during the {h} hours.")


def exact_0800(readings: pd.DataFrame) -> pd.DataFrame:
    """Readings whose own timestamp is exactly 08:00:00.000000 IST (hour 8, minute 0, second 0, no fraction), one per
    (gauge_id, date). An 08:30 reading, or 08:00:00.000001, is never used."""
    r = readings.copy()
    r["gauge_id"] = r["gauge_id"].astype(str)
    t = pd.to_datetime(r["obs_time"], utc=True, format="ISO8601").dt.tz_convert("Asia/Kolkata")
    keep = ((t.dt.hour == ISSUE_TIME_OF_DAY_IST.hour) & (t.dt.minute == ISSUE_TIME_OF_DAY_IST.minute) & (t.dt.second == 0)
            & (t.dt.microsecond == 0) & (t.dt.nanosecond == 0))                  # exactly 08:00:00.000000000
    r = r[keep].assign(date=t[keep].dt.strftime("%Y-%m-%d"), time=t[keep].dt.strftime("%Y-%m-%dT%H:%M:%S%z"))
    r["level_m"] = pd.to_numeric(r["level_m"], errors="coerce")
    r["quality"] = r["quality"].astype(object).astype(str).str.strip().str.lower()
    if r.duplicated(["gauge_id", "date"]).any():
        raise ValueError("more than one exact-08:00 reading for a gauge-day; the delivery should have collapsed duplicates")
    return r[["gauge_id", "date", "time", "level_m", "quality"]]


def rainfall_available(iped: pd.DataFrame | None, keys: pd.DataFrame) -> pd.Series:
    """True where IPED has a rainfall value for day D - RAIN_LAG_DAYS (the newest day a feature may use)."""
    if iped is None or iped.empty:
        return pd.Series(False, index=keys.index)
    have = iped[iped["pcp_mean_mm"].notna()][["gauge_id", "date"]].copy()
    have["date"] = pd.to_datetime(have["date"]).dt.strftime("%Y-%m-%d")
    need = (pd.to_datetime(keys["issue_date"]) - pd.Timedelta(days=RAIN_LAG_DAYS)).dt.strftime("%Y-%m-%d")
    idx = pd.MultiIndex.from_frame(have.assign(gauge_id=have["gauge_id"].astype(str)))
    return pd.Series(pd.MultiIndex.from_arrays([keys["gauge_id"].astype(str), need]).isin(idx), index=keys.index)


def scheduled_pairs(manual: pd.DataFrame, eligibility: pd.DataFrame, horizon_h: int, other_stream: pd.DataFrame | None = None,
                    iped: pd.DataFrame | None = None, warnings: dict | None = None) -> pd.DataFrame:
    """One row per candidate (gauge_id, issue_date) with the pair, its status (valid | excluded) and the reason."""
    if horizon_h not in (24, 48):
        raise ValueError("horizon must be 24 or 48 hours")
    k = horizon_h // 24
    e = eligibility[["gauge_id", "date", "datum_status"] + (["datum_reference"] if "datum_reference" in eligibility else [])].copy()
    e["gauge_id"] = e["gauge_id"].astype(str); e["date"] = e["date"].astype(str)
    if "datum_reference" not in e:
        e["datum_reference"] = ""
    e["datum_reference"] = e["datum_reference"].astype(object).fillna("").astype(str)
    m = exact_0800(manual).set_index(["gauge_id", "date"])
    o = exact_0800(other_stream).set_index(["gauge_id", "date"]) if other_stream is not None and len(other_stream) else None
    day = e.set_index(["gauge_id", "date"])
    c = e[["gauge_id", "date"]].rename(columns={"date": "issue_date"}).drop_duplicates().reset_index(drop=True)
    c["target_date"] = (pd.to_datetime(c["issue_date"]) + pd.Timedelta(days=k)).dt.strftime("%Y-%m-%d")
    ok_i = pd.MultiIndex.from_arrays([c["gauge_id"], c["issue_date"]]); ok_t = pd.MultiIndex.from_arrays([c["gauge_id"], c["target_date"]])
    oi, ot = m.reindex(ok_i), m.reindex(ot_ := ok_t)
    c["origin_time"], c["origin_level_m"], c["origin_quality"] = oi["time"].values, oi["level_m"].values, oi["quality"].values
    c["target_time"], c["target_level_m"], c["target_quality"] = ot["time"].values, ot["level_m"].values, ot["quality"].values
    def other_has(ix):
        if o is None:
            return np.zeros(len(ix), dtype=bool)
        r = o.reindex(ix)
        return (r["quality"].values == "good") & pd.notna(r["level_m"].values)
    oth_i, oth_t = other_has(ok_i), other_has(ot_)
    di, dt = day.reindex(ok_i), day.reindex(ot_)
    datum_bad = (di["datum_reference"].isin(["mixed"]).values | dt["datum_reference"].isin(["mixed"]).values
                 | di["datum_status"].isin(["mixed_within_day", "no_datum_reference", "no_station_record"]).values
                 | dt["datum_status"].isin(["mixed_within_day", "no_datum_reference", "no_station_record"]).values
                 | pd.isna(dt["datum_status"].values)
                 | (di["datum_reference"].fillna("").values != dt["datum_reference"].fillna("").values))
    c["rainfall_available"] = rainfall_available(iped, c).values
    o_has = pd.notna(c["origin_level_m"]).values; t_has = pd.notna(c["target_level_m"]).values
    conds = [
        ("stream_mismatch", ~o_has & oth_i),
        ("origin_missing", ~o_has),
        ("origin_quality", (c["origin_quality"] != "good").values),
        ("stream_mismatch", ~t_has & oth_t),
        ("target_missing", ~t_has),
        ("target_quality", (c["target_quality"] != "good").values),
        ("datum", datum_bad),
    ]
    reason = pd.Series("", index=c.index, dtype=object)
    for name, cond in conds:
        reason = reason.where((reason != "") | ~pd.Series(cond, index=c.index), name)
    c["stage_only_valid"] = (reason == "").values
    reason = reason.where((reason != "") | c["rainfall_available"], "rainfall_unavailable")
    c["exclusion_reason"] = reason
    c["status"] = np.where(reason == "", "valid", "excluded")
    c["horizon_h"] = horizon_h
    c["stream"] = "manual"
    c["datum_reference"] = di["datum_reference"].values
    w = pd.Series(warnings or {}, dtype=float)
    comparable = (di["datum_status"].values == "ok")         # warning level only comparable where the datum is resolved
    c["warning_level_m"] = c["gauge_id"].map(w).where(comparable)
    c["target_minus_warning_m"] = (c["target_level_m"] - c["warning_level_m"]).where(c["status"] == "valid")
    c[TARGET_NAME] = c["target_level_m"].where(c["status"] == "valid")
    return c
