"""The river-level model (next scheduled 08:00 IST Manual reading): ONE feature definition for training and serving.

raw columns (pipeline/level_batch + pipeline/rainfall + calendar + static) -> design_matrix() -> model.
Training builds the raw columns for every candidate pair; serving builds them for one gauge and issue date with the same
functions. tests/unit/test_level_model.py compares the two sample by sample.

The model predicts the CHANGE from the 08:00 reading on D to the 08:00 reading on D + H/24; the level is that reading plus
the predicted change. Absolute level, coordinates, gauge id, year, reading counts and quality flags are not inputs: they
identify the gauge or the observation regime rather than the river's behaviour.
"""
from __future__ import annotations

import hashlib
import json
from datetime import date, timedelta

import numpy as np
import pandas as pd

from . import observations, registry
from .cache import single_flight
from .config import ARTIFACTS, CWC_VALIDATED, IPED_PATH, RAIN_LAG_DAYS
from .pipeline.calendar import calendar_features
from .pipeline.level_batch import level_features_batch
from .pipeline.level_history import HISTORY, SUBDAILY, add_history, load_subdaily
from .pipeline.levels import threshold_in_force
from .pipeline.rainfall import load_iped, rainfall_features
from .splits import temporal_block

DYNAMIC = ["level_minus_warning_m", "level_change_1d_m", "level_change_3d_m", "level_change_7d_m", "below_30d_max_m",
           "rain_1d_mm", "rain_3d_mm", "rain_7d_mm", "rain_10d_mm", "rain_30d_mm", "api_k085_mm", "api_k090_mm",
           "month_sin", "month_cos"]
STATIC = ["log_catchment_area_km2", "stream_order", "relief_ratio", "annual_precipitation_mm", "is_regulated"]
RECENT = HISTORY + list(SUBDAILY)
FEATURE_SETS = {"dynamic": DYNAMIC, "dynamic_static": DYNAMIC + STATIC,                        # round 1
                "history_static": DYNAMIC + HISTORY + STATIC, "recent_static": DYNAMIC + RECENT + STATIC}   # round 2
DATUM_REJECT = ("mixed_within_day", "no_datum_reference", "no_station_record")     # same list as targets.scheduled_pairs


@single_flight(maxsize=1)
def static_table() -> pd.DataFrame:
    s = pd.read_csv(ARTIFACTS / "static_features.csv", dtype={"gauge_id": str})
    t = pd.read_csv(ARTIFACTS / "station_features.csv", dtype={"gauge_id": str})
    return s.merge(t[["gauge_id", "is_regulated", "station_type"]], on="gauge_id", how="left")


def design_matrix(raw: pd.DataFrame, features: list[str]) -> pd.DataFrame:
    """Model inputs in fixed order, float32. Missing stays NaN. `raw` needs gauge_id, issue_date and the level and
    rainfall columns of the feature dictionary."""
    s = static_table().set_index("gauge_id")
    g = raw["gauge_id"].astype(str)
    cal = calendar_features(raw["issue_date"])
    out = pd.DataFrame(index=raw.index)
    for f in features:
        if f == "below_30d_max_m":
            v = raw["level_max_30d_m"].astype(float) - raw["level_m"].astype(float)
        elif f in ("month_sin", "month_cos"):
            v = cal[f]
        elif f == "log_catchment_area_km2":
            v = np.log1p(g.map(s["catchment_area_km2"]).astype(float))
        elif f in STATIC:
            v = g.map(s[f]).astype(float)
        else:
            v = raw[f].astype(float)
        out[f] = np.asarray(v, dtype="float32")
    return out[features]


# ------------------------------------------------------------------------------------------------ serving
class Unavailable(Exception):
    """No prediction for this gauge and date, with a machine-readable reason."""
    def __init__(self, code: str, message: str):
        super().__init__(message); self.code = code


@single_flight(maxsize=2)
def load(horizon_h: int):
    """(card, predictor). The registry has already matched the file's SHA-256 to the model card."""
    st = registry.model_status("level", horizon_h)
    if not st["trained"]:
        raise Unavailable("model_not_trained", st["reason"])
    d = registry.MODELS_DIR / f"level_{horizon_h}h"
    card = json.loads((d / "model_card.json").read_text(encoding="utf-8"))
    path = d / card["artifact"]
    if path.suffix == ".json":
        from xgboost import XGBRegressor
        m = XGBRegressor(); m.load_model(path)
    else:
        import joblib
        m = joblib.load(path)
    return card, m


@single_flight(maxsize=16)
def _gauge_eligibility(gauge_id: str) -> pd.DataFrame:
    p = CWC_VALIDATED / "gauge_day_eligibility.parquet"
    if p.exists():
        e = pd.read_parquet(p, filters=[("gauge_id", "==", gauge_id)])
    else:
        e = observations.eligibility()
        e = e[e["gauge_id"].astype(str) == gauge_id]
    return e.assign(gauge_id=e["gauge_id"].astype(str), date=e["date"].astype(str))


@single_flight(maxsize=16)
def _gauge_subdaily(gauge_id: str) -> pd.DataFrame:
    return load_subdaily(CWC_VALIDATED / "hourly_observations.parquet", [gauge_id])


@single_flight(maxsize=16)
def _gauge_iped(gauge_id: str) -> pd.DataFrame:
    return load_iped(IPED_PATH, gauges=[gauge_id])


