"""Stage 8 aggregate views over the historical research data (read-only).

Every statistic is built from the same frames and rules as the station and event pages in service.py:
  * "included" events = not excluded by classification v4 AND a published danger level (severe is defined), exactly as
    ResearchStore.national_prior() and ResearchStore._history();
  * severe = the derived flag (peak level reached the danger level), never INDOFLOODS' published flood type;
  * station rates come from ResearchStore.station_list(), which calls the station page's own _history();
  * experimental probabilities come from the same frozen model and the same eligibility() decision as the event page.
Missing values stay missing: they are counted and reported, never replaced by zero. Nothing here changes the data,
the model, its features, the eligibility rules or the historical-rate calculation.
"""
from __future__ import annotations

import math
from typing import Any, Dict, List

import numpy as np
import pandas as pd

from backend.research.service import FEATURES, InvalidId, NotFound, ResearchStore, _num

DEFINITION = ("Included events: recorded events that pass the classification v4 data-quality review and have a published danger "
              "level. Severe: the event's peak level reached the danger level. Same definitions as the station pages.")
# Approved Stage 5R held-out evaluation, quoted from docs/research/limitations.md (not recomputed here).
APPROVED_EVALUATION = {
    "text": ("On the held-out years the model's advantage over the station's historical rate alone was small and uncertain: "
             "PR-AUC 0.543 against 0.487 (difference +0.057, 95% CI -0.011 to +0.121)."),
    "pr_auc_model": 0.543, "pr_auc_historical_rate": 0.487, "difference": 0.057, "ci95": [-0.011, 0.121],
    "source": "Stage 5R approved evaluation (docs/research/limitations.md)",
}
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
DURATION_BINS = [(1, 1, "1 day"), (2, 2, "2 days"), (3, 5, "3-5 days"), (6, 10, "6-10 days"), (11, 30, "11-30 days"), (31, None, "over 30 days")]
# half-open [lo, hi): an event whose peak equals the danger level reached it (severe), so 0 falls in the first "at or above" bin
EXCEED_BINS = [(None, -2, "more than 2 m below"), (-2, -1, "1-2 m below"), (-1, -0.5, "0.5-1 m below"), (-0.5, 0, "up to 0.5 m below"),
               (0, 0.5, "at or up to 0.5 m above"), (0.5, 1, "0.5-1 m above"), (1, 2, "1-2 m above"), (2, None, "2 m or more above")]


def _share(k: int, n: int):
    return k / n if n else None


def _frames(s: ResearchStore):
    ev = s.events.merge(s.stations[["gauge_id", "state", "basin", "station_type", "station_name"]], on="gauge_id", how="left")
    ev["year"] = ev.start_date.str[:4].astype(int)
    ev["month"] = ev.start_date.str[5:7].astype(int)
    inc = ev[~ev.excluded & ev.severe.notna()].copy()
    inc["severe"] = inc.severe.astype(bool)
    return ev, inc


def _counts(df: pd.DataFrame) -> Dict[str, Any]:
    n = int(len(df)); k = int(df.severe.sum()) if n else 0
    return {"included_events": n, "severe_events": k, "severe_share": _share(k, n)}


def _group(df: pd.DataFrame, key: str, order=None) -> List[Dict[str, Any]]:
    keys = order if order is not None else sorted(df[key].dropna().unique().tolist())
    return [{key: k, **_counts(df[df[key] == k])} for k in keys]


def _median(x: pd.Series):
    x = x.dropna()
    return float(x.median()) if len(x) else None


