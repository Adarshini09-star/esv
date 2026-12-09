"""Logic behind the /forecast API. Predictions come only from a trained, hash-checked model (level_model.py).

What else it returns, with provenance on every value:
  - the registry and readiness of each task and horizon;
  - the datasets in hand and their coverage;
  - for a gauge and issue date, the inputs that exist today (IPED rainfall, calendar, static catchment, station), and
    the inputs that are missing (river level), each with its reason;
  - the historical event frequency baseline, labelled as what it is.
"""
from __future__ import annotations

import json
import math
from datetime import date, datetime, timezone

import numpy as np
import pandas as pd

from .cache import single_flight
from . import feature_dictionary as FD
from . import issue_time, level_model, observations, registry
from .baselines import LABEL as EVENT_FREQUENCY_LABEL
from .config import ISSUE_TIME_STATUS, ARTIFACTS, HORIZONS_H, IPED_PATH, IST, ISSUE_TIME_OF_DAY_IST, RAIN_LAG_DAYS, SPLIT_GAP_DAYS, TEST_YEARS, TRAIN_YEARS, VALIDATION_YEARS
from .pipeline.calendar import calendar_features
from .pipeline.levels import LEVEL_COLUMNS
from .pipeline.rainfall import IpedUnavailable, load_iped, rainfall_features
from .provenance import InputKind, InputRecord


class NotFound(Exception):
    pass


class InputError(Exception):
    def __init__(self, message: str, code: str = "invalid_input"):
        super().__init__(message); self.code = code


@single_flight(maxsize=1)
def _artifacts():
    a = ARTIFACTS
    cat = pd.read_csv(a / "station_catalog.csv", dtype={"gauge_id": str, "station_group": str})
    return {
        "catalog": cat.set_index("gauge_id", drop=False),
        "static": pd.read_csv(a / "static_features.csv", dtype={"gauge_id": str}).set_index("gauge_id"),
        "station": pd.read_csv(a / "station_features.csv", dtype={"gauge_id": str}).set_index("gauge_id"),
        "event_frequency": pd.read_csv(a / "event_frequency.csv", dtype={"gauge_id": str}),
        "iped_coverage": json.loads((a / "iped_coverage.json").read_text()),
        "manifest": json.loads((a / "MANIFEST.json").read_text()),
    }


def _v(x):
    if x is None:
        return None
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, (float, np.floating)):
        return None if not math.isfinite(float(x)) else float(x)
    return x


def station(gauge_id: str) -> dict:
    cat = _artifacts()["catalog"]
    if gauge_id not in cat.index:
        raise NotFound(f"Gauge {gauge_id} is not one of the 155 INDOFLOODS gauges.")
    return {k: _v(v) for k, v in cat.loc[gauge_id].to_dict().items()}


def stations() -> list[dict]:
    cat = _artifacts()["catalog"]
    keep = ["gauge_id", "station_name", "river", "basin", "state", "station_type", "is_regulated", "stage_only", "datum_suspect",
            "station_group", "sub_basin", "iped_first", "iped_last", "iped_missing_area_fraction", "latest_event_1991_2020"]
    return [{k: _v(r[k]) for k in keep} for _, r in cat.iterrows()]


def iped_available() -> tuple[bool, str | None]:
    if not IPED_PATH.exists():
        return False, f"IPED daily rainfall file not found at {IPED_PATH} (copy it from the Member 1 handover; see docs/forecast/README.md)."
    try:
        import pyarrow  # noqa: F401
    except ImportError:
        return False, "pyarrow is not installed; run pip install -r requirements.txt."
    return True, None


