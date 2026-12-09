import os
import json
import math
import threading
from contextlib import asynccontextmanager
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, Optional, Literal

import numpy as np
import joblib
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from backend.research.api import router as research_router
from backend.ai.api import router as ai_router
from backend.v2.api import router as v2_router   # V2 exceedance regression (experimental)
from backend.weather.api import router as weather_router   # station weather from Open-Meteo (separate from every model)
from backend.forecast.api import router as forecast_router   # forecasting research skeleton (no trained models yet)
from backend.replay.api import router as replay_router   # historical event replay (read-only)
from backend.legacy import quarantine   # the synthetic Random Forest is quarantined (docs/forecast/LEGACY_QUARANTINE.md)
# Stage 6: historical research interface (read-only)

from backend.services.environmental_engine import (
    calculate_flood_current_risk,
    calculate_heat_stress,
    calculate_aqi,
)
from backend.services.decision_engine import generate_decision, explain_prediction
from backend.services.alert_rules import (
    ALERT_RULES, STATUS_RULES, STATUS_LABELS, APPROACH_MARGIN_M, SEVERITY_ORDER, gauge_block, evaluate_alerts,
)

def _preload():
    """Load the research store and the 08:00 readings, so the first page view does not wait for them. Failures are left to the request."""
    try:
        from backend.forecast import observations
        from backend.replay import service as replay
        replay.stations()
        if observations.status()["available"]:
            observations.readings("739")
    except Exception as e:  # pragma: no cover
        print(f"[PRELOAD] {type(e).__name__}: {e}")


@asynccontextmanager
async def lifespan(_app):
    threading.Thread(target=_preload, daemon=True).start()
    yield


app = FastAPI(
    lifespan=lifespan,
    title="TerraSense API: Historical Flood Intelligence and Decision-Support Platform",
    description="Not an operational flood-warning service. /research/* serves published INDOFLOODS records, values derived from them "
                "and experimental estimates for past events (read-only). The remaining endpoints serve the archived Phase 0 interface "
                "study (fictional sites, simulated values; /legacy in the web app).",
    version="1.0.0",
)

# CORS: browsers reach this API through the Next.js proxy (same origin), so only the frontend's own
# origin(s) need to be allowed. No cookies are sent to FastAPI, so credentials stay off.
ALLOWED_ORIGINS = [o.strip() for o in os.environ.get(
    "ALLOWED_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000").split(",") if o.strip()]
app.include_router(research_router)
app.include_router(ai_router)
app.include_router(v2_router)
app.include_router(weather_router)
app.include_router(forecast_router)
app.include_router(replay_router)

@app.middleware("http")
async def legacy_header(request, call_next):
    """Mark every legacy Phase 0 response, so it cannot be mistaken for the research or forecasting APIs."""
    response = await call_next(request)
    if request.url.path.startswith(quarantine.LEGACY_PATHS):
        response.headers[quarantine.HEADER] = quarantine.header_value()
        response.headers["Deprecation"] = "true"
    return response


app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)

# ---------------------------------------------------------------------------------------------
# Model artifacts (unchanged in Phase 0; trained on synthetic data)
# ---------------------------------------------------------------------------------------------
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODEL_PATH = os.path.join(BASE_DIR, "models", "flood_model.joblib")
METRICS_PATH = os.path.join(BASE_DIR, "models", "metrics.json")

ml_artifacts = None
ml_metrics = None
# QUARANTINED (2026-12-01): the synthetic Random Forest is loaded only when TERRASENSE_LEGACY_SYNTHETIC_MODEL=enabled
# (developer-only archival study). By default nothing from it is computed or served. The artifact is kept unchanged.
if quarantine.enabled():
    try:
        if os.path.exists(MODEL_PATH):
            ml_artifacts = joblib.load(MODEL_PATH)
        if os.path.exists(METRICS_PATH):
            with open(METRICS_PATH, "r") as f:
                ml_metrics = json.load(f)
    except Exception as e:  # pragma: no cover - logged for operators
        print(f"[ML WARNING] Error loading model/metrics: {e}")

