"""Historical research service (Stage 6). Pure logic, no web framework, so it is unit-testable.

Rules (see stage6/station_eligibility_rules.md):
  * Historical severe-flood rate = severe / included events with a published danger level at the station group,
    over the whole published record. Fewer than 3 such events -> national prior, labelled as a national average.
    Reservoir stations: no rate (operating levels are not flood levels). No published danger level: no rate and no
    substitution (severity is undefined at that gauge).
  * Experimental probability: only for an individual recorded event, only when every eligibility condition holds.
    Eligibility is decided here (server side); the frontend only displays what this returns.
  * Missing values are returned as null with a reason; they are never replaced by zero or by another value.
"""
from __future__ import annotations

import json
import math
import os
import pathlib
import re
import threading
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

HERE = pathlib.Path(__file__).resolve().parent
DEFAULT_DATA_DIR = HERE / "data"
DEFAULT_CONFIG = HERE / "research_presentation_v1.2.json"   # Stage 8: v1.2 ("prototype" -> "platform" in the disclaimer only); v1.1 kept unchanged
RAIN = [f"T{k}d" for k in range(1, 11)]
FEATURES = RAIN + ["month_sin", "month_cos", "rain_zero_T1d", "hist_median_ex", "hist_n_prior", "hist_severe_rate"]
GAUGE_RE = re.compile(r"^\d{1,5}$")
EVENT_RE = re.compile(r"^\d{1,5}-\d{1,4}$")


class NotFound(Exception):
    pass


class InvalidId(Exception):
    pass


def _num(x) -> Optional[float]:
    """float or None for missing; never turns missing into 0."""
    if x is None:
        return None
    try:
        f = float(x)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(f) else f


def _s(x) -> Optional[str]:
    """str or None for missing text (pandas reads 'n/a' and blanks as NaN, which is not valid JSON)."""
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return None
    return str(x)


def V(value, kind: str, source: str, note: Optional[str] = None, unit: Optional[str] = None) -> Dict[str, Any]:
    """A displayed value with its provenance. kind: observed | derived | model_input | model_estimate | metadata | unavailable | not_applicable."""
    out = {"value": value, "kind": kind if value is not None or kind in ("unavailable", "not_applicable") else "unavailable", "source": source}
    if unit:
        out["unit"] = unit
    if note:
        out["note"] = note
    return out


