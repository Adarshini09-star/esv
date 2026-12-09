"""Evidence for the AI assistant, taken from the same services the pages use. Every value says what kind it is."""
from __future__ import annotations

import re
from datetime import date, timedelta

import pandas as pd

from backend.forecast import level_model, observations, registry
from backend.replay.service import _readings

PAGES = {"/overview": "national figures and map", "/stations": "station search, profiles and events", "/analytics": "trends, seasons, station comparison",
         "/replay": "step through one recorded flood", "/forecast": "24-hour river-level prediction for a past date", "/model": "how the models performed",
         "/predict": "older historical event estimator (V2)", "/reports": "saved reports (sign-in)", "/about": "sources and video tour"}
MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}


def dates_in(text: str, limit: int = 2) -> list[date]:
    """Dates written as 2019-08-05, 5 August 2019 or August 5, 2019."""
    found = [(int(y), int(m), int(d)) for y, m, d in re.findall(r"\b(\d{4})-(\d{2})-(\d{2})\b", text)]
    found += [(int(y), MONTHS[m[:3].lower()], int(d)) for d, m, y in re.findall(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+([A-Za-z]{3,9})\.?,?\s+(\d{4})\b", text) if m[:3].lower() in MONTHS]
    found += [(int(y), MONTHS[m[:3].lower()], int(d)) for m, d, y in re.findall(r"\b([A-Za-z]{3,9})\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})\b", text) if m[:3].lower() in MONTHS]
    out = []
    for y, m, d in found:
        try:
            v = date(y, m, d)
        except ValueError:
            continue
        if v not in out:
            out.append(v)
    return out[:limit]


def model_evidence() -> dict:
    out = {"pages": PAGES}
    for m in registry.all_models():
        e = m.get("evaluation")
        out[f"{m['task']}_{m['horizon_h']}h"] = {"trained": m["trained"]} if not e else {
            "trained": True, "status": "experimental, past dates only", "held_out_test_2016_2020": e["groups"], "better_than_no_change_at_stations": e["stations"]["better_than_persistence"],
            "stations_tested": e["stations"]["eligible_100_samples"]}
    return out


def _readings_on(gauge_id: str, d: date) -> list[dict]:
    r = _readings(gauge_id, d - timedelta(days=1), d + timedelta(days=1))
    r = r[r["obs_time"].str[11:16].isin(["08:00", "13:00", "18:00"])]
    return [{"time": t, "level_m": None if l != l else float(l), "quality": q} for t, l, q in zip(r["obs_time"], pd.to_numeric(r["level_m"], errors="coerce"), r["quality"])]


def station_evidence(gauge_id: str, days: list[date]) -> dict:
    if not observations.status()["available"]:
        return {"available": False, "reason": observations.status()["reason"]}
    r = observations.readings(gauge_id)
    if r.empty:
        return {"available": False, "reason": "CWC publishes no river readings for this gauge."}
    good = r[r["quality"].astype(str).str.lower() == "good"].sort_values("obs_time")
    out = {"available": True, "kind": "observation", "source": "CWC Manual readings, historical",
           "datum_unresolved": observations.datum_unresolved(gauge_id), "readings_at_0800": int(len(r)), "failed_quality_checks": int(len(r) - len(good)),
           "latest_0800_readings": [{"date": str(t)[:10], "level_m": float(v)} for t, v in zip(good["obs_date"].tail(7), good["level_m"].tail(7))],
           "yearly_median_0800_level_m": {str(k): round(float(v), 2) for k, v in good.groupby(good["obs_date"].astype(str).str[:4])["level_m"].median().tail(15).items()}}
    for d in days:
        item = {"readings_around_date": _readings_on(gauge_id, d)}
        ip = level_model._gauge_iped(gauge_id)
        ip = ip[(ip["date"] >= pd.Timestamp(d - timedelta(days=3))) & (ip["date"] <= pd.Timestamp(d))]
        item["catchment_rain_mm_observed"] = {t.strftime("%Y-%m-%d"): None if v != v else round(float(v), 1) for t, v in zip(ip["date"], ip["pcp_mean_mm"])}
        try:
            p = level_model.predict(gauge_id, d, 24)
            item["model_prediction_24h"] = {k: p[k] for k in ("prediction", "issue_level_m", "warning_level_m", "baselines", "recorded_level_m", "in_sample")} | {"kind": "model prediction"}
        except level_model.Unavailable as e:
            item["model_prediction_24h"] = {"kind": "unavailable", "reason": str(e)}
        out[d.isoformat()] = item
    return out