MODEL_PROVENANCE = {
    "model_type": "RandomForestClassifier",
    "artifact": "backend/models/flood_model.joblib",
    "trained_at": (ml_metrics or {}).get("trained_at"),
    "training_data": "synthetic",
    "warning": "Trained and evaluated on 5,000 generated rows whose flood label is a threshold on a "
               "hand-written formula. Its metrics describe agreement with that formula, not skill at "
               "predicting real floods.",
    "quarantine": quarantine.notice(),
}
MODEL_VERSION = f"rf-synthetic-{MODEL_PROVENANCE['trained_at'] or 'unknown'}"

# ---------------------------------------------------------------------------------------------
# Demo data. Every value below is invented. It is served only with mode=demo and always labelled.
# ---------------------------------------------------------------------------------------------
DEMO_PROVENANCE = {
    "source_type": "demo",
    "source": "Hardcoded demo values in backend/main.py (fictional sites)",
    "observed_at": None,
    "note": "Not observations. For demonstrating the interface only; do not use for decisions.",
}

# Demo warning/danger levels for the fictional sites. Invented for the demo; real stations take the levels
# published by the Central Water Commission or the state water resources department (Phase 1).
DEMO_THRESHOLD_SOURCE = "Demo threshold for a fictional site (not an official level)"

LOCATIONS = [
    {"id": "riverbend", "thresholds": {"warning_level_m": 4.5, "danger_level_m": 5.5, "source": DEMO_THRESHOLD_SOURCE}, "name": "Riverbend District", "region": "North Basin",
     "coordinates": {"lat": 42.3601, "lon": -71.0589}, "elevation_m": 14.0, "slope_degrees": 2.5,
     "impervious_surface_pct": 68.0, "drainage_capacity_m3s": 42.0,
     "description": "Fictional urban floodplain site near a river confluence."},
    {"id": "north-basin", "thresholds": {"warning_level_m": 3.5, "danger_level_m": 4.5, "source": DEMO_THRESHOLD_SOURCE}, "name": "North Basin", "region": "Upper Catchment",
     "coordinates": {"lat": 42.4200, "lon": -71.1200}, "elevation_m": 72.0, "slope_degrees": 15.0,
     "impervious_surface_pct": 28.0, "drainage_capacity_m3s": 85.0,
     "description": "Fictional steep headwater site."},
    {"id": "east-valley", "thresholds": {"warning_level_m": 3.0, "danger_level_m": 4.0, "source": DEMO_THRESHOLD_SOURCE}, "name": "East Valley", "region": "Lower Basin",
     "coordinates": {"lat": 42.3200, "lon": -71.0100}, "elevation_m": 26.0, "slope_degrees": 4.0,
     "impervious_surface_pct": 74.0, "drainage_capacity_m3s": 55.0,
     "description": "Fictional industrial site."},
    {"id": "harbor-coast", "thresholds": {"warning_level_m": 3.5, "danger_level_m": 4.5, "source": DEMO_THRESHOLD_SOURCE}, "name": "Harbor Coastline", "region": "Estuary Outflow",
     "coordinates": {"lat": 42.3400, "lon": -70.9800}, "elevation_m": 6.5, "slope_degrees": 1.2,
     "impervious_surface_pct": 52.0, "drainage_capacity_m3s": 60.0,
     "description": "Fictional coastal estuary site."},
]