@dataclass
class ResearchStore:
    data_dir: pathlib.Path = DEFAULT_DATA_DIR
    config_path: pathlib.Path = DEFAULT_CONFIG
    model_path: Optional[pathlib.Path] = None
    stations: pd.DataFrame = field(init=False)
    events: pd.DataFrame = field(init=False)
    config: Dict[str, Any] = field(init=False)
    manifest: Dict[str, Any] = field(init=False)
    model: Any = field(init=False, default=None)
    model_error: Optional[str] = field(init=False, default=None)

    def __post_init__(self):
        self.data_dir = pathlib.Path(self.data_dir)
        self.config = json.loads(pathlib.Path(self.config_path).read_text())
        self.manifest = json.loads((self.data_dir / "manifest.json").read_text())
        self.stations = pd.read_csv(self.data_dir / "stations.csv", dtype={"gauge_id": str, "station_group": str})
        self.events = pd.read_csv(self.data_dir / "events.csv", dtype={"gauge_id": str, "station_group": str, "event_id": str})
        self.events["excluded"] = self.events.excluded.astype(bool)
        self.min_n = int(self.config["eligibility"]["min_earlier_events"])
        self._load_model(self.model_path or self.data_dir / "model" / "lr_setC_frozen.joblib")

    # ------------------------------------------------------------------ model
    def _load_model(self, path: pathlib.Path):
        try:
            import joblib
            self.model = joblib.load(path)
            lr = self.model.named_steps["model"]
            sc = self.model.named_steps["prep"].named_transformers_["num"].named_steps["standardscaler"]
            self._b0, self._b, self._mu, self._sd = float(lr.intercept_[0]), lr.coef_[0], sc.mean_, sc.scale_
            if len(self._b) != len(FEATURES):
                raise ValueError("model feature count does not match the frozen feature list")
            self.model_error = None
        except Exception as e:  # model file missing or unreadable -> probabilities unavailable, never invented
            self.model, self.model_error = None, f"{type(e).__name__}: {e}"

    def _explain(self, x: np.ndarray) -> Dict[str, float]:
        """Exact grouped log-odds decomposition relative to the training-mean event.
        Rain is re-expressed per day: sum_k b_k (T_k - mu_k) = sum_i w_i (e_i - mean e_i), w_i = sum_{k>=i} b_k."""
        bn = self._b / self._sd
        dev = x - self._mu
        idx = {f: i for i, f in enumerate(FEATURES)}
        rain_dev = dev[:10]
        e_dev = np.concatenate([[rain_dev[0]], np.diff(rain_dev)])         # daily increments minus their means
        w = np.array([bn[i:10].sum() for i in range(10)])
        day1 = float(w[0] * e_dev[0] + bn[idx["rain_zero_T1d"]] * dev[idx["rain_zero_T1d"]])
        earlier = float((w[1:] * e_dev[1:]).sum())
        season = float(bn[idx["month_sin"]] * dev[idx["month_sin"]] + bn[idx["month_cos"]] * dev[idx["month_cos"]])
        hist = float(sum(bn[idx[f]] * dev[idx[f]] for f in ("hist_severe_rate", "hist_median_ex", "hist_n_prior")))
        return {"baseline_logodds": self._b0, "rain_day1": day1, "rain_earlier": earlier, "season": season, "history": hist}

    # ------------------------------------------------------------------ helpers
    def _station_row(self, gauge_id: str) -> pd.Series:
        if not isinstance(gauge_id, str) or not GAUGE_RE.match(gauge_id):
            raise InvalidId(f"Station identifier '{gauge_id}' is not valid (expected a numeric INDOFLOODS gauge id).")
        r = self.stations[self.stations.gauge_id == gauge_id]
        if r.empty:
            raise NotFound(f"Station '{gauge_id}' is not in the station metadata.")
        return r.iloc[0]

    def national_prior(self) -> Dict[str, Any]:
        inc = self.events[~self.events.excluded & self.events.severe.notna()]
        n, k = int(len(inc)), int(inc.severe.sum())
        return {"rate": k / n if n else None, "severe_events": k, "events": n, "stations": int(inc.station_group.nunique()),
                "period": [inc.start_date.min(), inc.end_date.max()] if n else None,
                "source": "INDOFLOODS recorded events (all stations), data-quality classification v4"}

    def _history(self, st: pd.Series) -> Dict[str, Any]:
        ev = self.events[self.events.station_group == st.station_group]
        recorded = int(len(ev)); excluded = ev[ev.excluded]
        no_danger = ev[~ev.excluded & ev.severe.isna()]
        inc = ev[~ev.excluded & ev.severe.notna()]
        n, k = int(len(inc)), int(inc.severe.sum()) if len(inc) else 0
        base = {"recorded_events": recorded, "included_events": n, "severe_events": k if n else None,
                "excluded_events": int(len(excluded)),
                "excluded_by_reason": excluded.classification_text.value_counts().to_dict(),
                "events_without_danger_level": int(len(no_danger)),
                "period": [inc.start_date.min(), inc.end_date.max()] if n else None,
                "shares_record_with": None if st.station_group == st.gauge_id else st.station_group}
        stype = st.station_type
        if stype == "reservoir":
            base.update(rate=V(None, "not_applicable", "station_metadata_v2", self.config["station_type_text"]["reservoir"]), basis="not_applicable", is_national_average=False)
        elif recorded > 0 and n == 0 and len(no_danger) > 0:
            base.update(rate=V(None, "unavailable", "INDOFLOODS metadata", "No danger level is published for this gauge, so a severe flood cannot be identified here. No national average is substituted."),
                        basis="unavailable_no_danger_level", is_national_average=False)
        elif n >= self.min_n:
            base.update(rate=V(k / n, "derived", "INDOFLOODS recorded events at this station, classification v4", f"{k} of {n} included events reached the danger level"),
                        basis="station", is_national_average=False)
        else:
            npr = self.national_prior()
            why = "no recorded events at this station" if recorded == 0 else f"only {n} included event{'s' if n != 1 else ''} with a danger level at this station (fewer than {self.min_n})"
            base.update(rate=V(npr["rate"], "derived", npr["source"], f"National average used because there are {why}. {npr['severe_events']} of {npr['events']} included events at {npr['stations']} stations reached the danger level."),
                        basis="national_average", is_national_average=True)
        return base

    def eligibility(self, e: pd.Series, st: pd.Series) -> Dict[str, Any]:
        reasons = []
        if st.station_type != "river":
            reasons.append(f"Station type is '{st.station_type}'. The experimental model is shown only for river stations.")
        if bool(e.excluded):
            reasons.append(f"Event excluded by the data-quality review: {e.classification_text}.")
        if _num(e.danger_level_m) is None:
            reasons.append("No published danger level, so the event cannot be labelled severe or not.")
        n_prior = _num(e.hist_n_prior_severe)
        if n_prior is None or n_prior < self.min_n:
            reasons.append(f"Fewer than {self.min_n} earlier completed events with a danger level at this station when the event began"
                           + ("" if n_prior is None else f" ({int(n_prior)})") + ".")
        missing = [f for f in FEATURES if _num(e.get(f)) is None]
        if missing:
            reasons.append("Required model inputs are unavailable: " + ", ".join(missing) + ".")
        if self.model is None:
            reasons.append("The frozen model could not be loaded on the server; no probability is produced.")
        return {"eligible": not reasons, "reasons": reasons}

    def _period(self, code: str) -> Dict[str, Any]:
        """Which part of the model's data an event belongs to, with the prominent statement (Stage 6 final review, Decision 4)."""
        ps = self.config["model_text"]["period_statements"]
        sample = "held_out" if code == "test_2016_2020" else ("not_in_model_data" if code == "not_in_model_data" else "in_sample")
        return {"code": code, "text": self.config["model_text"]["periods"].get(code, ""), "sample": sample, "statement": ps[sample]}

    # ------------------------------------------------------------------ public
    @staticmethod
    def _public(d):
        """Copy of a manifest section without build-machine file paths (Stage 8, F-20): 'source' keeps only the file name."""
        if isinstance(d, dict):
            return {k: (pathlib.PurePath(v).name if k == "source" and isinstance(v, str) and "/" in v else ResearchStore._public(v)) for k, v in d.items()}
        if isinstance(d, list):
            return [ResearchStore._public(x) for x in d]
        return d

    def eligibility_map(self) -> Dict[str, bool]:
        """event_id -> eligible, decided by eligibility() for every event (computed once; data and rules are immutable)."""
        if getattr(self, "_elig", None) is None:
            st = self.stations.set_index("gauge_id")
            self._elig = {e.event_id: self.eligibility(e, st.loc[e.gauge_id]) ["eligible"] for _, e in self.events.iterrows()}
        return self._elig

    def meta(self) -> Dict[str, Any]:
        return {"config": self.config, "national_prior": self.national_prior(), "model_loaded": self.model is not None,
                "model_error": self.model_error, "model": self._public(self.manifest.get("model")), "data_files": self._public(self.manifest.get("files")),
                "dataset": self.manifest.get("dataset"), "station_type_counts": self.stations.station_type.value_counts().to_dict(),
                "events_recorded": int(len(self.events)), "events_excluded": int(self.events.excluded.sum()), "live_data": False}

    def station_list(self) -> List[Dict[str, Any]]:
        if getattr(self, "_station_list", None) is not None:
            return self._station_list
        cnt = self.events.groupby("gauge_id").size()
        elig = self.eligibility_map()
        n_elig = self.events.assign(_e=self.events.event_id.map(elig)).groupby("gauge_id")._e.sum()
        out = []
        for r in self.stations.sort_values(["state", "station_name"]).itertuples():
            h = self._history(self.stations[self.stations.gauge_id == r.gauge_id].iloc[0])   # same function as the station page
            out.append({"gauge_id": r.gauge_id, "station_name": _s(r.station_name), "river": _s(r.river), "state": _s(r.state), "station_type": r.station_type,
                        "recorded_events": int(cnt.get(r.gauge_id, 0)),
                        # Stage 8 explorer fields (additive): location, basin, the station page's own rate and basis, eligible-event count
                        "basin": _s(r.basin), "latitude": _num(r.latitude), "longitude": _num(r.longitude),
                        "historical_rate": h["rate"]["value"], "rate_basis": h["basis"], "included_events": h["included_events"],
                        "severe_events": h["severe_events"], "eligible_events": int(n_elig.get(r.gauge_id, 0))})
        self._station_list = out
        return out

    def station(self, gauge_id: str) -> Dict[str, Any]:
        st = self._station_row(gauge_id)
        ev = self.events[self.events.gauge_id == gauge_id].sort_values("start_date")
        hist = self._history(st)
        rows, n_elig = [], 0
        for e in ev.itertuples(index=False):
            s = pd.Series(e._asdict())
            el = self.eligibility(s, st)
            n_elig += el["eligible"]
            rows.append({"event_id": s.event_id, "start_date": s.start_date, "end_date": s.end_date, "peak_level_m": _num(s.peak_level_m),
                         "severe": None if _num(s.severe) is None else bool(s.severe), "excluded": bool(s.excluded),
                         "classification_text": _s(s.classification_text), "model_period": s.model_period, "probability_available": el["eligible"]})
        stype = st.station_type
        return {
            "station": {"gauge_id": st.gauge_id, "station_name": _s(st.station_name), "river": _s(st.river), "basin": _s(st.basin), "state": _s(st.state),
                        "latitude": _num(st.latitude), "longitude": _num(st.longitude),
                        "warning_level_m": V(_num(st.warning_m), "metadata", "CWC/INDOFLOODS gauge inventory", unit="m"),
                        "danger_level_m": V(_num(st.danger_m), "metadata", "CWC/INDOFLOODS gauge inventory", unit="m",
                                            note=None if _num(st.danger_m) is not None else "No danger level published"),
                        "record_start": _s(st.record_start), "record_end": _s(st.record_end)},
            "classification": {"station_type": stype, "type_text": self.config["station_type_text"][stype], "basis": _s(st.type_basis),
                               "justification": _s(st.type_justification), "sources": [s for s in (_s(st.type_sources) or "").split(" | ") if s],
                               "confidence": _s(st.type_confidence) or "not assessed", "metadata_version": "station_metadata_v2",
                               "unconfirmed": stype == "unknown", "previous_type": _s(st.station_type_v1)},
            "history": hist,
            "experimental_model": {"shown_for_station_type": stype == "river", "events_with_probability": int(n_elig),
                                   "note": None if stype == "river" else f"Not shown for {stype} stations."},
            "events": rows,
        }

    def event(self, event_id: str) -> Dict[str, Any]:
        if not isinstance(event_id, str) or not EVENT_RE.match(event_id):
            raise InvalidId(f"Event identifier '{event_id}' is not valid (expected '<gauge>-<n>').")
        r = self.events[self.events.event_id == event_id]
        if r.empty:
            raise NotFound(f"Event '{event_id}' is not in the INDOFLOODS record.")
        e = r.iloc[0]; st = self._station_row(e.gauge_id)
        el = self.eligibility(e, st)
        rc = self.config["rainfall"]
        rain = {}
        for k in ("T1d", "T3d", "T7d", "T10d"):
            v = _num(e.get(k))
            rain[k] = V(v, "model_input" if v is not None else "unavailable", rc["source"], None if v is not None else "Not available for this event (shown as missing, not zero).", unit="mm")
        danger = _num(e.danger_level_m); peak = _num(e.peak_level_m)
        hist_rate = _num(e.hist_severe_rate); n_prior = _num(e.hist_n_prior_severe)
        station_specific = n_prior is not None and n_prior >= self.min_n
        out = {
            "event_id": e.event_id, "gauge_id": e.gauge_id, "station_name": st.station_name, "station_type": st.station_type,
            "observed": {
                "start_date": V(e.start_date, "observed", "INDOFLOODS flood events"), "end_date": V(e.end_date, "observed", "INDOFLOODS flood events"),
                "duration_days": V(_num(e.duration_days), "observed", "INDOFLOODS flood events", unit="days"),
                "peak_level_m": V(peak, "observed", "INDOFLOODS flood events", unit="m"), "peak_date": V(e.peak_date if isinstance(e.peak_date, str) else None, "observed", "INDOFLOODS flood events"),
                "warning_level_m": V(_num(e.warning_level_m), "metadata", "INDOFLOODS metadata", unit="m"),
                "danger_level_m": V(danger, "metadata", "INDOFLOODS metadata", unit="m", note=None if danger is not None else "No danger level published"),
                "peak_discharge_cumec": V(_num(e.peak_discharge_cumec), "observed", "INDOFLOODS flood events", unit="m3/s",
                                          note=None if _num(e.peak_discharge_cumec) is not None else "Discharge not recorded for this event"),
                "reached_danger_level": V(None if _num(e.severe) is None else bool(e.severe), "derived", "peak level compared with danger level",
                                          note=None if _num(e.severe) is not None else "Cannot be determined without a danger level"),
                "published_flood_type": V(e.flood_type_published if isinstance(e.flood_type_published, str) else None, "observed", "INDOFLOODS flood events"),
            },
            "data_quality": {"classification": e.classification, "text": e.classification_text, "excluded": bool(e.excluded),
                             "version": "classification v4", "last_changed_in": e.last_changed_in},
            "model_period": self._period(e.model_period),
            "history_at_event": {
                "earlier_events_with_danger_level": V(None if n_prior is None else int(n_prior), "model_input", "Stage 3 leakage-safe history (events that ended before this event began)"),
                "rate": V(hist_rate, "model_input", "Stage 3 leakage-safe history",
                          "Station-specific rate" if station_specific else ("National average used by the model (fewer than 3 earlier events at the station)" if hist_rate is not None else "Not available")),
                "is_national_average": (not station_specific) if hist_rate is not None else None,
            },
            "rainfall": {"values": rain, "source": rc["source"], "availability": rc["availability"], "windows": rc["windows"], "timing_caveat": rc["timing_caveat"], "live": False},
            "experimental_model": {"eligible": el["eligible"], "reasons": el["reasons"], "label": self.config["labels"]["model_probability"]},
        }
        if el["eligible"]:
            x = np.array([float(e[f]) for f in FEATURES])
            p = float(self.model.predict_proba(pd.DataFrame([x], columns=FEATURES))[:, 1][0])
            ex = self._explain(x)
            assert abs(1 / (1 + math.exp(-(ex["baseline_logodds"] + ex["rain_day1"] + ex["rain_earlier"] + ex["season"] + ex["history"]))) - p) < 1e-9
            g = self.config["model_text"]["explanation_groups"]
            out["experimental_model"].update({
                "probability": V(p, "model_estimate", "frozen LR set C (" + self.manifest["files"]["model/lr_setC_frozen.joblib"]["sha256"][:12] + ")",
                                 "Experimental statistical estimate; not a warning or forecast."),
                "shown_alongside": {"historical_rate_at_event": hist_rate, "earlier_events": int(n_prior)},
                "explanation": [{"group": k, "label": g[k], "logodds_shift": ex[k]} for k in ("history", "rain_day1", "rain_earlier", "season")],
                "explanation_baseline_logodds": ex["baseline_logodds"], "explanation_note": self.config["model_text"]["explanation_note"],
                "association_note": self.config["model_text"]["association"], "conditional_note": self.config["model_text"]["conditional"],
            })
        return out


_store: Optional[ResearchStore] = None
_store_lock = threading.Lock()


def get_store() -> ResearchStore:
    """The shared research store, built once per process (single flight, 3 December 2026).

    The station page asks for /research/meta, /research/stations and /research/stations/{id} at once, and FastAPI runs
    them in parallel threads. Without a lock each first request built its own store (about 2.8 s each, over the 10 s
    proxy limit together). Now the first caller builds the store and warms the station list / eligibility map, and
    simultaneous callers wait for that one result. The store is published only after a successful build: if loading
    fails, the error reaches the caller as before and the next request tries again."""
    global _store
    if _store is None:
        with _store_lock:
            if _store is None:
                store = ResearchStore(pathlib.Path(os.environ.get("TERRASENSE_RESEARCH_DATA", DEFAULT_DATA_DIR)))
                store.station_list()   # Stage 8: warm the cached station list / eligibility map once at start-up
                _store = store
    return _store