def datasets() -> list[dict]:
    art = _artifacts(); cov = art["iped_coverage"]; obs = observations.status()
    ok, why = iped_available()
    return [
        {"name": "IPED daily catchment rainfall", "kind": InputKind.HISTORICAL_RAINFALL_IPED.value, "status": "available" if ok else "not_installed",
         "coverage": f"{cov['first_day']} to {cov['last_day']}, {cov['gauges']} catchments", "as_of": cov["last_day"],
         "note": why or f"{cov['catchments_missing_area_over_half']} catchments have more than half their area outside the IPED grid."},
        {"name": "INDOFLOODS flood events", "kind": "historical_event", "status": "available", "coverage": "4,548 events, 1965 to 2020, 155 gauges",
         "as_of": "2020-09-28", "note": "Positive events only: dates are daily, and days without a recorded event are not known to be flood-free."},
        {"name": "INDOFLOODS catchment attributes", "kind": InputKind.STATIC_CATCHMENT.value, "status": "available",
         "coverage": "155 catchments, 24 selected attributes", "as_of": None, "note": "Static; socio-economic attributes dated 1990-2015 excluded."},
        {"name": "Station metadata", "kind": InputKind.STATION_METADATA.value, "status": "available", "coverage": "155 gauges",
         "as_of": None, "note": "Warning and danger levels are single published values; the dates they took effect are not yet known."},
        {"name": "CWC river-level observations", "kind": InputKind.OBSERVED_LEVEL.value, "status": "validated" if obs["available"] else "not_received",
         "coverage": "requested: daily, 1991-01-01 to 2020-12-31, 155 gauges", "as_of": obs.get("validated_at"),
         "note": obs["reason"] or "Validated delivery in data/cwc/validated/. Validation alone does not make any model trainable; "
                                   "see training readiness."},
        {"name": "Hourly river levels and sub-daily rainfall", "kind": InputKind.OBSERVED_LEVEL.value, "status": "out_of_scope",
         "coverage": "-", "as_of": None, "note": "Needed only for 6/12-hour horizons, which are not in scope; hourly monsoon levels are asked for separately."},
    ]


def readiness() -> dict:
    """The two states, kept apart: A. observation availability; B. training readiness per task and horizon; plus the
    model registry (a model is shown as trained or validated only if its file exists and its card says so)."""
    obs = observations.status()
    tr = observations.training_readiness()
    order = [f"{t}_{h}h" for t in ("occurrence", "level") for h in HORIZONS_H]
    return {"observation_availability": {"available": obs["available"], "reason": obs["reason"], "validated_at": obs.get("validated_at"),
                                         "meaning": "Whether a real CWC delivery passed validation and its files still match their hashes. Says nothing about whether a model can be trained."},
            "training_readiness": [tr[k] for k in order],
            "training_approved": False,
            "models": registry.all_models(),
            "note": "Training readiness is assessed per task and horizon from validated observations and documented minimums "
                    "(docs/forecast/TRAINING_READINESS.md). Code never approves training; the team reviews the counts.",
            "live_data": False}


def cwc_coverage(obs: dict) -> dict:
    """Gauge coverage of the validated CWC delivery (none if no delivery is available)."""
    if not obs.get("available"):
        return {"available": False, "gauges_total": 155, "gauges_with_observations": 0, "unavailable_gauges": None}
    st = obs.get("stats", {})
    missing = st.get("gauges_missing_from_delivery") or []
    return {"available": True, "gauges_total": 155, "gauges_with_observations": st.get("stations"), "unavailable_gauges": missing,
            "unavailable_reason": "Classified basins (Ganga, Brahmaputra, Meghna/Barak) are not released on the National Water Data Portal",
            "primary_stream": "Manual", "separate_stream": "Telemetry (validated, never used for labels or targets)"}