# Water-quality parameters, vegetation cover and soil compaction were removed in Phase 0: they fed scores
# with no recognised method and had no data source.
LOCATION_BASELINES = {
    "riverbend": {"rainfall_24h_mm": 44.5, "rainfall_72h_mm": 92.0, "river_gauge_m": 4.15,
                  "soil_saturation_pct": 84.0, "temperature_c": 28.5, "humidity_pct": 78.0,
                  "pm25": 18.2, "pm10": 34.0, "no2": 32.0, "co": 1.4},
    "north-basin": {"rainfall_24h_mm": 58.0, "rainfall_72h_mm": 115.0, "river_gauge_m": 2.80,
                    "soil_saturation_pct": 72.0, "temperature_c": 23.0, "humidity_pct": 82.0,
                    "pm25": 9.4, "pm10": 16.0, "no2": 14.0, "co": 0.6},
    "east-valley": {"rainfall_24h_mm": 22.0, "rainfall_72h_mm": 45.0, "river_gauge_m": 2.40,
                    "soil_saturation_pct": 54.0, "temperature_c": 34.2, "humidity_pct": 62.0,
                    "pm25": 42.5, "pm10": 78.0, "no2": 58.0, "co": 2.8},
    "harbor-coast": {"rainfall_24h_mm": 31.0, "rainfall_72h_mm": 68.0, "river_gauge_m": 3.60,
                     "soil_saturation_pct": 68.0, "temperature_c": 26.5, "humidity_pct": 88.0,
                     "pm25": 14.0, "pm10": 28.0, "no2": 24.0, "co": 0.9},
}

UNITS = {
    "rainfall_24h_mm": "mm", "rainfall_72h_mm": "mm", "river_gauge_m": "m", "soil_saturation_pct": "%",
    "temperature_c": "°C", "humidity_pct": "%", "pm25": "µg/m³", "pm10": "µg/m³", "no2": "unspecified",
    "co": "unspecified", "elevation_m": "m", "slope_degrees": "°", "impervious_surface_pct": "%",
    "drainage_capacity_m3s": "m³/s",
}

DataMode = Literal["demo", "operational"]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def require_demo(mode: Optional[str]) -> str:
    """Only demo data exists in Phase 0. Anything else is refused rather than silently served demo data."""
    if mode == "demo":
        return "demo"
    raise HTTPException(status_code=503, detail={
        "code": "operational_data_unavailable",
        "message": "No operational data source is connected yet (planned for Phase 1). "
                   "Demo mode shows clearly labelled demo data for fictional sites.",
    })


def mode_param():
    return Query(None, pattern="^(demo|operational)$",
                 description="'demo' serves labelled demo data. 'operational' (or omitted) returns 503 "
                             "until an operational source is connected.")


def get_location(location_id: str) -> Dict[str, Any]:
    location = next((loc for loc in LOCATIONS if loc["id"] == location_id), None)
    if not location:
        raise HTTPException(status_code=404, detail=f"Location '{location_id}' not found.")
    return location


def site_readings(location: Dict[str, Any]) -> Dict[str, float]:
    raw = dict(LOCATION_BASELINES[location["id"]])
    for k in ("elevation_m", "slope_degrees", "impervious_surface_pct", "drainage_capacity_m3s"):
        raw[k] = location[k]
    return raw


def tagged_readings(raw: Dict[str, float]) -> Dict[str, Dict[str, Any]]:
    """Every reading carries value, unit, source, time and status. Demo values have no observation time."""
    return {k: {"value": v, "unit": UNITS.get(k, "unspecified"), "source_type": "demo",
                "source": DEMO_PROVENANCE["source"], "observed_at": None, "status": "demo"} for k, v in raw.items()}


def site_gauge(location: Dict[str, Any], stage: Optional[float] = None) -> Dict[str, Any]:
    if stage is None:
        stage = LOCATION_BASELINES[location["id"]]["river_gauge_m"]
    return gauge_block(stage, location["thresholds"], source_type="demo")


FORECAST_HORIZONS = (24, 48, 72)


def forecast_block(ml: Dict[str, Any]) -> Dict[str, Any]:
    """The model has no forecast horizon. Each horizon is reported as unavailable rather than filled in."""
    reason = ("No model is trained for this horizon. Real forecasting models need observed river-level records "
              "(see /forecast/meta); the synthetic model is quarantined.")
    return {
        "horizons": [{"hours": h, "available": False, "warning_probability": None, "danger_probability": None,
                      "reason": reason} for h in FORECAST_HORIZONS],
        "current_conditions_model": {
            "status": ml["status"],
            "probability": ml["flood_probability"],
            "horizon_hours": None,
            "target": "Synthetic flood label (threshold on a hand-written formula), not a gauge threshold",
            "calibrated": ml["calibrated"],
            "model_version": MODEL_VERSION,
            "training_data": MODEL_PROVENANCE["training_data"],
        },
        "danger_level_supported": False,
    }


