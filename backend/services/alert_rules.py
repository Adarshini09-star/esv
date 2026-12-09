"""
Documented monitoring rules: station status and alerts with recommended actions.

Every alert comes from a rule in ALERT_RULES. Each rule states its condition, the source of its threshold,
the recommended action and the role responsible. Nothing here is generated text. The rules are served at
GET /rules so the interface shows the same definitions the backend applies.

Rule-based monitoring (stage against warning/danger levels) is kept separate from the flood model.
"""
from typing import Any, Dict, List, Optional

# Margin below the warning level at which a station counts as "approaching". This is a TerraSense prototype
# value, not an official one; in operation it is set per station by the authority.
APPROACH_MARGIN_M = 0.5

STATUS_ORDER = ["normal", "approaching", "warning", "danger"]
STATUS_LABELS = {
    "normal": "Normal",
    "approaching": "Approaching warning level",
    "warning": "Warning level crossed",
    "danger": "Danger level crossed",
    "unknown": "No reading",
}

STATUS_RULES = [
    {"status": "danger", "condition": "stage ≥ danger level"},
    {"status": "warning", "condition": "warning level ≤ stage < danger level"},
    {"status": "approaching", "condition": f"warning level − {APPROACH_MARGIN_M} m ≤ stage < warning level",
     "note": "Approach margin is a TerraSense prototype value, to be set per station by the authority."},
    {"status": "normal", "condition": f"stage < warning level − {APPROACH_MARGIN_M} m"},
]

SEVERITY_ORDER = ["Critical", "Warning", "Advisory", "Informational"]

IMD_RAIN = "IMD rainfall intensity categories for 24-hour rainfall (heavy 64.5–115.5 mm, very heavy 115.6–204.4 mm, extremely heavy ≥ 204.5 mm)"
NWS_HEAT = "NWS heat index categories (extreme caution 32–39 °C, danger 39–51 °C, extreme danger ≥ 52 °C)"
EPA_AQI = "US EPA AQI categories (indicative AQI only; see methodology)"

