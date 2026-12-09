"""FastAPI routes for the V2 exceedance model (experimental; historical context; no live data).

GET  /v2/meta                 model card: target, 170 inputs, reported and recomputed metrics, constant baseline, limitations
GET  /v2/stations             the 155 INDOFLOODS gauges the model was trained on, with cautions
GET  /v2/events?gauge_id=739  that gauge's historical events (for historical-event replay)
POST /v2/predict              {"mode": "historical_event", "event_id": "739-75"}
                              {"mode": "scenario", "gauge_id": "739", "start_date": "2018-08-10", "rainfall_mm": {"T1d": .., ..., "T10d": ..}}
Errors: 422 invalid or incomplete input (nothing is filled in), 404 unknown gauge/event, 503 model unavailable.
"""
from __future__ import annotations

from typing import Annotated, Dict, Literal, Optional, Union

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from backend.v2.service import InputError, ModelUnavailable, NotFound, get_model

router = APIRouter(prefix="/v2", tags=["V2 exceedance model (experimental)"])


class HistoricalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: Literal["historical_event"]
    event_id: str = Field(min_length=3, max_length=12)


class ScenarioRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")        # e.g. warning_level / peak level are rejected, never used
    mode: Literal["scenario"]
    gauge_id: str = Field(min_length=1, max_length=5)
    start_date: str = Field(min_length=10, max_length=10)
    rainfall_mm: Dict[str, Optional[float]]


def _model():
    try:
        return get_model()
    except ModelUnavailable as e:
        raise HTTPException(status_code=503, detail=str(e))


def _call(f, *a):
    try:
        return f(*a)
    except InputError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except NotFound as e:
        raise HTTPException(status_code=404, detail=str(e.args[0]) if e.args else "Not found.")


@router.get("/meta")
def v2_meta():
    return _model().model_card()


@router.get("/stations")
def v2_stations():
    m = _model()
    return {"stations": m.stations(), "count": len(m.profiles), "live_data": False}


@router.get("/events")
def v2_events(gauge_id: str = Query(..., max_length=5)):
    m = _model()
    return {"gauge_id": gauge_id, "events": _call(m.station_events, gauge_id), "live_data": False}


@router.post("/predict")
def v2_predict(req: Annotated[Union[HistoricalRequest, ScenarioRequest], Field(discriminator="mode")]):
    m = _model()
    if isinstance(req, HistoricalRequest):
        return _call(m.predict_historical, req.event_id)
    return _call(m.predict_scenario, req.gauge_id, req.start_date, req.rainfall_mm)