def run_ml_flood_prediction(features: Dict[str, float]) -> Dict[str, Any]:
    """Quarantined by default: returns no number and names the reason. With the developer override, the synthetic
    model runs on fictional demo inputs and every field says so. No other model is substituted."""
    if not quarantine.enabled():
        return {"flood_probability": None, "predicted_flood": None, "calibrated": False, "status": "quarantined",
                "synthetic_model": True, "model": MODEL_PROVENANCE}
    if not ml_artifacts:
        raise HTTPException(status_code=503, detail={"code": "model_unavailable",
                                                     "message": "Flood model artifact is not loaded."})
    model, scaler, cols = ml_artifacts["model"], ml_artifacts["scaler"], ml_artifacts["feature_cols"]
    vec = scaler.transform([[features[c] for c in cols]])
    proba = float(model.predict_proba(vec)[0, 1])
    return {
        "flood_probability": round(proba, 4),
        "predicted_flood": bool(proba >= 0.5),
        "calibrated": False,
        "status": "legacy_synthetic_demo",
        "synthetic_model": True,
        "model": MODEL_PROVENANCE,
    }


def assess(raw: Dict[str, float], data_mode: str) -> Dict[str, Any]:
    current_flood = calculate_flood_current_risk(raw)
    ml_flood = run_ml_flood_prediction(raw)
    heat = calculate_heat_stress(raw["temperature_c"], raw["humidity_pct"])
    air = calculate_aqi({k: raw[k] for k in ("pm25", "pm10", "no2", "co")})
    decision = generate_decision(current_flood, ml_flood, heat, air, data_mode=data_mode)
    return {"current_flood": current_flood, "ml_flood": ml_flood, "heat": heat, "air": air, "decision": decision}


def combined_level(score: int) -> str:
    return "Critical" if score >= 75 else "High" if score >= 55 else "Moderate" if score >= 35 else "Low"


# ---------------------------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------------------------
class ScenarioRequest(BaseModel):
    rainfall_24h_mm: Optional[float] = Field(ge=0, le=300, default=None)
    rainfall_72h_mm: Optional[float] = Field(ge=0, le=600, default=None)
    river_gauge_m: Optional[float] = Field(ge=0.5, le=15.0, default=None)
    soil_saturation_pct: Optional[float] = Field(ge=0, le=100, default=None)
    temperature_c: Optional[float] = Field(ge=-20, le=55, default=None)
    humidity_pct: Optional[float] = Field(ge=0, le=100, default=None)


@app.get("/health")
def health():
    return {
        "status": "ok",
        "service": "terrasense-api",
        "ml_model_loaded": ml_artifacts is not None,
        "legacy_synthetic_model": quarantine.notice(),
        "evaluation_metrics_available": ml_metrics is not None,
        "model": {"training_data": MODEL_PROVENANCE["training_data"], "version": MODEL_VERSION},
        "data_modes": {"demo": "available", "operational": "not_configured"},
        "timestamp": _now(),
    }


@app.get("/ready")
def ready():
    """200 only when the river readings and the trained model load (used by host health checks); 503 with the reason otherwise."""
    from backend.forecast import level_model, observations
    problems = []
    obs = observations.status()
    if not obs["available"]:
        problems.append(obs["reason"])
    try:
        card, _ = level_model.load(24)
    except Exception as e:
        card = None
        problems.append(f"level model: {type(e).__name__}")
    if problems:
        raise HTTPException(status_code=503, detail={"code": "not_ready", "problems": problems})
    return {"status": "ready", "level_model": card["model_version"], "observations_validated_at": obs["validated_at"], "timestamp": _now()}