# ------------------------------------------------------------------ overview
def overview(s: ResearchStore) -> Dict[str, Any]:
    ev, inc = _frames(s)
    st = s.station_list()
    npr = s.national_prior()
    elig = s.eligibility_map()
    el = ev[ev.event_id.map(elig)]
    station_rates = [x["historical_rate"] for x in st if x["rate_basis"] == "station"]
    bins = [{"from": i / 10, "to": (i + 1) / 10, "stations": 0} for i in range(10)]
    for r in station_rates:
        bins[min(int(r * 10), 9)]["stations"] += 1
    decades = sorted(set((inc.year // 10 * 10).tolist()))
    inc = inc.assign(decade=inc.year // 10 * 10)
    return {
        "definition": DEFINITION,
        "totals": {
            "stations": int(len(s.stations)), "states": int(s.stations.state.nunique()), "basins": int(s.stations.basin.nunique()),
            "rivers": int(s.stations.river.nunique()),
            "events_recorded": int(len(ev)), "events_excluded": int(ev.excluded.sum()),
            "events_without_danger_level": int((~ev.excluded & ev.severe.isna()).sum()),
            "events_included": int(len(inc)), "severe_events": int(inc.severe.sum()),
            "first_event": ev.start_date.min(), "last_event": ev.end_date.max(),
        },
        "national_average": npr,
        "station_types": s.stations.station_type.value_counts().to_dict(),
        "rate_basis_counts": pd.Series([x["rate_basis"] for x in st]).value_counts().to_dict(),
        "station_rate_distribution": {"bins": bins, "stations": len(station_rates),
                                      "note": "Stations with their own rate (at least 3 included events). Reservoirs, stations without a danger level and stations using the national average are not in this chart."},
        "by_month": [{"month": MONTHS[m - 1], **_counts(inc[inc.month == m])} for m in range(1, 13)],
        "by_decade": [{"decade": f"{d}s", **_counts(inc[inc.decade == d])} for d in decades],
        "by_state": _group(inc, "state"),
        "stations": [{k: x[k] for k in ("gauge_id", "station_name", "state", "basin", "river", "station_type", "latitude", "longitude",
                                        "historical_rate", "rate_basis", "recorded_events", "eligible_events")} for x in st],
        "experimental_model": {
            "eligible_events": int(len(el)), "river_stations_with_eligible_events": int((pd.Series([x["eligible_events"] for x in st]) > 0).sum()),
            "in_sample_events": int(el.model_period.isin(["train_before_2010", "validation_2010_2015"]).sum()),
            "held_out_events": int((el.model_period == "test_2016_2020").sum()),
        },
        "live_data": False,
    }


# ------------------------------------------------------------------ analytics
def _bin_counts(df: pd.DataFrame, col: str, bins, inclusive_int: bool) -> List[Dict[str, Any]]:
    out = []
    for lo, hi, label in bins:
        if inclusive_int:
            m = (df[col] >= lo) & ((df[col] <= hi) if hi is not None else True)
        else:
            m = ((df[col] >= lo) if lo is not None else True) & ((df[col] < hi) if hi is not None else True)
        out.append({"bin": label, **_counts(df[m & df[col].notna()])})
    return out


def analytics(s: ResearchStore) -> Dict[str, Any]:
    ev, inc = _frames(s)
    inc = inc.assign(exceed=inc.peak_level_m - inc.danger_level_m, above_warning=inc.peak_level_m - inc.warning_level_m)
    rain = {}
    for k in ("T1d", "T3d", "T7d", "T10d"):
        have = inc[inc[k].notna()]
        rain[k] = {"severe_median_mm": _median(have[have.severe][k]), "not_severe_median_mm": _median(have[~have.severe][k]),
                   "events_with_value": int(len(have)), "events_missing": int(inc[k].isna().sum())}
    years = sorted(inc.year.unique().tolist())
    return {
        "definition": DEFINITION,
        "duration": {"bins": _bin_counts(inc, "duration_days", DURATION_BINS, True),
                     "median_days_severe": _median(inc[inc.severe].duration_days), "median_days_not_severe": _median(inc[~inc.severe].duration_days),
                     "events_missing": int(inc.duration_days.isna().sum())},
        "peak_vs_danger": {"bins": _bin_counts(inc, "exceed", EXCEED_BINS, False),
                           "note": "Peak level minus the published danger level, in metres. Events at or above 0 m are the severe events.",
                           "median_m_above_warning": _median(inc.above_warning)},
        "rainfall": {"windows": rain, "source": s.config["rainfall"]["source"], "timing_caveat": s.config["rainfall"]["timing_caveat"],
                     "note": "Medians of historical rainfall totals for included events, split by whether the event became severe. Statistical association only; rainfall is not shown to cause severity."},
        "seasonality": [{"month": MONTHS[m - 1], **_counts(inc[inc.month == m])} for m in range(1, 13)],
        "by_year": [{"year": y, **_counts(inc[inc.year == y])} for y in years],
        "by_basin": _group(inc, "basin"),
        "by_state": _group(inc, "state"),
        "by_station_type": _group(inc, "station_type", ["river", "reservoir", "barrage", "unknown"]),
        "live_data": False,
    }


def compare(s: ResearchStore, ids: List[str]) -> Dict[str, Any]:
    if not 2 <= len(ids) <= 4 or len(set(ids)) != len(ids):
        raise InvalidId("Choose between 2 and 4 different stations to compare.")
    _, inc = _frames(s)
    st = {x["gauge_id"]: x for x in s.station_list()}
    out = []
    for g in ids:
        row = s._station_row(g)                      # validates the id (400 / 404 as on the station page)
        mine = inc[inc.station_group == row.station_group]
        out.append({**st[g],
                    "warning_level_m": _num(row.warning_m), "danger_level_m": _num(row.danger_m),
                    "median_duration_days": _median(mine.duration_days),
                    "median_peak_minus_danger_m": _median(mine.peak_level_m - mine.danger_level_m),
                    "median_T3d_mm": _median(mine.T3d), "median_T7d_mm": _median(mine.T7d),
                    "by_month": [{"month": MONTHS[m - 1], **_counts(mine[mine.month == m])} for m in range(1, 13)],
                    "period": [mine.start_date.min(), mine.end_date.max()] if len(mine) else None})
    return {"definition": DEFINITION, "stations": out, "live_data": False}


# ------------------------------------------------------------------ experimental model cohort
def cohort(s: ResearchStore) -> Dict[str, Any]:
    if s.model is None:
        return {"available": False, "reason": "The frozen model could not be loaded on the server; no probabilities are produced.", "events": []}
    elig = s.eligibility_map()
    e = s.events[s.events.event_id.map(elig)].merge(s.stations[["gauge_id", "station_name", "state"]], on="gauge_id")
    p = s.model.predict_proba(pd.DataFrame(e[FEATURES].astype(float).values, columns=FEATURES))[:, 1]
    e = e.assign(probability=p, sample=np.where(e.model_period == "test_2016_2020", "held_out", "in_sample"))
    groups = {}
    for name, g in e.groupby("sample"):
        groups[name] = {"events": int(len(g)), "stations": int(g.gauge_id.nunique()),
                        "mean_estimate": float(g.probability.mean()), "mean_historical_rate": float(g.hist_severe_rate.mean()),
                        "observed_severe_share": float(g.severe.astype(bool).mean()),
                        "correlation_estimate_vs_historical_rate": float(np.corrcoef(g.probability, g.hist_severe_rate)[0, 1])}
    # compact rows (rounded to 6 decimals for transfer; full precision is on the event page); station names come from /research/stations
    rows = [{"event_id": r.event_id, "gauge_id": r.gauge_id, "start_date": r.start_date, "sample": r.sample,
             "probability": round(float(r.probability), 6), "historical_rate_at_event": round(float(r.hist_severe_rate), 6),
             "reached_danger_level": bool(r.severe)} for r in e.sort_values("start_date").itertuples()]
    return {"available": True, "events": rows, "summary": groups, "approved_evaluation": APPROVED_EVALUATION,
            "note": ("Experimental estimates for past events that meet every eligibility condition. Descriptive summaries only: "
                     "in-sample events were used to fit the model, so agreement there is expected and is not evidence of skill."),
            "conditional": s.config["model_text"]["conditional"], "association": s.config["model_text"]["association"], "live_data": False}