def meta() -> dict:
    art = _artifacts(); obs = observations.status()
    models = registry.all_models()
    rd = readiness()
    reasons = []
    if not obs["available"]:
        reasons.append({"code": "observations_unavailable", "message": obs["reason"]})
    if obs["available"]:
        blocked = [t["title"] for t in rd["training_readiness"] if t["status"] != "requirements_met_pending_review"]
        reasons.append({"code": "training_not_approved", "message": ("For the tasks that are not trained: " if any(m["trained"] for m in models) else "")
                        + "Observations are validated, but training is not approved. "
                        + (f"Data requirements not met for: {', '.join(blocked)}. " if blocked else "")
                        + "Every task needs a team review of its class counts and coverage before training."})
    if not any(m["trained"] for m in models):
        reasons.append({"code": "model_not_trained", "message": "No forecasting model has been trained. A task may be trained only after its "
                        "readiness entry meets the documented requirements and the team approves it."})
    return {
        "title": "Flood Forecasting Research",
        "status": ("24-hour river-level model trained (experimental). Other models are not trained." if any(m["trained"] for m in models) else
                   "Not trained — training not approved." if obs["available"] else "Not trained — river-level data required."),
        "tasks": [{"task": k, **v, "horizons_h": list(HORIZONS_H)} for k, v in registry.TASKS.items()],
        "horizons_h": list(HORIZONS_H),
        "models": models,
        "observations": obs,
        "observation_availability": rd["observation_availability"],
        "training_readiness": rd["training_readiness"],
        "training_approved": False,
        "cwc_coverage": cwc_coverage(obs),
        "datasets": datasets(),
        "data_as_of": {"artifacts_built_at": art["manifest"]["built_at"], "iped_last_day": art["iped_coverage"]["last_day"],
                       "indofloods_last_event": "2020-09-28", "observations_validated_at": obs.get("validated_at")},
        "unavailable_reasons": reasons,
        "definitions": {
            "issue_time": f"{ISSUE_TIME_OF_DAY_IST.strftime('%H:%M')} IST on the issue date D; requests must give exactly this time with a UTC offset (422 otherwise)",
            "issue_time_status": ISSUE_TIME_STATUS,
            "regression_target": "The river level at the next scheduled 08:00 IST Manual reading, 24 h or 48 h after issue (same gauge, same "
                                 "stream, exact calendar-date join). Not the maximum level during the 24 or 48 hours.",
            "occurrence_target": "Positive: a valid observed Manual reading at or above the warning level in (t, t + H]. Negative: every hour of "
                                 "every touched day observed, clean, same datum, and below warning. Otherwise unknown. Discrete hourly "
                                 "readings only: a crossing between readings cannot be seen.",
            "streams": "Manual is the primary stream. Telemetry is kept separately and never mixed into a pair or a label window.",
            "quality_policy": "good: primary features and targets; estimated: separate analysis, flagged; suspect and missing: excluded, never interpolated",
            "label_rule": "positive / negative / unknown per backend/forecast/labels.py; unknown is never negative",
            "rainfall_window": f"IPED days up to D-{RAIN_LAG_DAYS} only (conservative: an IPED day may run to 08:30 IST the next day, after the 08:00 issue time)",
            "splits": {"train": TRAIN_YEARS, "validation": VALIDATION_YEARS, "test": TEST_YEARS, "gap_days": SPLIT_GAP_DAYS,
                       "test_rule": "The 2016-2020 block is used once per model version, never for model selection."},
        },
        "event_frequency_label": EVENT_FREQUENCY_LABEL,
        "limitations": [
            *(["The 24-hour river-level model is experimental. It is about 5% more accurate than assuming no change, and no more accurate near the warning level."]
              if any(m["trained"] for m in models) else
              ["No model is trained. A task may be trained only after its readiness entry meets the documented requirements and the team approves it."]),
            "18 of the 155 INDOFLOODS gauges (classified Ganga, Brahmaputra and Meghna basins) have no CWC data on the National Water Data Portal.",
            "TerraSense does not provide operational flood warnings or validated real-time forecasts.",
            "Only 24 and 48-hour horizons are in scope; 6 and 12 hours would need hourly levels and sub-daily rainfall.",
            "Open-Meteo weather is not an input to any model; no compatibility study with IPED has been done.",
            "The V2 historical event estimator is a separate, unchanged model and does not forecast.",
            "Historical event frequency counts recorded floods only; gaps in a gauge's record make it an undercount.",
        ],
        "live_data": False,
    }


def baseline(gauge_id: str) -> dict:
    st = station(gauge_id)
    ef = _artifacts()["event_frequency"]
    rows = ef[ef["gauge_id"] == gauge_id].sort_values("month")
    return {"gauge_id": gauge_id, "station_name": st["station_name"], "label": EVENT_FREQUENCY_LABEL,
            "definition": "For each calendar month: the share of record years in which at least one INDOFLOODS flood started in that month, "
                          "and the number of recorded floods per record year. Record years come from the gauge's record span.",
            "record_span": [st["record_start"], st["record_end"]],
            "months": [{k: _v(v) for k, v in r.items() if k != "gauge_id"} for r in rows.to_dict("records")],
            "caveats": ["Not a trained classifier and not a probability of future flooding.",
                        "Undercounts where the gauge record has gaps, because unobserved days cannot show a flood.",
                        "Descriptive over the full record; when used as a model baseline it is refitted on 1991-2010 only."],
            "kind": "historical_event"}


