"""Quarantine of the legacy synthetic Random Forest (backend/models/flood_model.joblib).

That model was trained and evaluated on 5,000 generated rows whose flood label is a threshold on a hand-written
formula (backend/ml/train_flood_model.py). Its metrics measure agreement with that formula, not skill at predicting
real floods. Decision of 1 December 2026: quarantine it. The artifact is kept unchanged for the record.

Default: QUARANTINED. The model is not loaded, and no endpoint returns a number from it.
  - /risk, /risk/{id}/what-if, /alerts: the archived Phase 0 interface study (fictional sites, demo mode) keeps working
    on its rule-based index only; every model field is null with status "quarantined".
  - /ml/metrics: HTTP 410 with code "legacy_model_quarantined".
Developer-only override for archival study: TERRASENSE_LEGACY_SYNTHETIC_MODEL=enabled. Even then every output says
"legacy_synthetic_demo" and "synthetic_model": true, and only demo mode (fictional sites) is served.
See docs/forecast/LEGACY_QUARANTINE.md.
"""
import os

ENV_FLAG = "TERRASENSE_LEGACY_SYNTHETIC_MODEL"
ARTIFACT = "backend/models/flood_model.joblib"
ARTIFACT_SHA256 = "ffe2404a289654f3"   # prefix, recorded 2026-12-01; the artifact is not modified
DOC = "docs/forecast/LEGACY_QUARANTINE.md"


def enabled() -> bool:
    return os.environ.get(ENV_FLAG, "").strip().lower() == "enabled"


def status() -> str:
    return "legacy_synthetic_demo" if enabled() else "quarantined"


NOTICE = {
    "status": "quarantined",
    "synthetic_model": True,
    "artifact": ARTIFACT,
    "reason": "Trained and evaluated on 5,000 synthetic rows labelled by a hand-written formula. It is not a flood "
              "prediction model and is not used for any real prediction.",
    "decided_on": "2026-12-01",
    "documentation": DOC,
    "replacement": "None. No flood-occurrence model is trained: see /forecast/meta.",
}


def notice() -> dict:
    return {**NOTICE, "status": status()}


LEGACY_PATHS = ("/risk", "/alerts", "/ml/metrics", "/locations", "/environmental", "/history", "/rules", "/health")
HEADER = "X-TerraSense-Legacy"


def header_value() -> str:
    return f"phase0-interface-study; synthetic-model={status()}"
