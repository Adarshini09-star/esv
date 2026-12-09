from typing import Any, Dict, List, Optional

# Phase 0 note: these thresholds are placeholders carried over from the prototype. They have no
# published basis and are replaced in Phase 3 by a versioned rule table with per-site thresholds.
LEVEL_THRESHOLDS = {"Critical": 75, "High": 55, "Moderate": 35}
FLOOD_PROB_CRITICAL = 0.70
FLOOD_PROB_HIGH = 0.45

# Directive text per hazard and level. Each hazard has its own wording so that, for example,
# heat can never trigger a flood-barrier directive.
DIRECTIVES = {
    "Flood": {
        "Critical": "Escalate flood response: prepare evacuation of low-lying areas and pre-position pumps",
        "High": "Mobilise flood field teams and inspect drainage and culverts",
        "Moderate": "Increase monitoring of river stage and rainfall",
    },
    "Heat Stress": {
        "Critical": "Issue extreme heat advisory and open cooling centres",
        "High": "Issue heat advisory; enforce outdoor work-rest and hydration schedules",
        "Moderate": "Heat caution: advise hydration and shade for outdoor workers",
    },
    "Air Quality": {
        "Critical": "Issue air-quality emergency advisory",
        "High": "Issue air-quality advisory for sensitive groups",
        "Moderate": "Monitor air quality; advise sensitive groups",
    },
}
ROUTINE = "Routine monitoring"


def _level(score: float) -> str:
    for name, threshold in LEVEL_THRESHOLDS.items():
        if score >= threshold:
            return name
    return "Low"


def generate_decision(
    current_flood: Dict[str, Any],
    ml_flood: Dict[str, Any],
    heat: Dict[str, Any],
    air: Dict[str, Any],
    data_mode: str = "demo",
) -> Dict[str, Any]:
    """
    Combines the flood rule index and model probability, the heat index (only when within its valid
    range) and the indicative air-quality score into a level, a hazard-specific directive and
    recommendations. Water-quality and soil scores are no longer part of this calculation.
    """
    current_score = current_flood["score"]
    raw_prob = ml_flood.get("flood_probability")
    model_quarantined = raw_prob is None          # the synthetic model is quarantined: no number, no substitute
    predicted_prob = None if model_quarantined else float(raw_prob)

    if model_quarantined:
        # Rule-based index only. Nothing replaces the quarantined synthetic model.
        composite_flood = int(current_score)
        weights = {"flood_rule_index": 1.0, "flood_model_probability": 0.0,
                   "note": "Synthetic model quarantined; the flood score is the rule-based index alone."}
    else:
        # 40% rule-based index + 60% model probability (unchanged prototype weighting; both derive from the
        # same synthetic formula, see audit Stage 1 section 6). Developer override only.
        composite_flood = int(round(current_score * 0.4 + int(round(predicted_prob * 100)) * 0.6))
        weights = {"flood_rule_index": 0.4, "flood_model_probability": 0.6}

    domain_scores: Dict[str, Optional[int]] = {
        "Flood": composite_flood,
        "Heat Stress": heat.get("score"),  # None when outside the heat index's valid range
        "Air Quality": air["score"],
    }
    scored = {k: v for k, v in domain_scores.items() if v is not None}
    dominant_domain = max(scored.items(), key=lambda x: x[1])[0]
    max_hazard_score = scored[dominant_domain]

    flood_level = _level(composite_flood)
    if predicted_prob is not None and predicted_prob >= FLOOD_PROB_CRITICAL:
        flood_level = "Critical"
    elif predicted_prob is not None and predicted_prob >= FLOOD_PROB_HIGH and flood_level in ("Low", "Moderate"):
        flood_level = "High"

    levels = {
        "Flood": flood_level,
        "Heat Stress": _level(heat["score"]) if heat.get("score") is not None else None,
        "Air Quality": _level(air["score"]),
    }
    order = ["Low", "Moderate", "High", "Critical"]
    driving_hazard = max((h for h in levels if levels[h] is not None), key=lambda h: (order.index(levels[h]), scored.get(h, 0)))
    overall_level = levels[driving_hazard]
    decision = DIRECTIVES[driving_hazard].get(overall_level, ROUTINE) if overall_level != "Low" else ROUTINE

    reasons: List[str] = []
    if levels["Flood"] in ("High", "Critical"):
        model_part = ("synthetic model quarantined" if predicted_prob is None
                      else f"synthetic-model score {predicted_prob:.1%} (developer override)")
        reasons.append(
            f"Flood: rule index {current_score}/100 ({model_part}); drivers: {', '.join(current_flood['factors'][:2])}"
        )
    if heat.get("score") is not None and heat["score"] >= 50:
        reasons.append(f"Heat: heat index {heat['heat_index_c']} °C ({heat['level']})")
    if heat.get("within_valid_range") is False:
        reasons.append(f"Heat: heat index {heat['heat_index_c']} °C is outside the NWS chart range and was not scored")
    if air["score"] >= 50:
        reasons.append(f"Air: indicative AQI {air['aqi']}, dominant pollutant {air['dominant_pollutant']}")
    if not reasons:
        reasons.append("No hazard reached the High level under the current inputs.")

    recommendations: List[Dict[str, str]] = []
    if levels["Flood"] in ("High", "Critical"):
        recommendations.append({
            "hazard": "Flood",
            "priority": "Immediate" if levels["Flood"] == "Critical" else "High",
            "action": "Inspect low-lying drainage channels and clear culvert obstructions",
            "rationale": f"Rule index {current_score}/100" + ("." if predicted_prob is None else f"; synthetic-model score {predicted_prob:.1%}."),
        })
        recommendations.append({
            "hazard": "Flood",
            "priority": "High",
            "action": "Pre-position mobile pumps at low-elevation areas",
            "rationale": "; ".join(current_flood["factors"][:2]),
        })
    if heat.get("score") is not None and heat["score"] >= 50:
        recommendations.append({
            "hazard": "Heat Stress",
            "priority": "High" if heat["score"] >= 70 else "Medium",
            "action": "Enforce outdoor worker hydration intervals and shade rotations",
            "rationale": heat["advisory"],
        })
    if air["score"] >= 50:
        recommendations.append({
            "hazard": "Air Quality",
            "priority": "Medium",
            "action": "Issue air-quality advice for sensitive groups",
            "rationale": f"Indicative AQI {air['aqi']} ({air['category']}), dominant {air['dominant_pollutant']}.",
        })
    if not recommendations:
        recommendations.append({
            "hazard": "None",
            "priority": "Routine",
            "action": "Continue routine monitoring",
            "rationale": "No hazard reached the High level.",
        })

    return {
        "overall_level": overall_level,
        "overall_score": max_hazard_score,
        "dominant_hazard": driving_hazard,
        "decision": decision,
        "causal_reasons": reasons,
        "recommendations": recommendations,
        "composite_scores": domain_scores,
        "weights": weights,
        "synthetic_model_status": "quarantined" if model_quarantined else "legacy_synthetic_demo",
        "data_mode": data_mode,
        "actionable": data_mode == "operational",
        "method": "Prototype thresholds without a published basis; replaced in Phase 3",
    }