@single_flight(maxsize=32)
def _iped_for(gauge_id: str) -> pd.DataFrame:
    return load_iped(IPED_PATH, gauges=[gauge_id])


def parse_issue(issue) -> tuple[date, datetime]:
    """Validate the issue time (backend/forecast/issue_time.py): exactly 08:00 IST with an offset. Returns (IST date, IST time)."""
    try:
        local = issue_time.validate(issue)
    except issue_time.IssueTimeError as e:
        raise InputError(str(e), "invalid_issue_time")
    d = local.date()
    if d.year < 1965 or d > datetime.now(IST).date():
        raise InputError("Issue dates must lie between 1965 and today; only historical replay is supported.")
    return d, local


def inputs(gauge_id: str, issue_time) -> dict:
    st = station(gauge_id)
    art = _artifacts(); built = art["manifest"]["built_at"]; cov = art["iped_coverage"]
    d, t = parse_issue(issue_time)
    recs: list[InputRecord] = []
    warnings: list[str] = []
    ok, why = iped_available()
    rain_names = [f.name for f in FD.FEATURES if f.group in ("rainfall", "rainfall_quality")]
    if ok:
        f = rainfall_features(_iped_for(gauge_id), pd.DataFrame({"gauge_id": [gauge_id], "issue_date": [pd.Timestamp(d)]})).iloc[0]
        last_day = (pd.Timestamp(d) - pd.Timedelta(days=RAIN_LAG_DAYS)).date()
        outside = not (cov["first_day"] <= str(last_day) <= cov["last_day"])
        if outside:
            warnings.append(f"IPED covers {cov['first_day']} to {cov['last_day']}; this issue date has no IPED rainfall.")
        for n in rain_names:
            fd = FD.BY_NAME[n]
            w = []
            if f.get(n) is None or (isinstance(f.get(n), float) and not math.isfinite(f.get(n))):
                w.append("missing: IPED has no value for at least one day in the window" if not outside else "missing: outside IPED coverage")
            recs.append(InputRecord(n, _v(f.get(n)), fd.unit, InputKind.HISTORICAL_RAINFALL_IPED.value, fd.source,
                                    observed_at=str(last_day), retrieved_at=built, window=fd.time_definition, warnings=w))
    else:
        warnings.append(why)
        for n in rain_names:
            fd = FD.BY_NAME[n]
            recs.append(InputRecord(n, None, fd.unit, InputKind.HISTORICAL_RAINFALL_IPED.value, fd.source, None, None, fd.time_definition, [f"unavailable: {why}"]))
    cal = calendar_features(pd.Series([pd.Timestamp(d)])).iloc[0]
    for f in FD.CALENDAR:
        recs.append(InputRecord(f.name, _v(cal[f.name]), f.unit, InputKind.CALENDAR.value, "issue time", str(d), None, f.time_definition,
                                ["analysis only: not a default model input"] if f.status == "analysis_only" else []))
    s = art["static"].loc[gauge_id]
    for f in FD.STATIC:
        recs.append(InputRecord(f.name, _v(s[f.name]), f.unit, InputKind.STATIC_CATCHMENT.value, f.source, None, built, None, []))
    so = art["station"].loc[gauge_id]
    for f in FD.STATION:
        w = ["context only: not a stand-alone model input"] if f.name in ("warning_level_m", "danger_level_m") else []
        recs.append(InputRecord(f.name, _v(so[f.name]), f.unit, InputKind.STATION_METADATA.value, f.source, None, built, None, w))
    obs = observations.status()
    lf = None
    if obs["available"]:
        try:      # observed inputs at the issue time: Manual readings at or before t only (pipeline/levels.py)
            lf = level_model.issue_level_row(gauge_id, d)            # the model's own definition: the exact 08:00 reading, no fallback
            if observations.datum_unresolved(gauge_id):
                lf["level_minus_warning_m"] = None
                warnings.append("Datum unresolved for this gauge (CWC levels and the warning level use different references): "
                                "level relative to the warning level is not shown and no warning-threshold labels are made.")
        except Exception as ex:                                   # never invent: report why the inputs are missing
            warnings.append(f"River-level inputs could not be computed: {ex}")
    for n in LEVEL_COLUMNS:
        fd = FD.BY_NAME[n]
        if lf is not None:
            v = lf.get(n)
            missing = v is None or (isinstance(v, float) and not math.isfinite(v))
            recs.append(InputRecord(n, None if missing else _v(v), fd.unit, InputKind.OBSERVED_LEVEL.value, "CWC NWDP Manual stream (validated)",
                                    observed_at=lf.get("level_obs_time"), retrieved_at=obs.get("validated_at"), window=fd.time_definition,
                                    warnings=["missing: no eligible reading at exactly 08:00 IST" if missing else ""][:1 if missing else 0]))
        else:
            recs.append(InputRecord(n, None, fd.unit, InputKind.OBSERVED_LEVEL.value, fd.source, None, None, fd.time_definition,
                                    [f"unavailable: {obs['reason']}" if not obs["available"] else "unavailable"]))
    if not obs["available"]:
        warnings.append("River-level inputs are unavailable: no validated CWC observations.")
    if st["datum_suspect"]:
        warnings.append("Datum-suspect gauge: every recorded peak sits more than 2 m above the warning level; excluded from primary training and reported separately.")
    if st["is_regulated"]:
        warnings.append(f"Regulated station ({st['station_type']}): levels follow releases; reported as a separate group.")
    return {"gauge_id": gauge_id, "station_name": st["station_name"], "issue_date": str(d), "issue_time": t.isoformat(),
            "inputs": [r.to_dict() for r in recs], "warnings": warnings, "live_data": False}


