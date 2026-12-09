"""Access to validated CWC river-level readings. The only door through which a level reaches a feature or the API.

Readings are served only if data/cwc/validated/VALIDATION_REPORT.json says the delivery passed and every validated file
still has the hash recorded at validation time. Otherwise ObservationsUnavailable explains why. Nothing is invented.

status() answers ONE question: are validated, hash-intact, real observations available (state A)? Whether they support
training a particular task and horizon (state B) is training_readiness(), backed by backend/forecast/readiness.py.
Validated observations never imply that a model can be trained.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
from functools import lru_cache

import pandas as pd

from . import readiness
from .cache import single_flight
from .config import CWC_VALIDATED, HORIZONS_H


class ObservationsUnavailable(Exception):
    code = "observations_unavailable"


@lru_cache(maxsize=64)
def _sha_of(path: str, size: int, mtime_ns: int) -> str:
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()


def _sha(p: pathlib.Path) -> str:
    """SHA-256, recomputed only when the file's size or modification time changes (status() runs on every request)."""
    st = p.stat()
    return _sha_of(str(p), st.st_size, st.st_mtime_ns)


def status(validated: pathlib.Path = CWC_VALIDATED, allow_test_fixture: bool = False) -> dict:
    rep = validated / "VALIDATION_REPORT.json"
    if not rep.exists():
        return {"available": False, "reason": "No CWC river-level delivery has been received and validated. The team is requesting "
                "daily water levels for the 155 gauges, 1991-2020, through the project guide (docs/forecast/CWC_DATA_REQUEST.md).",
                "validated_at": None}
    r = json.loads(rep.read_text(encoding="utf-8"))
    if r.get("test_fixture") and not allow_test_fixture:
        return {"available": False, "reason": "The validated folder holds a test fixture, not CWC observations; it is never served.",
                "validated_at": r.get("validated_at")}
    if not r.get("passed"):
        return {"available": False, "reason": "The latest CWC delivery did not pass validation.", "validated_at": r.get("validated_at")}
    for fname, h in r.get("files", {}).items():
        p = validated / fname
        if "validated_sha256" in h and (not p.exists() or _sha(p) != h["validated_sha256"]):
            return {"available": False, "reason": f"Validated file {fname} changed after validation; validate the delivery again.",
                    "validated_at": r.get("validated_at")}
    if not ({"gauge_day_eligibility.csv", "gauge_day_eligibility.parquet"} & set(r.get("files", {}))):
        return {"available": False, "reason": "The validated delivery has no gauge-day eligibility table; validate it again with the "
                "current validator.", "validated_at": r.get("validated_at")}
    stats = {k: v for k, v in r.get("stats", {}).items() if k != "training_readiness"}
    return {"available": True, "reason": None, "validated_at": r.get("validated_at"),
            "meaning": "The delivery passed structural and data-quality validation and its files match their hashes. "
                       "This does not mean any model can be trained; see training readiness.",
            "eligibility": stats.get("eligibility"), "stats": stats, "source": stats.get("delivery", {})}


def training_readiness(validated: pathlib.Path = CWC_VALIDATED, allow_test_fixture: bool = False) -> dict:
    """State B, per task and horizon. Only read from a report whose delivery is available (state A); otherwise every
    task is 'no_observations'. A report from an older validator without per-task readiness counts as not assessed."""
    s = status(validated, allow_test_fixture)
    if not s["available"]:
        return readiness.unavailable(s["reason"])
    r = json.loads((validated / "VALIDATION_REPORT.json").read_text(encoding="utf-8"))
    tr = r.get("training_readiness")
    if not tr or set(tr) != {f"{t}_{h}h" for t in readiness.TASKS for h in HORIZONS_H}:
        return readiness.unavailable("The validated delivery has not been assessed for task-specific training readiness; "
                                     "validate it again with the current validator.")
    if r.get("test_fixture"):
        for v in tr.values():                                  # belt and braces: a fixture never qualifies
            v["status"], v["status_text"] = "blocked", readiness.STATUS_TEXT["blocked"]
            if "Test fixture: never real training data" not in v["blockers"]:
                v["blockers"].insert(0, "Test fixture: never real training data")
    for v in tr.values():
        v["training_approved"] = False
    return tr