@app.get("/locations")
def get_locations(mode: Optional[str] = mode_param()):
    data_mode = require_demo(mode)
    items = [{**loc, "data_mode": data_mode, "gauge": site_gauge(loc)} for loc in LOCATIONS]
    statuses = [i["gauge"]["status"] for i in items]
    return {
        "items": items,
        "summary": {
            "stations_total": len(items),
            "stations_reporting": sum(1 for i in items if i["gauge"]["stage_m"] is not None),
            "active_flood_warnings": sum(1 for st in statuses if st in ("warning", "danger")),
            "stations_approaching_warning": statuses.count("approaching"),
            "forecasts_requiring_attention": None,
            "forecasts_note": "No horizon forecast model exists yet, so no forecast can require attention.",
            "computed_from": "Station stage against warning/danger levels using the status rules at /rules",
        },
        "data_mode": data_mode,
        "provenance": DEMO_PROVENANCE,
        "generated_at": _now(),
    }


@app.get("/environmental/{location_id}")
def get_environmental_data(location_id: str, mode: Optional[str] = mode_param()):
    data_mode = require_demo(mode)
    location = get_location(location_id)
    raw = site_readings(location)
    return {
        "location": location,
        "sensor_readings": raw,
        "readings": tagged_readings(raw),
        "data_mode": data_mode,
        "provenance": DEMO_PROVENANCE,
        "observed_at": None,
        "generated_at": _now(),
    }


@app.get("/risk/{location_id}")
def get_risk_assessment(location_id: str, mode: Optional[str] = mode_param()):
    data_mode = require_demo(mode)
    location = get_location(location_id)
    raw = site_readings(location)
    a = assess(raw, data_mode)
    gauge = site_gauge(location, raw["river_gauge_m"])
    importances = ml_metrics.get("feature_importances", []) if ml_metrics else []
    influence = explain_prediction(raw, importances)
    influence["factors"] = influence["factors"][:5]
    flood_score = a["decision"]["composite_scores"]["Flood"]
    return {
        "location": location,
        "sensor_readings": raw,
        "readings": tagged_readings(raw),
        "data_mode": data_mode,
        "provenance": DEMO_PROVENANCE,
        "observed_at": None,
        "generated_at": _now(),
        "flood": {
            "current_risk": a["current_flood"],
            "ml_prediction": a["ml_flood"],
            "combined_score": flood_score,
            "combined_level": combined_level(flood_score),
            "weights": a["decision"]["weights"],
        },
        "heat": a["heat"],
        "air_quality": a["air"],
        "decision_engine": a["decision"],
        "feature_influence": influence,
        "model_feature_importances": importances[:8],
        "gauge": gauge,
        "forecast": forecast_block(a["ml_flood"]),
    }