def predict_level(gauge_id: str, issue, horizon_h: int) -> tuple[dict, int]:
    """(body, HTTP status). 200 with a prediction, or 422 with the reason and prediction null. Historical replay only."""
    st = station(gauge_id)
    d, t = parse_issue(issue)
    model = registry.model_status("level", horizon_h)
    base = {"task": "level", "horizon_h": horizon_h, "gauge_id": gauge_id, "station_name": st["station_name"], "issue_time": t.isoformat(), "model": model, "live_data": False}
    warnings = []
    if st["is_regulated"]:
        warnings.append("Regulated station: levels follow releases. In the 2016-2020 test the model was no better than assuming no change at reservoirs.")
    if st["datum_suspect"]:
        warnings.append("Datum-suspect gauge: excluded from fitting. Treat this result with extra caution.")
    try:
        p = level_model.predict(gauge_id, d, horizon_h)
    except level_model.Unavailable as e:
        return {**base, "prediction": None, "code": e.code, "detail": str(e), "warnings": warnings}, 422
    if p["in_sample"]:
        warnings.append("This date lies in the years the model was fitted on, so the match with the recorded level is not evidence of skill.")
    return {**base, **p, "warnings": warnings}, 200


def prediction_unavailable(task: str, gauge_id: str, issue, horizon_h: int) -> dict:
    """The only answer either prediction endpoint can give in Phase 2: why there is no prediction, and what exists."""
    station(gauge_id)
    d, t = parse_issue(issue)
    obs = observations.status()
    model = registry.model_status(task, horizon_h)
    code = "observations_unavailable" if not obs["available"] else "model_not_trained"
    detail = ("No prediction: river-level observations are unavailable, so this model cannot be trained or run. "
              if code == "observations_unavailable" else "No prediction: the model has not been trained and validated. ") + \
             "TerraSense does not invent predictions."
    inp = inputs(gauge_id, t)            # the same validated issue timestamp
    missing = [i["name"] for i in inp["inputs"] if i["value"] is None]
    base = ([{"name": "Historical event frequency (gauge x month)", "available": True, "label": EVENT_FREQUENCY_LABEL,
              "endpoint": f"/forecast/stations/{gauge_id}/baseline"},
             {"name": "Persistence (level above warning at t)", "available": False, "reason": obs["reason"] or "model inputs missing"}]
            if task == "occurrence" else
            [{"name": n, "available": False, "reason": obs["reason"] or "no observed levels"} for n in
             ("Persistence: future level = current observed level", "Linear trend (last 24 h)", "Gauge x month climatology")])
    return {"detail": detail, "code": code, "task": task, "horizon_h": horizon_h, "gauge_id": gauge_id, "issue_time": t.isoformat(),
            "prediction": None, "model": model, "inputs": inp["inputs"], "missing_inputs": missing, "warnings": inp["warnings"],
            "baselines": base, "live_data": False}
