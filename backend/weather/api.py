"""Station weather API (Open-Meteo). Separate from the V2 model: nothing here feeds any model.

GET /weather/stations/{gauge_id}
  200 available=true   current, recent and forecast weather, each labelled, with retrieved_at and valid_at
  200 available=false  the station has no usable coordinates (reason given; no other coordinates are substituted)
  404 unknown gauge;  422 malformed gauge id;  502 Open-Meteo error or unexpected data;  504 Open-Meteo timeout
Errors carry {"detail": <message safe to show>, "code": <short code>} and no upstream internals.
"""
from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse

from .service import WeatherError, get_service

router = APIRouter(prefix="/weather", tags=["weather"])


@router.get("/stations/{gauge_id}")
async def station_weather(gauge_id: str):
    try:
        return await run_in_threadpool(get_service().for_station, gauge_id)
    except WeatherError as e:
        return JSONResponse({"detail": e.message, "code": e.code}, status_code=e.status,
                            headers={"Cache-Control": "no-store"})