@app.post("/risk/{location_id}/what-if")
def run_what_if_scenario(location_id: str, scenario: ScenarioRequest, mode: Optional[str] = mode_param()):
    data_mode = require_demo(mode)
    location = get_location(location_id)
    baseline = site_readings(location)
    modified = dict(baseline)
    assumptions = []

    if scenario.rainfall_24h_mm is not None:
        modified["rainfall_24h_mm"] = scenario.rainfall_24h_mm
        if scenario.rainfall_72h_mm is None:
            # Keep the rain that fell 24-72 h ago unchanged; only the last 24 h is replaced.
            antecedent = max(0.0, baseline["rainfall_72h_mm"] - baseline["rainfall_24h_mm"])
            modified["rainfall_72h_mm"] = round(scenario.rainfall_24h_mm + antecedent, 2)
            assumptions.append(f"72-hour rainfall = new 24-hour rainfall + unchanged rain from 24-72 h ago "
                               f"({antecedent:.1f} mm).")
    if scenario.rainfall_72h_mm is not None:
        modified["rainfall_72h_mm"] = scenario.rainfall_72h_mm
    if modified["rainfall_72h_mm"] < modified["rainfall_24h_mm"]:
        raise HTTPException(status_code=422, detail="72-hour rainfall cannot be less than 24-hour rainfall.")
    for k in ("river_gauge_m", "soil_saturation_pct", "temperature_c", "humidity_pct"):
        v = getattr(scenario, k)
        if v is not None:
            modified[k] = v

    b = assess(baseline, data_mode)
    s = assess(modified, data_mode)
    keys = ("rainfall_24h_mm", "rainfall_72h_mm", "river_gauge_m", "soil_saturation_pct", "temperature_c", "humidity_pct")

    now = _now()

    def summary(x, inputs, with_recs=False):
        g = site_gauge(location, inputs["river_gauge_m"])
        out = {
            "gauge": g,
            "alerts": evaluate_alerts(location, inputs, g, x["heat"], x["air"], x["ml_flood"]["flood_probability"],
                                      now, data_mode, scenario=with_recs),
            "inputs": {k: inputs[k] for k in keys},
            "flood_current_score": x["current_flood"]["score"],
            "flood_ml_probability": x["ml_flood"]["flood_probability"],
            "composite_flood_score": x["decision"]["composite_scores"]["Flood"],
            "flood_level": combined_level(x["decision"]["composite_scores"]["Flood"]),
            "heat": {"score": x["heat"]["score"], "heat_index_c": x["heat"]["heat_index_c"],
                     "within_valid_range": x["heat"]["within_valid_range"]},
            "overall_level": x["decision"]["overall_level"],
            "dominant_hazard": x["decision"]["dominant_hazard"],
            "decision": x["decision"]["decision"],
        }
        if with_recs:
            out["recommendations"] = x["decision"]["recommendations"]
        return out

    heat_delta = (s["heat"]["score"] - b["heat"]["score"]
                  if s["heat"]["score"] is not None and b["heat"]["score"] is not None else None)
    return {
        "location_id": location_id,
        "location_name": location["name"],
        "data_mode": data_mode,
        "is_scenario": True,
        "provenance": {**DEMO_PROVENANCE, "note": "Scenario on demo baseline values. Not a forecast."},
        "assumptions": assumptions,
        "generated_at": _now(),
        "baseline": summary(b, baseline),
        "scenario": summary(s, modified, with_recs=True),
        "deltas": {
            "delta_composite_flood_score": s["decision"]["composite_scores"]["Flood"] - b["decision"]["composite_scores"]["Flood"],
            "delta_probability_pct": (None if s["ml_flood"]["flood_probability"] is None else
                                      round((s["ml_flood"]["flood_probability"] - b["ml_flood"]["flood_probability"]) * 100.0, 1)),
            "delta_heat_score": heat_delta,
            "level_escalated": s["decision"]["overall_level"] != b["decision"]["overall_level"],
        },
    }