def _table(validated: pathlib.Path, name: str, **kw) -> pd.DataFrame | None:
    """A validated table, published as CSV or (for large deliveries) Parquet under the same stem."""
    p = pathlib.Path(validated) / name
    if p.exists():
        return pd.read_csv(p, dtype={"gauge_id": str, "date": str, "obs_date": str}, **kw)
    q = p.with_suffix(".parquet")
    if q.exists():
        df = pd.read_parquet(q, **kw)
        df["gauge_id"] = df["gauge_id"].astype(str)
        return df
    return None


_IST_STAMP = r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\+05:30$"


def parse_obs_time(s: pd.Series) -> pd.Series:
    """UTC timestamps from ISO 8601 strings. When every value has the delivery's fixed form
    'YYYY-MM-DDTHH:MM:SS+05:30', parse that exact form (about 14x faster; the same instants and dtype as the general
    ISO 8601 parser, checked by a unit test); anything else uses the general parser."""
    if len(s) and s.astype(str).str.fullmatch(_IST_STAMP).all():
        naive = pd.to_datetime(s.astype(str).str.slice(0, 19), format="%Y-%m-%dT%H:%M:%S")
        return (naive - pd.Timedelta(hours=5, minutes=30)).dt.tz_localize("UTC")
    return pd.to_datetime(s, utc=True, format="ISO8601")


@single_flight(maxsize=2)
def _load(validated: str) -> pd.DataFrame:
    """The exact-08:00 Manual readings, loaded once per process and shared by every endpoint (single-flight cache)."""
    v = pathlib.Path(validated)
    ob = _table(v, "observations.csv")
    ob["obs_time"] = parse_obs_time(ob["obs_time"])
    ob["level_m"] = pd.to_numeric(ob["level_m"], errors="coerce")
    return ob


def readings_for_labels(validated: pathlib.Path = CWC_VALIDATED, allow_test_fixture: bool = False) -> pd.DataFrame:
    """Every validated reading (daily and, if delivered, hourly): the frame the eligibility table and readiness counts
    were built from, and the one label and target code must use."""
    s = status(validated, allow_test_fixture)
    if not s["available"]:
        raise ObservationsUnavailable(s["reason"])
    frames = [t for t in (_table(validated, f) for f in ("observations.csv", "hourly_observations.csv")) if t is not None]
    return pd.concat(frames, ignore_index=True)


def readings(gauge_id: str, validated: pathlib.Path = CWC_VALIDATED, allow_test_fixture: bool = False) -> pd.DataFrame:
    s = status(validated, allow_test_fixture)
    if not s["available"]:
        raise ObservationsUnavailable(s["reason"])
    return _load(str(validated)).query("gauge_id == @gauge_id")


def thresholds(validated: pathlib.Path = CWC_VALIDATED, allow_test_fixture: bool = False) -> pd.DataFrame | None:
    return _table(validated, "thresholds.csv") if status(validated, allow_test_fixture)["available"] else None


def datum_unresolved(gauge_id: str, validated: pathlib.Path = CWC_VALIDATED) -> bool:
    """True if the validated stations.csv declares this gauge's datum UNRESOLVED (e.g. gauge 679)."""
    st = _table(validated, "stations.csv") if status(validated)["available"] else None
    if st is None or "datum_changes" not in st:
        return False
    r = st[st["gauge_id"].astype(str) == str(gauge_id)]
    return bool(len(r)) and str(r["datum_changes"].iloc[0]).strip().upper().startswith("UNRESOLVED")


def eligibility(validated: pathlib.Path = CWC_VALIDATED, allow_test_fixture: bool = False) -> pd.DataFrame:
    """The gauge-day eligibility table (backend/forecast/cwc/eligibility.py). The only source of label eligibility."""
    s = status(validated, allow_test_fixture)
    if not s["available"]:
        raise ObservationsUnavailable(s["reason"])
    e = _table(validated, "gauge_day_eligibility.csv")
    for c in ("eligible_negative", "eligible_positive_evidence"):
        e[c] = e[c].astype(str).str.lower() == "true"
    return e
