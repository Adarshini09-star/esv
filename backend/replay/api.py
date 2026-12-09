"""Historical flood event replay (read-only)."""
from fastapi import APIRouter, HTTPException

from backend.replay import service as S
from backend.research.service import InvalidId, NotFound

router = APIRouter(prefix="/replay", tags=["historical replay"])


def _call(fn, *a):
    try:
        return fn(*a)
    except InvalidId as e:
        raise HTTPException(status_code=400, detail={"code": "invalid_identifier", "message": str(e)})
    except NotFound as e:
        raise HTTPException(status_code=404, detail={"code": "not_found", "message": str(e)})


@router.get("/stations")
def replay_stations():
    return S.stations()


@router.get("/stations/{gauge_id}/events")
def replay_events(gauge_id: str):
    return _call(S.events, gauge_id)


@router.get("/events/{event_id}")
def replay_event(event_id: str):
    return _call(S.event, event_id)


@router.get("/stations/{gauge_id}/levels")
def station_levels(gauge_id: str):
    return _call(S.levels, gauge_id)


@router.get("/coverage")
def coverage():
    return S.coverage()
