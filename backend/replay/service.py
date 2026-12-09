"""Historical flood event replay: one recorded INDOFLOODS event with the CWC Manual readings and IPED rainfall around it.

Every reading is returned as recorded, at its own timestamp. Nothing is interpolated, smoothed, averaged or filled:
suspect readings keep their value and carry their flag, missing readings have no value, and days with no reading at all
are listed. Telemetry is never read. No threshold-crossing time is derived.
"""
from __future__ import annotations

from datetime import date, timedelta

import pandas as pd

from backend.forecast import observations
from backend.forecast.cache import single_flight
from backend.forecast.config import CWC_VALIDATED, IPED_PATH
from backend.forecast.pipeline.rainfall import IpedUnavailable, load_iped
from backend.forecast.service import station as forecast_station
from backend.research.service import NotFound, get_store

PAD_DAYS = 5
MAX_DAYS = 120
EVENT_SOURCE = "INDOFLOODS event record (classification v4)"
READING_SOURCE = "CWC National Water Data Portal, Manual stream (validated delivery)"
RAIN_SOURCE = "IPED daily catchment rainfall"


def _num(x):
    return None if x is None or x != x else float(x)


@single_flight(maxsize=32)
def _days_with_readings(gauge_id: str) -> pd.Series:
    """date -> number of Manual readings, for one gauge (from the validated gauge-day table)."""
    p = CWC_VALIDATED / "gauge_day_eligibility.parquet"
    e = (pd.read_parquet(p, columns=["gauge_id", "date", "readings_present"], filters=[("gauge_id", "==", gauge_id)]) if p.exists()
         else observations.eligibility().query("gauge_id == @gauge_id")[["gauge_id", "date", "readings_present"]])
    return e.set_index(e["date"].astype(str))["readings_present"].astype(int)


def stations() -> dict:
    store = get_store()
    n = store.events.groupby("gauge_id").size()
    obs = observations.status()
    have = set()
    if obs["available"]:
        st = observations._table(CWC_VALIDATED, "stations.csv")
        have = set(st["gauge_id"].astype(str))
    items = [{**{k: s[k] for k in ("gauge_id", "station_name", "river", "state")}, "station_type": s["station_type"],
              "events": int(n.get(s["gauge_id"], 0)), "cwc_readings_available": s["gauge_id"] in have} for s in store.station_list()]
    return {"items": sorted(items, key=lambda s: s["station_name"] or ""), "cwc_available": obs["available"], "cwc_reason": obs["reason"], "live_data": False}


def events(gauge_id: str) -> dict:
    store = get_store()
    st = store._station_row(gauge_id)                          # raises InvalidId / NotFound
    ev = store.events[store.events.gauge_id == gauge_id].sort_values("start_date")
    cover = _days_with_readings(gauge_id) if observations.status()["available"] else pd.Series(dtype=int)
    out = []
    for e in ev.itertuples():
        days = pd.date_range(e.start_date, e.end_date if isinstance(e.end_date, str) else e.start_date, freq="D").strftime("%Y-%m-%d")
        with_r = int((cover.reindex(days).fillna(0) > 0).sum())
        out.append({"event_id": e.event_id, "start_date": e.start_date, "end_date": e.end_date, "peak_level_m": _num(e.peak_level_m),
                    "days": len(days), "days_with_cwc_readings": with_r, "excluded": bool(e.excluded), "classification_text": e.classification_text})
    return {"gauge_id": gauge_id, "station_name": st.station_name, "items": out, "live_data": False}


def _readings(gauge_id: str, d0: date, d1: date) -> pd.DataFrame:
    """Every Manual reading in [d0, d1] (IST dates): the exact 08:00 file plus the other hours."""
    cols = ["gauge_id", "obs_time", "obs_date", "level_m", "quality", "stream"]
    flt = [("gauge_id", "==", gauge_id), ("obs_date", ">=", d0.isoformat()), ("obs_date", "<=", d1.isoformat())]
    frames = [pd.read_parquet(p, columns=cols, filters=flt) for p in (CWC_VALIDATED / "observations.parquet", CWC_VALIDATED / "hourly_observations.parquet") if p.exists()]
    r = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=cols)
    r = r[r["stream"].astype(str).str.lower() == "manual"]
    return r.drop_duplicates("obs_time").sort_values("obs_time").reset_index(drop=True)


