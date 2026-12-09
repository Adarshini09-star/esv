"""Flood Forecasting Research API (/forecast). Only models in the registry predict; no prediction is ever invented.

GET  /forecast/meta                                   tasks, horizons, model status, datasets, data-as-of, reasons
GET  /forecast/readiness                              A. observation availability, B. training readiness per task
                                                      and horizon (4 entries), model registry; kept separate
GET  /forecast/stations                               the 155 gauges with grouping, flags and IPED coverage
GET  /forecast/stations/{gauge_id}/observations       validated CWC readings, or available=false with the reason
GET  /forecast/stations/{gauge_id}/baseline           historical event frequency (labelled; not a probability)
GET  /forecast/stations/{gauge_id}/inputs?issue_time= inputs that exist at that issue time (08:00 IST only), with provenance
POST /forecast/occurrence                             503 model_not_trained | observations_unavailable (with inputs)
POST /forecast/level                                  200 with a prediction (24 h model, historical replay); 422 with a code and
                                                      prediction null when that date cannot be predicted; 503 if untrained
Errors: {"detail", "code"}; 404 unknown gauge, 422 invalid request.
"""
from __future__ import annotations

from datetime import date, datetime
from typing import List, Literal, Optional

from fastapi import APIRouter, Query
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator

from . import observations, registry, service
from .provenance import REJECTED_REQUEST_KINDS, InputKind

router = APIRouter(prefix="/forecast", tags=["forecast"])


def _err(status: int, code: str, detail: str):
    return JSONResponse({"detail": detail, "code": code}, status_code=status)


class SubmittedInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=64)
    value: Optional[float] = None
    unit: str = Field(min_length=1, max_length=32)
    kind: Literal["observed_level", "historical_rainfall_iped", "forecast_rainfall", "manual_scenario", "static_catchment",
                  "station_metadata", "calendar"]
    source: str = Field(min_length=1, max_length=200)
    observed_at: Optional[datetime] = None

    @field_validator("value")
    @classmethod
    def finite(cls, v):
        if v is not None and (v != v or v in (float("inf"), float("-inf"))):
            raise ValueError("value must be a finite number or null")
        return v


class PredictionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    gauge_id: str = Field(pattern=r"^\d{1,6}$")
    issue_time: str = Field(description="ISO 8601 with offset, exactly 08:00 IST (e.g. 2019-08-01T08:00:00+05:30)")
    horizon_h: Literal[24, 48]
    mode: Literal["historical_replay", "scenario"] = "historical_replay"
    inputs: List[SubmittedInput] = Field(default_factory=list, max_length=200)


async def _predict(task: str, req: PredictionRequest):
    for i in req.inputs:
        if i.kind in REJECTED_REQUEST_KINDS:
            return _err(422, "input_kind_not_supported", f"Input '{i.name}': {REJECTED_REQUEST_KINDS[i.kind]}")
        if i.kind == InputKind.OBSERVED_LEVEL.value and req.mode == "scenario":
            return _err(422, "invalid_input", f"Input '{i.name}': a scenario must label typed levels as manual_scenario, not observed_level.")
        if i.kind == InputKind.OBSERVED_LEVEL.value and not observations.status()["available"]:
            return _err(422, "observations_unavailable", f"Input '{i.name}': observed levels are accepted only from a validated CWC delivery.")
    try:
        if task == "level" and registry.model_status("level", req.horizon_h)["trained"] and observations.status()["available"]:
            if req.inputs or req.mode != "historical_replay":
                return _err(422, "scenario_not_supported", "The river-level model runs on recorded observations only; submitted inputs and scenarios are not used.")
            body, status = await run_in_threadpool(service.predict_level, req.gauge_id, req.issue_time, req.horizon_h)
            return JSONResponse(body, status_code=status, headers={"Cache-Control": "no-store"})
        body = await run_in_threadpool(service.prediction_unavailable, task, req.gauge_id, req.issue_time, req.horizon_h)
    except service.NotFound as e:
        return _err(404, "unknown_station", str(e))
    except service.InputError as e:
        return _err(422, e.code, str(e))
    return JSONResponse(body, status_code=503, headers={"Retry-After": "86400", "Cache-Control": "no-store"})


@router.get("/meta")
async def meta():
    return await run_in_threadpool(service.meta)


@router.get("/readiness")
async def readiness():
    return await run_in_threadpool(service.readiness)


@router.get("/stations")
async def stations():
    return {"stations": await run_in_threadpool(service.stations), "count": 155, "live_data": False}


@router.get("/stations/{gauge_id}/observations")
async def station_observations(gauge_id: str, start: Optional[date] = Query(None, alias="from"), end: Optional[date] = Query(None, alias="to")):
    try:
        st = service.station(gauge_id)
    except service.NotFound as e:
        return _err(404, "unknown_station", str(e))
    s = observations.status()
    if not s["available"]:
        return {"gauge_id": gauge_id, "station_name": st["station_name"], "available": False, "code": "observations_unavailable",
                "reason": s["reason"], "readings": [], "kind": InputKind.OBSERVED_LEVEL.value, "live_data": False}
    r = observations.readings(gauge_id)
    if start: r = r[r["obs_time"].dt.tz_convert("Asia/Kolkata").dt.date >= start]
    if end: r = r[r["obs_time"].dt.tz_convert("Asia/Kolkata").dt.date <= end]
    r = r.sort_values("obs_time").head(5000)
    src = s.get("source", {})
    return {"gauge_id": gauge_id, "station_name": st["station_name"], "available": True, "validated_at": s["validated_at"],
            "source": src, "kind": InputKind.OBSERVED_LEVEL.value, "truncated": len(r) == 5000, "live_data": False,
            "readings": [{"obs_time": t.isoformat(), "level_m": (None if lv != lv else float(lv)), "quality": q,
                          "reading_type": rt} for t, lv, q, rt in zip(r["obs_time"], r["level_m"], r["quality"], r["reading_type"])]}


@router.get("/stations/{gauge_id}/baseline")
async def station_baseline(gauge_id: str):
    try:
        return service.baseline(gauge_id)
    except service.NotFound as e:
        return _err(404, "unknown_station", str(e))


@router.get("/stations/{gauge_id}/inputs")
async def station_inputs(gauge_id: str, issue_time: str = Query(..., description="ISO 8601 with offset, exactly 08:00 IST")):
    try:
        return await run_in_threadpool(service.inputs, gauge_id, issue_time)
    except service.NotFound as e:
        return _err(404, "unknown_station", str(e))
    except service.InputError as e:
        return _err(422, e.code, str(e))


@router.post("/occurrence")
async def occurrence(req: PredictionRequest):
    return await _predict("occurrence", req)


@router.post("/level")
async def level(req: PredictionRequest):
    return await _predict("level", req)