ALERT_RULES: List[Dict[str, Any]] = [
    {"id": "STAGE-DANGER", "hazard": "Flood", "severity": "Critical",
     "title": "River stage at or above danger level",
     "condition": "stage ≥ danger level", "threshold_source": "Station danger level",
     "action": "Alert the district emergency operations centre and begin evacuation preparations for low-lying areas as set out in the district flood plan.",
     "role": "District emergency operations centre duty officer"},
    {"id": "STAGE-WARNING", "hazard": "Flood", "severity": "Warning",
     "title": "River stage above warning level",
     "condition": "warning level ≤ stage < danger level", "threshold_source": "Station warning level",
     "action": "Notify the designated flood monitoring officer, move gauge readings to hourly, and inspect embankments and drainage outfalls.",
     "role": "Flood-cell duty officer"},
    {"id": "STAGE-APPROACH", "hazard": "Flood", "severity": "Advisory",
     "title": "River stage approaching warning level",
     "condition": f"warning level − {APPROACH_MARGIN_M} m ≤ stage < warning level",
     "threshold_source": "Station warning level and TerraSense approach margin",
     "action": "Increase monitoring frequency and notify the designated flood monitoring officer.",
     "role": "Flood monitoring officer"},
    {"id": "RAIN-EXTREME", "hazard": "Rainfall", "severity": "Critical",
     "title": "Extremely heavy rainfall in the last 24 hours",
     "condition": "24-hour rainfall ≥ 204.5 mm", "threshold_source": IMD_RAIN,
     "action": "Treat flash flooding as likely: check low-lying settlements, underpasses and small streams, and keep river stage under close watch.",
     "role": "Flood-cell duty officer"},
    {"id": "RAIN-VERY-HEAVY", "hazard": "Rainfall", "severity": "Warning",
     "title": "Very heavy rainfall in the last 24 hours",
     "condition": "115.6 mm ≤ 24-hour rainfall < 204.5 mm", "threshold_source": IMD_RAIN,
     "action": "Check drains, culverts and known waterlogging spots; increase river stage monitoring.",
     "role": "Flood-cell duty officer"},
    {"id": "RAIN-HEAVY", "hazard": "Rainfall", "severity": "Advisory",
     "title": "Heavy rainfall in the last 24 hours",
     "condition": "64.5 mm ≤ 24-hour rainfall < 115.6 mm", "threshold_source": IMD_RAIN,
     "action": "Check drains and culverts in low-lying areas and watch river stage.",
     "role": "Municipal drainage officer"},
    {"id": "HEAT-EXTREME-DANGER", "hazard": "Heat", "severity": "Warning",
     "title": "Heat index in the extreme danger category",
     "condition": "heat index ≥ 52 °C (within the valid range)", "threshold_source": NWS_HEAT,
     "action": "Issue a heat advisory and suspend strenuous outdoor work.",
     "role": "District health officer"},
    {"id": "HEAT-DANGER", "hazard": "Heat", "severity": "Advisory",
     "title": "Heat index in the danger category",
     "condition": "39 °C ≤ heat index < 52 °C", "threshold_source": NWS_HEAT,
     "action": "Advise outdoor workers on hydration, shade and work-rest cycles.",
     "role": "District health officer"},
    {"id": "HEAT-EXTREME-CAUTION", "hazard": "Heat", "severity": "Informational",
     "title": "Heat index in the extreme caution category",
     "condition": "32 °C ≤ heat index < 39 °C", "threshold_source": NWS_HEAT,
     "action": "No action required; note for field teams working outdoors.",
     "role": "District health officer"},
    {"id": "AIR-UNHEALTHY", "hazard": "Air quality", "severity": "Advisory",
     "title": "Indicative AQI in the unhealthy range",
     "condition": "indicative AQI ≥ 151", "threshold_source": EPA_AQI,
     "action": "Advise the public, especially sensitive groups, to limit outdoor exertion.",
     "role": "Pollution control officer"},
    {"id": "AIR-SENSITIVE", "hazard": "Air quality", "severity": "Informational",
     "title": "Indicative AQI unhealthy for sensitive groups",
     "condition": "101 ≤ indicative AQI ≤ 150", "threshold_source": EPA_AQI,
     "action": "No action required; sensitive groups may limit prolonged outdoor exertion.",
     "role": "Pollution control officer"},
    {"id": "MODEL-ELEVATED", "hazard": "Flood", "severity": "Informational",
     "title": "Flood model output at or above 50%",
     "condition": "model probability ≥ 0.5", "threshold_source": "Inactive: the synthetic model is quarantined (2026-12-01), so this rule never fires unless the developer override is set",
     "action": "Review river stage and rainfall. The model alone is not a basis for action.",
     "role": "Flood-cell duty officer"},
]
RULES_BY_ID = {r["id"]: r for r in ALERT_RULES}


def gauge_status(stage: Optional[float], warning: Optional[float], danger: Optional[float]) -> str:
    if stage is None or warning is None or danger is None:
        return "unknown"
    if stage >= danger:
        return "danger"
    if stage >= warning:
        return "warning"
    if stage >= warning - APPROACH_MARGIN_M:
        return "approaching"
    return "normal"


def gauge_block(stage: Optional[float], thresholds: Dict[str, Any], source_type: str, observed_at=None) -> Dict[str, Any]:
    w, d = thresholds.get("warning_level_m"), thresholds.get("danger_level_m")
    status = gauge_status(stage, w, d)
    return {
        "stage_m": stage,
        "warning_level_m": w,
        "danger_level_m": d,
        "margin_to_warning_m": round(stage - w, 2) if stage is not None and w is not None else None,
        "margin_to_danger_m": round(stage - d, 2) if stage is not None and d is not None else None,
        "status": status,
        "status_label": STATUS_LABELS[status],
        "approach_margin_m": APPROACH_MARGIN_M,
        "threshold_source": thresholds.get("source"),
        "source_type": source_type,
        "observed_at": observed_at,
    }