def event(event_id: str) -> dict:
    store = get_store()
    full = store.event(event_id)                                # existing event detail (raises InvalidId / NotFound)
    row = store.events[store.events.event_id == event_id].iloc[0]
    gid = row.gauge_id
    start = date.fromisoformat(row.start_date)
    end = date.fromisoformat(row.end_date) if isinstance(row.end_date, str) else start
    d0, d1 = start - timedelta(days=PAD_DAYS), min(end + timedelta(days=PAD_DAYS), start + timedelta(days=MAX_DAYS))
    days = [(d0 + timedelta(days=i)).isoformat() for i in range((d1 - d0).days + 1)]

    obs = observations.status()
    reason, r = None, None
    if not obs["available"]:
        reason = obs["reason"]
    else:
        have = set(observations._table(CWC_VALIDATED, "stations.csv")["gauge_id"].astype(str))
        if gid not in have:
            reason = "This gauge has no river-level readings: CWC does not publish its basin on the National Water Data Portal."
        else:
            r = _readings(gid, d0, d1)
            if r.empty:
                reason = "No CWC Manual reading exists in this period for this gauge. Only the recorded event summary is available."
    reads, missing_days = [], days
    if r is not None and not r.empty:
        reads = [{"time": t, "level_m": _num(l), "quality": str(q).lower()} for t, l, q in zip(r["obs_time"], pd.to_numeric(r["level_m"], errors="coerce"), r["quality"])]
        seen = {x["time"][:10] for x in reads if x["level_m"] is not None}
        missing_days = [d for d in days if d not in seen]

    try:
        ip = load_iped(IPED_PATH, gauges=[gid])
        ip = ip[(ip["date"] >= pd.Timestamp(d0)) & (ip["date"] <= pd.Timestamp(d1))].sort_values("date")
        rain = [{"date": d.strftime("%Y-%m-%d"), "rain_mm": _num(v)} for d, v in zip(ip["date"], ip["pcp_mean_mm"])]
        rain_reason = None if rain else "IPED rainfall covers 1991-2023; this event lies outside it."
    except IpedUnavailable as e:
        rain, rain_reason = [], str(e)

    cat = forecast_station(gid)
    unresolved = observations.datum_unresolved(gid)
    comparable = not unresolved
    notes = []
    if unresolved:
        notes.append("CWC readings and the published warning level use different reference levels here, so threshold lines are not drawn.")
    if cat.get("datum_suspect"):
        notes.append("Datum-suspect gauge: every recorded peak is more than 2 m above the warning level. Compare levels with thresholds with caution.")
    q = [x["quality"] for x in reads]
    return {
        "event_id": event_id, "gauge_id": gid, "station_name": cat["station_name"], "river": cat["river"], "state": cat["state"],
        "start_date": row.start_date, "end_date": row.end_date, "peak_date": row.peak_date if isinstance(row.peak_date, str) else None,
        "peak_level_m": _num(row.peak_level_m), "classification_text": row.classification_text, "excluded": bool(row.excluded),
        "thresholds": {"warning_level_m": _num(row.warning_level_m), "danger_level_m": _num(row.danger_level_m), "comparable_with_readings": comparable},
        "window": {"from": d0.isoformat(), "to": d1.isoformat(), "pad_days": PAD_DAYS, "truncated": end + timedelta(days=PAD_DAYS) > d1},
        "readings": reads, "readings_unavailable_reason": reason,
        "rainfall": rain, "rainfall_unavailable_reason": rain_reason,
        "quality": {"readings": len(reads), "good": q.count("good"), "suspect": q.count("suspect"), "missing": sum(x["level_m"] is None for x in reads),
                    "days": len(days), "days_without_readings": missing_days, "notes": notes},
        "duration_days": full["observed"]["duration_days"]["value"], "published_flood_type": full["observed"]["published_flood_type"]["value"],
        "provenance": {"event": EVENT_SOURCE, "readings": READING_SOURCE, "rainfall": RAIN_SOURCE},
        "disclaimer": "Illustration only — not a flood simulation. It does not show inundation extent, depth, flow speed or affected buildings.",
        "live_data": False,
    }


# ------------------------------------------------------------------------------- station river-level history and coverage
MONSOON_MIN_READINGS = 60                # of 122 June-September days
SHIFTS = CWC_VALIDATED.parents[2] / "docs" / "forecast" / "datum_screen" / "datum_screen_shifts.csv"