def explain_prediction(features: Dict[str, float], model_importances: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    NOT SHAP. Global impurity importance multiplied by the percentage difference from fixed reference
    values. It indicates which inputs are far from typical, weighted by how often the model splits on
    them; it does not decompose the prediction. Replaced by SHAP in Phase 2.
    """
    reference = {
        "rainfall_24h_mm": 15.0,
        "rainfall_72h_mm": 35.0,
        "river_gauge_m": 2.5,
        "soil_saturation_pct": 50.0,
        "elevation_m": 35.0,
        "slope_degrees": 6.0,
        "impervious_surface_pct": 35.0,
        "drainage_capacity_m3s": 65.0,
    }
    imp_dict = {item["feature"]: item["importance"] for item in model_importances}
    factors = []
    for feat, base_val in reference.items():
        if feat not in features:
            continue
        current_val = features[feat]
        imp = imp_dict.get(feat, 0.0)
        pct_diff = (current_val - base_val) / base_val if base_val else 0.0
        if feat in ("elevation_m", "drainage_capacity_m3s"):  # higher is assumed protective
            pct_diff = -pct_diff
        influence = pct_diff * imp * 100.0
        if abs(influence) > 1.5:
            factors.append({
                "feature": feat,
                "current_value": current_val,
                "reference_value": base_val,
                "direction": "Raises" if influence > 0 else "Lowers",
                "influence": round(influence, 1),
                "importance_weight": round(imp, 3),
            })
    factors.sort(key=lambda x: abs(x["influence"]), reverse=True)
    return {
        "method": "importance_x_deviation",
        "is_shap": False,
        "note": "Global feature importance multiplied by % difference from fixed reference values. "
                "Not SHAP and not a decomposition of this prediction.",
        "factors": factors,
    }
