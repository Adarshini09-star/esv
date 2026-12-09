"""FastAPI routes for the historical research interface (Stage 6). Read-only GET endpoints; no alerts, no thresholds."""
from fastapi import APIRouter, HTTPException, Query

from backend.research import analytics as A

from backend.research.service import InvalidId, NotFound, get_store

router = APIRouter(prefix="/research", tags=["historical research"])


def _call(fn, *a):
    try:
        return fn(*a)
    except InvalidId as e:
        raise HTTPException(status_code=400, detail={"code": "invalid_identifier", "message": str(e)})
    except NotFound as e:
        raise HTTPException(status_code=404, detail={"code": "not_found", "message": str(e)})


@router.get("/meta")
def research_meta():
    """Disclaimer, labels, definitions, eligibility rules, national prior and data/model provenance."""
    return get_store().meta()


@router.get("/stations")
def research_stations():
    return {"items": get_store().station_list(), "live_data": False}


@router.get("/stations/{gauge_id}")
def research_station(gauge_id: str):
    return _call(get_store().station, gauge_id)


@router.get("/events/{event_id}")
def research_event(event_id: str):
    return _call(get_store().event, event_id)


# ---------------------------------------------------------------- Stage 8 aggregate views (read-only; same rules as above)
@router.get("/overview")
def research_overview():
    """Application-wide totals, distributions and station locations (included events, derived severity, classification v4)."""
    return A.overview(get_store())


@router.get("/analytics")
def research_analytics():
    return A.analytics(get_store())


@router.get("/compare")
def research_compare(stations: str = Query(..., max_length=40, description="2-4 comma-separated gauge ids")):
    return _call(A.compare, get_store(), [x.strip() for x in stations.split(",") if x.strip()])


@router.get("/model/cohort")
def research_model_cohort():
    """Experimental estimates for every eligible past event, with in-sample / held-out labels and descriptive summaries."""
    return A.cohort(get_store())