def levels(gauge_id: str) -> dict:
    """River-level and rainfall history of one gauge, from good 08:00 Manual readings and IPED. Descriptive only."""
    st = get_store()._station_row(gauge_id)
    base = {"gauge_id": gauge_id, "station_name": st.station_name, "available": False, "live_data": False}
    obs = observations.status()
    if not obs["available"]:
        return {**base, "reason": obs["reason"]}
    r = observations.readings(gauge_id)
    if r.empty:
        return {**base, "reason": "CWC does not publish river readings for this gauge on the National Water Data Portal."}
    g = r[(r["quality"].astype(str).str.lower() == "good") & r["level_m"].notna()]
    d = pd.to_datetime(g["obs_date"].astype(str))
    lv = pd.DataFrame({"year": d.dt.year.values, "month": d.dt.month.values, "level": g["level_m"].astype(float).values})
    mon = lv[lv["month"].between(6, 9)].groupby("year")["level"].agg(["size", "median", "max"])
    yearly = [{"year": int(y), "readings": int(x["size"]), "median_m": round(float(x["median"]), 2) if x["size"] >= MONSOON_MIN_READINGS else None,
               "highest_m": round(float(x["max"]), 2) if x["size"] >= MONSOON_MIN_READINGS else None}
              for y, x in mon.reindex(range(int(lv["year"].min()), int(lv["year"].max()) + 1)).fillna({"size": 0}).iterrows()]
    m = lv.groupby("month")["level"].agg(["size", "median"])
    rain = {}
    try:
        ip = load_iped(IPED_PATH, gauges=[gauge_id])
        tot = ip.groupby([ip["date"].dt.year, ip["date"].dt.month])["pcp_mean_mm"].agg(lambda s: s.sum(min_count=len(s)))
        rain = tot.groupby(level=1).mean().to_dict()
    except IpedUnavailable:
        pass
    monthly = [{"month": k, "readings": int(m["size"].get(k, 0)), "median_level_m": round(float(m["median"][k]), 2) if k in m.index else None,
                "mean_rain_mm": None if rain.get(k) is None or rain[k] != rain[k] else round(float(rain[k]), 1)} for k in range(1, 13)]
    warnings = []
    if observations.datum_unresolved(gauge_id):
        warnings.append("CWC readings and the published warning level use different reference levels at this gauge.")
    if SHIFTS.exists():
        sh = pd.read_csv(SHIFTS, dtype={"gauge_id": str})
        for x in sh[(sh["gauge_id"] == gauge_id) & (~sh["metadata_documents_change"].astype(bool))].itertuples():
            warnings.append(f"Levels step by {x.shift_m:+.1f} m around {x.suspected_shift_month}. This may be a change of reference level, so compare years across it with care.")
    return {**base, "available": True, "first": str(g["obs_date"].min()), "last": str(g["obs_date"].max()), "good_readings": int(len(g)), "not_good_readings": int(len(r) - len(g)),
            "warning_level_m": None if observations.datum_unresolved(gauge_id) else _num(st.warning_m), "yearly": yearly, "monthly": monthly, "warnings": warnings,
            "note": "08:00 readings only. Yearly values use June to September, and need at least 60 readings, because earlier years were measured mainly in the monsoon."}


def coverage() -> dict:
    """What river-reading and rainfall data TerraSense holds (from the validated gauge-day table)."""
    obs = observations.status()
    if not obs["available"]:
        return {"available": False, "reason": obs["reason"]}
    return {"available": True, "gauges_total": 155, "live_data": False, **_coverage(obs["validated_at"] or "")}


@single_flight(maxsize=1)
def _coverage(_version: str) -> dict:
    e = pd.read_parquet(CWC_VALIDATED / "gauge_day_eligibility.parquet", columns=["gauge_id", "date", "readings_present", "n_good", "n_suspect"])
    e = e[e["readings_present"] > 0]
    y = e.groupby(e["date"].astype(str).str[:4])["gauge_id"].nunique()
    return {"gauges_with_readings": int(e["gauge_id"].nunique()), "readings": int(e["readings_present"].sum()), "good": int(e["n_good"].sum()), "suspect": int(e["n_suspect"].sum()),
            "first": str(e["date"].min()), "last": str(e["date"].max()), "gauges_reporting_by_year": [{"year": k, "gauges": int(v)} for k, v in y.items()]}
