"""Model registry for the forecasting research tasks. Nothing is trained in Phase 2.

A model counts as trained only if backend/forecast/models/<task>_<h>h/model_card.json exists AND names a model file
("artifact", relative to that folder) that exists and matches the card's "artifact_sha256". It counts as validated only
if it is trained and the card records a passed validation on the 2011-2015 block. A card without a matching model file
is reported as "invalid_model_card", never as trained or validated. Calibration is recorded separately; until it passes, the
API and UI must call an occurrence output a "score", never a probability.
"""
from __future__ import annotations

import hashlib
import json

from .config import HERE, HORIZONS_H

MODELS_DIR = HERE / "models"
TASKS = {
    "occurrence": {"title": "Flood occurrence", "target": "1 if any valid observed Manual reading in (t, t + H] reaches the warning level in force; "
                                                         "0 only if every hour of every touched day was observed, clean and below warning; "
                                                         "otherwise unknown (never 0). t = 08:00 IST",
                   "candidates": ["Logistic regression", "Random Forest classifier", "XGBoost classifier"],
                   "baselines": ["Historical event frequency (gauge x month)", "Persistence (level above warning at t)"],
                   "metrics": ["PR-AUC", "precision", "recall", "false-alarm ratio", "Brier score", "reliability"]},
    "level": {"title": "River level at the next scheduled 08:00 reading", "target": "Manual river level at exactly 08:00 IST on D + H/24 "
                                                                                 "(same gauge, same stream, exact date join), metres. "
                                                                                 "Not the maximum level during the window",
              "target_name": "level_0800_next_m",
              "candidates": ["XGBoost regressor", "Random Forest regressor"],
              "baselines": ["Persistence", "Linear trend (last 24 h)", "Gauge x month climatology"],
              "metrics": ["MAE", "RMSE", "R2", "skill vs persistence", "near-warning MAE"]},
}


def _evaluation(c: dict) -> dict | None:
    """What the pages show from a model card: the held-out test, beside the no-change baseline on the same rows."""
    t = c.get("test") or {}
    if "primary" not in t:
        return None
    def row(label, m):
        return {"group": label, "n": m["n"], "mae": m["mae"], "rmse": m["rmse"], "mae_persistence": m["mae_persistence"],
                "skill": 1 - m["mae"] / m["mae_persistence"]}
    p, b = t["primary"], t["baselines"]
    rows = [row("All stations", p), row("Near or above the warning level", p["near_warning"]), row("Datum-consistent subset", t["datum_consistent"]),
            row("Stations not seen in training", t["unseen_stations"])]
    rows += [row(f"Station type: {k}", m) for k, m in t["by_station_type"].items()]
    return {"model_version": c["model_version"], "kind": c["kind"], "trained_at": c["trained_at"], "features": c["features"], "fitted_stations": c["fitted_stations"],
            "validation": c["validation"]["metrics"], "gate": c["validation"]["gate"], "groups": rows, "baselines": b, "stations": t["stations"],
            "r2_level": p["r2"], "r2_of_change": 1 - (p["rmse"] / b["persistence"]["rmse"]) ** 2, "residuals": t["residuals"],
            "feature_importance": c["feature_importance"], "authorisation": c["authorisation"]}


def model_status(task: str, horizon_h: int) -> dict:
    card = MODELS_DIR / f"{task}_{horizon_h}h" / "model_card.json"
    if not card.exists():
        return {"task": task, "horizon_h": horizon_h, "trained": False, "validated": False, "calibrated": False if task == "occurrence" else None,
                "status": "not_trained", "metrics": None, "model_card": None,
                "reason": "Not trained. A task is trained only after its readiness requirements are met and the team approves training; code never approves it."}
    try:
        c = json.loads(card.read_text(encoding="utf-8"))
    except ValueError:
        c = {}
    art = card.parent / str(c.get("artifact") or "")
    if not c.get("artifact") or not art.is_file() or hashlib.sha256(art.read_bytes()).hexdigest() != c.get("artifact_sha256"):
        return {"task": task, "horizon_h": horizon_h, "trained": False, "validated": False, "calibrated": False if task == "occurrence" else None,
                "status": "invalid_model_card", "metrics": None, "model_card": str(card.relative_to(HERE.parents[1])),
                "reason": "A model card exists but its model file is missing or does not match the recorded SHA-256; not treated as a model."}
    return {"task": task, "horizon_h": horizon_h, "trained": True, "validated": bool(c.get("validation", {}).get("passed")),
            "calibrated": bool(c.get("calibration", {}).get("passed")) if task == "occurrence" else None,
            "status": "validated" if c.get("validation", {}).get("passed") else "experimental",
            "metrics": c.get("validation", {}).get("metrics"), "model_card": str(card.relative_to(HERE.parents[1])), "reason": None,
            "evaluation": _evaluation(c)}


def all_models() -> list[dict]:
    return [model_status(t, h) for t in TASKS for h in HORIZONS_H]