def _alert(rule_id: str, station: Dict[str, Any], measurement: Dict[str, Any], threshold: Dict[str, Any],
           evaluated_at: str, data_mode: str, scenario: bool) -> Dict[str, Any]:
    rule = RULES_BY_ID[rule_id]
    return {
        "id": f"{station['id']}:{rule_id}",
        "rule_id": rule_id,
        "station_id": station["id"],
        "station_name": station["name"],
        "severity": rule["severity"],
        "hazard": rule["hazard"],
        "title": rule["title"],
        "condition": rule["condition"],
        "measurement": measurement,
        "threshold": {**threshold, "source": threshold.get("source") or rule["threshold_source"]},
        "recommended_action": rule["action"],
        "responsible_role": rule["role"],
        "evaluated_at": evaluated_at,
        "observed_at": None if data_mode == "demo" else measurement.get("observed_at"),
        "data_mode": data_mode,
        "is_scenario": scenario,
    }


def evaluate_alerts(station: Dict[str, Any], readings: Dict[str, float], gauge: Dict[str, Any],
                    heat: Dict[str, Any], air: Dict[str, Any], model_probability: Optional[float],
                    evaluated_at: str, data_mode: str, scenario: bool = False) -> List[Dict[str, Any]]:
    out = []
    stage = gauge["stage_m"]
    stage_m = {"name": "River stage", "value": stage, "unit": "m"}
    src = gauge.get("threshold_source")
    if gauge["status"] == "danger":
        out.append(_alert("STAGE-DANGER", station, stage_m,
                          {"name": "Danger level", "value": gauge["danger_level_m"], "unit": "m", "source": src},
                          evaluated_at, data_mode, scenario))
    elif gauge["status"] == "warning":
        out.append(_alert("STAGE-WARNING", station, stage_m,
                          {"name": "Warning level", "value": gauge["warning_level_m"], "unit": "m", "source": src},
                          evaluated_at, data_mode, scenario))
    elif gauge["status"] == "approaching":
        out.append(_alert("STAGE-APPROACH", station, stage_m,
                          {"name": "Warning level", "value": gauge["warning_level_m"], "unit": "m", "source": src},
                          evaluated_at, data_mode, scenario))

    rain = readings.get("rainfall_24h_mm")
    if rain is not None:
        rain_m = {"name": "24-hour rainfall", "value": rain, "unit": "mm"}
        for rid, lo in (("RAIN-EXTREME", 204.5), ("RAIN-VERY-HEAVY", 115.6), ("RAIN-HEAVY", 64.5)):
            if rain >= lo:
                out.append(_alert(rid, station, rain_m, {"name": "Lower bound of category", "value": lo, "unit": "mm"},
                                  evaluated_at, data_mode, scenario))
                break

    if heat.get("within_valid_range") and heat.get("heat_index_c") is not None:
        hi = heat["heat_index_c"]
        hi_m = {"name": "Heat index", "value": hi, "unit": "°C"}
        for rid, lo in (("HEAT-EXTREME-DANGER", 52.0), ("HEAT-DANGER", 39.0), ("HEAT-EXTREME-CAUTION", 32.0)):
            if hi >= lo:
                out.append(_alert(rid, station, hi_m, {"name": "Lower bound of category", "value": lo, "unit": "°C"},
                                  evaluated_at, data_mode, scenario))
                break

    aqi = air.get("aqi") if air else None
    if aqi is not None:
        aqi_m = {"name": "Indicative AQI", "value": aqi, "unit": ""}
        if aqi >= 151:
            out.append(_alert("AIR-UNHEALTHY", station, aqi_m, {"name": "Lower bound of category", "value": 151, "unit": ""},
                              evaluated_at, data_mode, scenario))
        elif aqi >= 101:
            out.append(_alert("AIR-SENSITIVE", station, aqi_m, {"name": "Lower bound of category", "value": 101, "unit": ""},
                              evaluated_at, data_mode, scenario))

    if model_probability is not None and model_probability >= 0.5:
        out.append(_alert("MODEL-ELEVATED", station,
                          {"name": "Model probability", "value": round(model_probability, 4), "unit": ""},
                          {"name": "Rule threshold", "value": 0.5, "unit": ""}, evaluated_at, data_mode, scenario))

    out.sort(key=lambda a: SEVERITY_ORDER.index(a["severity"]))
    return out
