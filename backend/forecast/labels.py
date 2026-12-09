"""Occurrence-label eligibility contract. Nothing is trained here, and no label is produced until real, validated CWC
readings exist. The rules are fixed now so the future training code cannot quietly relax them.

For gauge g, issue time t (exactly 08:00 IST) and horizon H in {24, 48}, the window is (t, t + H].

POSITIVE (label 1)
    At least one reading in the window that is eligible under the quality policy (good only, by default) reaches or
    exceeds the warning level in force on that reading's IST date, on a gauge-day that is valid evidence
    (eligibility table: eligible_positive_evidence, i.e. counts consistent, an unambiguous threshold, resolved datum).
NEGATIVE (label 0)
    Every IST date the window touches is a complete, clean gauge-day in the eligibility table (all expected readings
    present, counts consistent, no suspect reading, no estimated reading under the primary policy, an unambiguous
    warning level, resolved datum); the window contains at least one eligible reading; every eligible reading is below
    its date's warning level; and the window contains no excluded (suspect, missing or, under the primary policy,
    estimated) reading.
UNKNOWN (no label)
    Everything else: incomplete or quarantined coverage, a missing or ambiguous threshold, a suspect or missing reading,
    an unresolved datum, a gauge-day absent from the eligibility table, or no eligible reading in the window.

RIVER-LEVEL REGRESSION IS NOT DEFINED HERE
    This module defines occurrence labels only. The river-level regression target is the next scheduled 08:00 IST
    Manual reading (backend/forecast/targets.py, scheduled_pairs). The earlier window-maximum target (level_target,
    "max level in (t, t + H] minus warning") was removed on 3 December 2026 so that no code can train on it.

UNKNOWN IS NEVER NEGATIVE: training_label() raises for it, and the batch helper drops it, reporting the count.
The rule on dates is deliberately conservative: day D itself must be complete even when its single 08:00 reading
precedes t, because a partial day D can hide a later reading inside the window.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from .cwc.eligibility import negative_day_reasons
from .issue_time import validate as validate_issue_time
from .pipeline.levels import threshold_in_force
from .quality import check_policy, eligible_mask

HORIZONS = (24, 48)


@dataclass
class LabelResult:
    gauge_id: str
    issue_time: str
    horizon_h: int
    status: str                      # positive | negative | unknown
    label: int | None                # 1 | 0 | None
    reasons: list = field(default_factory=list)
    readings_in_window: int = 0
    eligible_readings_in_window: int = 0
    max_eligible_level_m: float | None = None
    uses_estimated: bool = False
    policy: str = "primary"


def training_label(r: LabelResult) -> int:
    """The only way a label reaches training code. Unknown raises: it can never be turned into 0."""
    if r.status == "unknown" or r.label is None:
        raise ValueError(f"Unknown label for gauge {r.gauge_id} at {r.issue_time}: {r.reasons}. Unknown is never negative.")
    return int(r.label)


def datum_change_in(el: pd.DataFrame, days) -> bool:
    """True if the touched days carry more than one non-empty datum_reference (eligibility.py)."""
    if "datum_reference" not in el.columns:
        return False
    refs = {str(el.loc[d, "datum_reference"]) for d in days if d in el.index}
    return len({r for r in refs if r not in ("", "nan", "None")}) > 1


def _day_ok_for_negative(row: pd.Series, policy: str) -> tuple[bool, str]:
    """The shared rule in backend/forecast/cwc/eligibility.negative_day_reasons, applied to one gauge-day."""
    why = negative_day_reasons(row, policy)
    return (not why), (f"{row.name}: {'; '.join(why)}" if why else "")       # the eligibility table is indexed by date


def occurrence_label(readings: pd.DataFrame, eligibility: pd.DataFrame, thresholds: pd.DataFrame | None,
                     gauge_id: str, issue_time, horizon_h: int, policy: str = "primary") -> LabelResult:
    check_policy(policy)
    if horizon_h not in HORIZONS:
        raise ValueError("horizon must be 24 or 48 hours")
    t = pd.Timestamp(validate_issue_time(issue_time))
    end = t + pd.Timedelta(hours=horizon_h)
    res = LabelResult(str(gauge_id), t.isoformat(), horizon_h, "unknown", None, policy=policy)

    r = readings[readings["gauge_id"].astype(str) == str(gauge_id)].copy()
    r["obs_time"] = pd.to_datetime(r["obs_time"], utc=True)
    r["quality"] = r["quality"].astype("string").str.strip().str.lower()
    win = r[(r["obs_time"] > t) & (r["obs_time"] <= end)].copy()
    win["date"] = win["obs_time"].dt.tz_convert("Asia/Kolkata").dt.strftime("%Y-%m-%d")
    res.readings_in_window = int(len(win))

    el = eligibility[eligibility["gauge_id"].astype(str) == str(gauge_id)].set_index("date")
    days = pd.date_range(t.tz_convert("Asia/Kolkata").normalize().tz_localize(None),
                         end.tz_convert("Asia/Kolkata").normalize().tz_localize(None), freq="D").strftime("%Y-%m-%d")

    ok = eligible_mask(win, policy)
    good = win[ok].copy()
    good["warning"] = [threshold_in_force(thresholds, gauge_id, pd.Timestamp(d))[0] for d in good["date"]]
    def _evidence(d):            # the day's counts are consistent, its threshold unambiguous and its datum resolved
        if d not in el.index:
            return False
        row = el.loc[d]
        return (row["count_check"] == "consistent" and row["threshold_status"] == "ok" and row["datum_status"] == "ok"
                and row["coverage_status"] != "no_availability_row")
    good["evidence"] = [_evidence(d) for d in good["date"]]
    valid = good[good["evidence"] & good["warning"].notna()]
    res.eligible_readings_in_window = int(len(valid))
    if len(valid):
        res.max_eligible_level_m = float(valid["level_m"].astype(float).max())
        res.uses_estimated = bool((valid["quality"] == "estimated").any())

    # POSITIVE: one valid eligible reading at or above its date's warning level is enough
    hit = valid[valid["level_m"].astype(float) >= valid["warning"].astype(float)]
    if len(hit):
        res.status, res.label = "positive", 1
        res.reasons = [f"reading at {hit.iloc[0]['obs_time'].isoformat()} reached the warning level"]
        res.uses_estimated = bool((hit["quality"] == "estimated").any())
        return res

    # NEGATIVE only if every touched day is complete and clean, and nothing in the window was excluded
    why = []
    for d in days:
        if d not in el.index:
            why.append(f"{d}: no gauge-day in the eligibility table")
            continue
        okd, reason = _day_ok_for_negative(el.loc[d], policy)
        if not okd:
            why.append(reason)
    if datum_change_in(el, days):
        why.append("datum reference changes within the window")
    excluded = win[~ok]
    if len(excluded):
        why.append(f"{len(excluded)} reading(s) in the window excluded by the quality policy "
                   f"({', '.join(sorted(set(excluded['quality'].fillna('missing'))))})")
    if len(valid) == 0:
        why.append("no eligible reading in the window")
    if len(good) and good["warning"].isna().any():
        why.append("a reading's date has no unambiguous warning level")
    if why:
        res.reasons = why
        return res
    res.status, res.label = "negative", 0
    res.reasons = [f"{len(valid)} eligible reading(s), all below the warning level; all {len(days)} day(s) complete"]
    return res


def label_many(readings, eligibility, thresholds, keys: pd.DataFrame, horizon_h: int, policy: str = "primary") -> tuple[pd.DataFrame, dict]:
    """keys: gauge_id, issue_time. Returns (labelled rows: positives and negatives only, counts by status). Unknown rows
    are dropped and counted, never kept as 0."""
    rows = [occurrence_label(readings, eligibility, thresholds, g, it, horizon_h, policy) for g, it in zip(keys["gauge_id"], keys["issue_time"])]
    counts = {s: sum(r.status == s for r in rows) for s in ("positive", "negative", "unknown")}
    kept = [r for r in rows if r.status != "unknown"]
    df = pd.DataFrame([{"gauge_id": r.gauge_id, "issue_time": r.issue_time, "horizon_h": r.horizon_h, "label": training_label(r),
                        "uses_estimated": r.uses_estimated, "policy": r.policy} for r in kept])
    return df, counts