@app.get("/history/{location_id}")
def get_historical_trends(location_id: str, range_type: str = Query("24 hours"),
                          mode: Optional[str] = mode_param()):
    data_mode = require_demo(mode)
    get_location(location_id)
    base = LOCATION_BASELINES[location_id]
    now = datetime.now(timezone.utc)
    points = []
    # Synthetic shapes (sine/cosine/ramp) around the demo values. Not a record of past conditions.
    if range_type == "7 days":
        for i in range(7):
            dt = now - timedelta(days=6 - i)
            rain = max(0.0, round(base["rainfall_24h_mm"] * (0.4 + 0.9 * math.sin(i * 0.9)), 1))
            river = round(base["river_gauge_m"] - 0.6 + (rain / 50.0) * 0.8, 2)
            soil = min(100.0, max(20.0, round(base["soil_saturation_pct"] - 12.0 + (rain / 40.0) * 15.0, 1)))
            points.append({"timestamp": dt.strftime("%a %d"), "rainfall_mm": rain, "river_gauge_m": river,
                           "soil_saturation_pct": soil})
    elif range_type == "30 days":
        for i in range(10):
            dt = now - timedelta(days=(9 - i) * 3)
            rain = max(0.0, round(base["rainfall_24h_mm"] * (0.3 + 0.8 * math.cos(i * 0.7)), 1))
            river = round(base["river_gauge_m"] - 0.4 + (rain / 60.0) * 0.9, 2)
            soil = min(100.0, max(25.0, round(base["soil_saturation_pct"] - 10.0 + (rain / 45.0) * 12.0, 1)))
            points.append({"timestamp": dt.strftime("%b %d"), "rainfall_mm": rain, "river_gauge_m": river,
                           "soil_saturation_pct": soil})
    else:
        times = ["00:00", "03:00", "06:00", "09:00", "12:00", "15:00", "18:00", "21:00"]
        for i in range(8):
            rain = max(2.0, round(base["rainfall_24h_mm"] * (0.2 + (i / 8) * 0.8), 1))
            river = round(base["river_gauge_m"] - 0.5 + (i / 8) * 0.6, 2)
            soil = min(98.0, round(base["soil_saturation_pct"] - 8.0 + (i / 8) * 10.0, 1))
            points.append({"timestamp": times[i], "rainfall_mm": rain, "river_gauge_m": river,
                           "soil_saturation_pct": soil})
    return {
        "location_id": location_id,
        "range": range_type,
        "data_mode": data_mode,
        "series_type": "synthetic",
        "provenance": {**DEMO_PROVENANCE, "note": "Synthetic curves generated around demo values; "
                                                  "not a historical record."},
        "points": points,
    }


@app.get("/ml/metrics")
def get_ml_metrics():
    if not quarantine.enabled():
        raise HTTPException(status_code=410, detail={
            "code": "legacy_model_quarantined",
            "message": "The legacy synthetic Random Forest is quarantined: it was trained on generated data and is not a "
                       "flood prediction model. Its metrics are not served. Real forecasting status: /forecast/meta.",
            "quarantine": quarantine.notice()})
    if not ml_metrics:
        raise HTTPException(status_code=503, detail="ML evaluation metrics not loaded.")
    return {**ml_metrics, "provenance": MODEL_PROVENANCE, "model_version": MODEL_VERSION}


def site_alerts(location: Dict[str, Any], data_mode: str, evaluated_at: str):
    raw = site_readings(location)
    a = assess(raw, data_mode)
    return evaluate_alerts(location, raw, site_gauge(location, raw["river_gauge_m"]), a["heat"], a["air"],
                           a["ml_flood"]["flood_probability"], evaluated_at, data_mode)


def alerts_payload(alerts, data_mode, evaluated_at):
    return {
        "data_mode": data_mode,
        "provenance": DEMO_PROVENANCE,
        "evaluated_at": evaluated_at,
        "count": len(alerts),
        "counts_by_severity": {s: sum(1 for x in alerts if x["severity"] == s) for s in SEVERITY_ORDER},
        "alerts": alerts,
    }


@app.get("/alerts")
def get_all_alerts(mode: Optional[str] = mode_param()):
    data_mode = require_demo(mode)
    now = _now()
    alerts = [al for loc in LOCATIONS for al in site_alerts(loc, data_mode, now)]
    alerts.sort(key=lambda x: SEVERITY_ORDER.index(x["severity"]))
    return alerts_payload(alerts, data_mode, now)


@app.get("/alerts/{location_id}")
def get_alerts(location_id: str, mode: Optional[str] = mode_param()):
    data_mode = require_demo(mode)
    location = get_location(location_id)
    now = _now()
    return {"location_id": location_id, **alerts_payload(site_alerts(location, data_mode, now), data_mode, now)}


@app.get("/rules")
def get_rules():
    """The rules the backend applies. Shown on the methodology page so both use one definition."""
    return {
        "station_status": {"rules": STATUS_RULES, "labels": STATUS_LABELS, "approach_margin_m": APPROACH_MARGIN_M},
        "alert_rules": ALERT_RULES,
        "severity_order": SEVERITY_ORDER,
        "forecast_horizons_hours": list(FORECAST_HORIZONS),
    }