def issue_level_row(gauge_id: str, issue: date) -> dict:
    """The level columns at one issue date, as plain values (shown on the inputs table)."""
    k = pd.DataFrame({"gauge_id": [gauge_id], "issue_date": [issue.isoformat()]})
    return level_features_batch(observations.readings(gauge_id), k, observations.thresholds(), _gauge_eligibility(gauge_id)).iloc[0].to_dict()


def raw_row(gauge_id: str, issue: date) -> pd.DataFrame:
    """The raw feature row for one gauge and issue date, built by the same functions as the training table."""
    man = observations.readings(gauge_id)
    days = [(issue - timedelta(days=k)).isoformat() for k in range(29, -1, -1)]        # add_history looks back 29 days
    hist = pd.DataFrame({"gauge_id": gauge_id, "issue_date": days})
    lf = level_features_batch(man, hist, observations.thresholds(), _gauge_eligibility(gauge_id))
    lf = add_history(pd.concat([hist, lf], axis=1), _gauge_subdaily(gauge_id)).iloc[[-1]].drop(columns=["gauge_id", "issue_date"])
    keys = hist.iloc[[-1]].reset_index(drop=True)
    rf = rainfall_features(_gauge_iped(gauge_id), keys).drop(columns=["gauge_id", "issue_date"])
    return pd.concat([keys, lf.reset_index(drop=True), rf.reset_index(drop=True)], axis=1)


def check_inputs(gauge_id: str, issue: date, raw: pd.Series) -> None:
    """The sample rules of targets.scheduled_pairs, applied to the issue day (the target does not exist yet)."""
    if raw["qc_issue_reading"] == "missing":
        raise Unavailable("no_issue_reading", f"No Manual reading at exactly 08:00 IST on {issue}. An older reading is never used in its place.")
    if raw["qc_issue_reading"] != "ok":
        raise Unavailable("issue_reading_not_good", f"The 08:00 reading on {issue} failed quality control, so it is not used.")
    e = _gauge_eligibility(gauge_id)
    day = e[e["date"] == issue.isoformat()]
    status = None if day.empty else str(day["datum_status"].iloc[0])
    ref = "" if day.empty else str(day["datum_reference"].iloc[0])
    if status is None or status in DATUM_REJECT or ref == "mixed":
        raise Unavailable("datum_inconsistent", f"The datum record for {issue} is missing or mixed, so the reading cannot be compared with other days.")
    if not np.isfinite(float(raw["rain_1d_mm"])):
        raise Unavailable("rainfall_unavailable", f"IPED has no rainfall for {issue - timedelta(days=RAIN_LAG_DAYS)}, which this model needs (IPED covers 1991-2023).")


def danger_in_force(gauge_id: str, issue: date, warning: float | None) -> float | None:
    """The danger level in force on the issue date, for display only (not a model input). Given only where the warning
    level is comparable with the readings (same dated-threshold and datum rules); otherwise None. Never a latest value."""
    if warning is None:
        return None
    th = observations.thresholds()
    if th is None or "danger_level_m" not in th:
        return None
    v, status = threshold_in_force(th, gauge_id, issue, column="danger_level_m")
    return None if status != "ok" or v is None else round(float(v), 3)


def predict(gauge_id: str, issue: date, horizon_h: int) -> dict:
    card, model = load(horizon_h)
    if not observations.status()["available"]:
        raise Unavailable("observations_unavailable", observations.status()["reason"])
    raw = raw_row(gauge_id, issue)
    row = raw.iloc[0]
    check_inputs(gauge_id, issue, row)
    change = float(model.predict(design_matrix(raw, card["features"]))[0])
    level = float(row["level_m"])
    target_date = issue + timedelta(days=horizon_h // 24)
    obs = observations.readings(gauge_id)
    t = pd.to_datetime(obs["obs_time"], utc=True).dt.tz_convert("Asia/Kolkata")
    hit = obs[(t.dt.strftime("%Y-%m-%d") == target_date.isoformat()).values]
    actual = None
    if len(hit) and str(hit["quality"].iloc[0]).lower() == "good" and np.isfinite(hit["level_m"].iloc[0]):
        actual = float(hit["level_m"].iloc[0])
    trend = row["level_change_1d_m"]
    warning = None if not np.isfinite(row["level_minus_warning_m"]) else round(level - float(row["level_minus_warning_m"]), 3)
    block = str(temporal_block(pd.Series([pd.Timestamp(issue)])).iloc[0])
    return {"prediction": {"level_m": round(level + change, 3), "change_m": round(change, 3), "unit": "m (CWC Reduced Level)",
                           "kind": "model_prediction", "target_time": f"{target_date}T08:00:00+05:30"},
            "issue_level_m": level, "warning_level_m": warning, "danger_level_m": danger_in_force(gauge_id, issue, warning),
            "baselines": [{"name": "Persistence (no change)", "level_m": level},
                          {"name": "Linear trend (last 24 h)", "level_m": None if not np.isfinite(trend) else round(level + float(trend) * horizon_h / 24, 3)}],
            "recorded_level_m": actual, "period": block,
            "in_sample": block in card["fitted_on_blocks"],
            "model_version": card["model_version"], "artifact_sha256": card["artifact_sha256"]}


def sha256(p) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()
