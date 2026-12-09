"""V2 exceedance regression: exact inference pipeline (Member 1 / Member 2 handover, phase_v2_train.py).

Target: Exceedance (m) = Peak Flood Level (m) - Warning Level (m). Model: XGBoost, temporal split A (train < 2010).
Preprocessing reproduces phase_v2_train.prepare_features() from its saved parameters (train medians, one-hot
categories, column order); the unit tests show it rebuilds the saved X matrices for all 4,538 events with zero
difference and reproduces the saved predictions exactly. Warning, Danger and Peak levels are never model inputs.

User-supplied inputs are never imputed: every rainfall window is required, and invalid values are rejected.
Training-time median imputation only ever applies to the station's own static attributes, exactly as in training.
"""
from __future__ import annotations

import datetime as dt
import json
import math
import pathlib
import re
from functools import lru_cache
from typing import Any, Dict, List, Optional

import joblib
import numpy as np
import pandas as pd

ART = pathlib.Path(__file__).resolve().parent / "artifacts"
RESEARCH_STATIONS = pathlib.Path(__file__).resolve().parents[1] / "research" / "data" / "stations.csv"
T_COLS = [f"T{i}d" for i in range(1, 11)]
SEASON = {12: "Winter", 1: "Winter", 2: "Winter", 3: "PreMonsoon", 4: "PreMonsoon", 5: "PreMonsoon",
          6: "Monsoon", 7: "Monsoon", 8: "Monsoon", 9: "Monsoon", 10: "PostMonsoon", 11: "PostMonsoon"}
SPLIT_LABEL = {"train": "Training event, before 2010 (in-sample: the model was fitted on it)",
               "val": "Validation event, 2010-2015 (used to choose between XGBoost and Random Forest)",
               "test": "Test event, 2016-2020 (held out from training and model selection)"}
TRAIN_YEARS = (1965, 2009)
MAX_RAIN_MM = 5000.0          # hard physical-plausibility limit for a cumulative 10-day total entered by hand
GAUGE_RE = re.compile(r"^\d{1,5}$")
EVENT_RE = re.compile(r"^(\d{1,5})-(\d{1,4})$")


class InputError(ValueError):
    """Invalid or incomplete input (HTTP 422)."""


class NotFound(KeyError):
    """Unknown gauge or event (HTTP 404)."""


class ModelUnavailable(RuntimeError):
    """Model or artifacts could not be loaded (HTTP 503)."""


def _short_gauge(full: str) -> str:
    return full.rsplit("-", 1)[-1]


def _short_event(full: str) -> str:
    m = re.match(r"INDOFLOODS-gauge-(\d+)-(\d+)$", full)
    return f"{m.group(1)}-{m.group(2)}" if m else full


def _s(x) -> Optional[str]:
    """Text field or None (never NaN in JSON)."""
    return None if x is None or (isinstance(x, float) and math.isnan(x)) else str(x)


def _f(x) -> Optional[float]:
    return None if x is None or (isinstance(x, float) and math.isnan(x)) else float(x)


class V2Model:
    def __init__(self, art: pathlib.Path = ART):
        try:
            self.model = joblib.load(art / "xgb_temporal.pkl")
            self.meta = json.loads((art / "v2_meta.json").read_text())
            self.cols: List[str] = json.loads((art / "feature_order.json").read_text())
            self.metrics = json.loads((art / "v2_metrics.json").read_text())
            self.manifest = json.loads((art / "MANIFEST.json").read_text())
            prof = pd.read_csv(art / "station_profiles.csv").copy()
            ev = pd.read_csv(art / "historical_events.csv")
        except Exception as e:                                    # pragma: no cover - exercised by the 503 test
            raise ModelUnavailable(f"V2 model artifacts could not be loaded: {type(e).__name__}: {e}") from e
        a = self.meta["split_a"]
        self.medians: Dict[str, float] = a["train_medians"]
        self.categories: Dict[str, List[str]] = a["ohe_categories"]
        names = list(self.model.get_booster().feature_names or [])
        if names != self.cols or len(self.cols) != 170:
            raise ModelUnavailable("Feature order of the saved model does not match feature_order.json.")
        prof = pd.concat([prof, prof["GaugeID"].map(_short_gauge).rename("gauge")], axis=1)
        self.profiles = prof.set_index("gauge").copy()
        try:
            rs = pd.read_csv(RESEARCH_STATIONS, dtype={"gauge_id": str}).set_index("gauge_id")["station_type"]
            self.profiles["station_type"] = rs.reindex(self.profiles.index).fillna("unknown")
        except Exception:
            self.profiles["station_type"] = "unknown"
        ev["gauge"] = ev["GaugeID"].map(_short_gauge)
        ev["event_id"] = ev["EventID"].map(_short_event)
        self.events = ev.set_index("event_id")
        self.train_max = {t: float(ev.loc[ev.split == "train", t].max()) for t in T_COLS}
        # datum-suspect events (Stage 1 audit rule): at a datum-caution gauge, or more than 20 m above the warning level
        caution = ev["gauge"].map(self.profiles["datum_caution"]).astype(bool)
        self.events["suspect"] = (caution | (ev["exceedance_m"] > 20)).values
        # constant baseline = median exceedance of the datum-consistent TRAINING events (no validation/test information)
        self.baseline_m = float(ev.loc[(ev.split == "train") & ~self.events["suspect"].values, "exceedance_m"].median())
        self._summary = None

    # ------------------------------------------------------------------ preprocessing (exact)
    def _row(self, gauge: str, date: dt.date, rain: Dict[str, float], flag_target_extreme: int) -> Dict[str, Any]:
        p = self.profiles.loc[gauge]
        start = dt.date.fromisoformat(p["gauge_start_date"])
        age = (date - start).days
        r = {c: p[c] for c in self.medians if c in p.index}                       # static numeric attributes
        r.update({c: p[c] for c in self.categories if c in p.index})              # static categoricals
        r.update({t: float(rain[t]) for t in T_COLS})
        r.update({
            "flood_month": date.month, "flood_year": date.year, "flood_season": SEASON[date.month],
            "gauge_data_age_days": age, "flag_age_negative": float(age < 0),
            "flag_precip_zero_T1d": float(rain["T1d"] == 0.0), "flag_precip_extreme_T10d": float(rain["T10d"] > 2000.0),
            "flag_precip_non_monotonic": float(any(rain[f"T{i + 1}d"] < rain[f"T{i}d"] - 0.01 for i in range(1, 10))),
            "flag_target_extreme": float(flag_target_extreme),
        })
        return r

    def transform(self, rows: List[Dict[str, Any]]) -> pd.DataFrame:
        """phase_v2_train.prepare_features(): train-median imputation, one-hot with train categories
        (unknown or missing -> all zeros), exact column order."""
        d = pd.DataFrame(rows)
        out = {}
        for c in self.cols:
            if c in self.medians:
                v = pd.to_numeric(d[c], errors="coerce").astype(float)
                out[c] = v.fillna(self.medians[c])
        for src, levels in self.categories.items():
            v = d[src].where(d[src].notna(), "Unknown").astype(str)
            for lv in levels:
                out[f"{src}_{lv}"] = (v == lv).astype(float)
        X = pd.DataFrame(out)[self.cols]
        if X.isna().any().any():
            raise InputError("Internal: preprocessing produced missing values.")
        return X

    def predict_X(self, X: pd.DataFrame) -> np.ndarray:
        return self.model.predict(X)

    # ------------------------------------------------------------------ lookups
    def station(self, gauge: str) -> pd.Series:
        if not isinstance(gauge, str) or not GAUGE_RE.match(gauge):
            raise InputError("gauge_id must be a numeric INDOFLOODS gauge id, for example '739'.")
        if gauge not in self.profiles.index:
            raise NotFound(f"Gauge {gauge} is not one of the 155 INDOFLOODS gauges the V2 model was trained on.")
        return self.profiles.loc[gauge]

    def station_public(self, gauge: str) -> Dict[str, Any]:
        p = self.station(gauge)
        return {"gauge_id": gauge, "station_name": _s(p["station_name"]), "river": _s(p["river"]), "state": _s(p["State"]), "basin": _s(p["Basin"]),
                "station_type": p["station_type"], "warning_level_m": _f(p["warning_level_m"]), "danger_level_m": _f(p["danger_level_m"]),
                "gauge_start_date": p["gauge_start_date"], "recorded_events": int(p["n_events"]),
                "datum_caution": bool(p["datum_caution"]), "min_recorded_exceedance_m": _f(p["min_recorded_exceedance_m"]),
                "station_flag_target_extreme": p["station_flag_target_extreme"]}

    def stations(self) -> List[Dict[str, Any]]:
        return sorted((self.station_public(g) for g in self.profiles.index), key=lambda s: (str(s["state"]), str(s["station_name"])))

    def station_events(self, gauge: str) -> List[Dict[str, Any]]:
        self.station(gauge)
        e = self.events[self.events.gauge == gauge].sort_values("start_date")
        return [{"event_id": i, "start_date": r.start_date, "split": r.split, "split_label": SPLIT_LABEL[r.split],
                 "observed_exceedance_m": round(float(r.exceedance_m), 4)} for i, r in e.iterrows()]

    # ------------------------------------------------------------------ cautions shared by both modes
    def _cautions(self, gauge: str, date: dt.date) -> List[str]:
        p = self.profiles.loc[gauge]
        w = []
        if p["station_type"] in ("reservoir", "barrage"):
            w.append(f"This gauge is classified as a {p['station_type']} (station metadata v2). Its levels are operating levels, so exceedance of the warning level does not describe a natural river flood.")
        if bool(p["datum_caution"]):
            w.append(f"Datum caution: every recorded event at this gauge is already at least {p['min_recorded_exceedance_m']:.2f} m above the warning level, which suggests the levels and the warning level use different reference datums. Estimates here are not physically meaningful.")
        if not TRAIN_YEARS[0] <= date.year <= TRAIN_YEARS[1]:
            w.append(f"Year {date.year} is outside the training period ({TRAIN_YEARS[0]}-{TRAIN_YEARS[1]}); tree models do not extrapolate trends, so the year is treated like the last training years.")
        return w

    def _baseline(self) -> Dict[str, Any]:
        return {"constant_median_exceedance_m": round(self.baseline_m, 4),
                "definition": "median exceedance of the datum-consistent training events (before 2010)",
                "note": "On physically plausible (datum-consistent) validation events this constant is more accurate than the V2 model; see the model card."}

    # ------------------------------------------------------------------ prediction modes
    def predict_historical(self, event_id: str) -> Dict[str, Any]:
        if not isinstance(event_id, str) or not EVENT_RE.match(event_id):
            raise InputError("event_id must look like '739-75'.")
        if event_id not in self.events.index:
            raise NotFound(f"Event {event_id} is not among the 4,538 INDOFLOODS events used by the V2 model.")
        r = self.events.loc[event_id]
        date = dt.date.fromisoformat(r.start_date)
        rain = {t: float(r[t]) for t in T_COLS}
        X = self.transform([self._row(r.gauge, date, rain, int(r.flag_target_extreme))])
        pred = float(self.predict_X(X)[0])
        obs = float(r.exceedance_m)
        w = self._cautions(r.gauge, date)
        if r.split == "train":
            w.insert(0, "In-sample: the model was fitted on this event, so agreement with the observed value is expected and is not evidence of skill.")
        w.append("flag_target_extreme for this past event is the recorded value used in training (derived from the observed peak). Its measured effect on the estimate is at most 0.04 m.")
        return {
            "mode": "historical_event", "event_id": event_id, "station": self.station_public(r.gauge),
            "inputs": {"start_date": r.start_date, "rainfall_mm": rain,
                       "source": "INDOFLOODS historical record (antecedent rainfall from EM-Earth via INDOFLOODS)", "is_live": False},
            "prediction": {"exceedance_m": round(pred, 4), "implied_peak_level_m": round(pred + float(r.warning_level_m), 3),
                           "units": "metres above the warning level"},
            "observed": {"exceedance_m": round(obs, 4), "peak_flood_level_m": float(r.peak_flood_level_m),
                         "error_m": round(pred - obs, 4), "split": r.split, "split_label": SPLIT_LABEL[r.split]},
            "baseline": self._baseline(), "warnings": w, "live_data": False,
        }

    def predict_scenario(self, gauge: str, start_date: str, rainfall_mm: Dict[str, Any]) -> Dict[str, Any]:
        p = self.station(gauge)
        try:
            date = dt.date.fromisoformat(str(start_date))
        except ValueError:
            raise InputError("start_date must be a valid date in the form YYYY-MM-DD.")
        if not 1900 <= date.year <= 2100:
            raise InputError("start_date must be between 1900 and 2100.")
        if not isinstance(rainfall_mm, dict):
            raise InputError("rainfall_mm must be an object with T1d to T10d.")
        missing = [t for t in T_COLS if rainfall_mm.get(t) is None]
        if missing:
            raise InputError(f"All ten rainfall windows are required; missing: {', '.join(missing)}. Missing rainfall is not filled in.")
        extra = sorted(set(rainfall_mm) - set(T_COLS))
        if extra:
            raise InputError(f"Unexpected rainfall fields: {', '.join(extra)}.")
        rain: Dict[str, float] = {}
        for t in T_COLS:
            v = rainfall_mm[t]
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(float(v)):
                raise InputError(f"{t} must be a finite number of millimetres.")
            if v < 0:
                raise InputError(f"{t} cannot be negative.")
            if v > MAX_RAIN_MM:
                raise InputError(f"{t} = {v} mm exceeds the {MAX_RAIN_MM:.0f} mm plausibility limit for a cumulative total.")
            rain[t] = float(v)
        bad = [f"T{i + 1}d < T{i}d" for i in range(1, 10) if rain[f"T{i + 1}d"] < rain[f"T{i}d"] - 0.01]
        if bad:
            raise InputError("Rainfall windows are cumulative totals, so each must be at least the previous one (" + "; ".join(bad) + ").")

        w = self._cautions(gauge, date)
        above = [t for t in T_COLS if rain[t] > self.train_max[t]]
        if above:
            w.append("Rainfall above the largest training value for " + ", ".join(above) + "; the model cannot extrapolate beyond its training range.")
        flag = p["station_flag_target_extreme"]
        if flag == "varies":
            X = self.transform([self._row(gauge, date, rain, 0), self._row(gauge, date, rain, 1)])
            lo, hi = sorted(float(x) for x in self.predict_X(X))
            pred, rng = (lo + hi) / 2, [round(lo, 4), round(hi, 4)]
            w.append("flag_target_extreme differs between this gauge's recorded events and cannot be known in advance; both values were evaluated and the range is shown.")
        else:
            pred, rng = float(self.predict_X(self.transform([self._row(gauge, date, rain, int(flag))]))[0]), None
        return {
            "mode": "scenario", "station": self.station_public(gauge),
            "inputs": {"start_date": date.isoformat(), "rainfall_mm": rain,
                       "source": "Manually entered scenario (not live data, not a measurement)", "is_live": False},
            "prediction": {"exceedance_m": round(pred, 4), "range_m": rng, "units": "metres above the warning level",
                           "implied_peak_level_m": None if pd.isna(p["warning_level_m"]) else round(pred + float(p["warning_level_m"]), 3)},
            "baseline": self._baseline(), "warnings": w, "live_data": False,
        }

    # ------------------------------------------------------------------ model card (computed, not hard-coded)
    def summary(self) -> Dict[str, Any]:
        if self._summary is not None:
            return self._summary
        e = self.events.reset_index()
        rows = [self._row(r["gauge"], dt.date.fromisoformat(r["start_date"]), {t: r[t] for t in T_COLS}, int(r["flag_target_extreme"])) for _, r in e.iterrows()]
        e["pred"] = self.predict_X(self.transform(rows))

        def m(d, pred="pred"):
            y, p = d.exceedance_m.values, d[pred].values
            ss = ((y - y.mean()) ** 2).sum()
            return {"n": int(len(d)), "mae_m": round(float(np.abs(p - y).mean()), 4), "rmse_m": round(float(np.sqrt(((p - y) ** 2).mean())), 4),
                    "r2": round(float(1 - ((p - y) ** 2).sum() / ss), 4) if ss > 0 else None}
        e["const"] = self.baseline_m
        te, va = e[e.split == "test"], e[e.split == "val"]
        self._summary = {
            "temporal_test_all": m(te), "temporal_val_all": m(va),
            "temporal_test_datum_consistent": m(te[~te.suspect]),
            "temporal_val_datum_consistent": m(va[~va.suspect]),
            "constant_baseline_val_datum_consistent": m(va[~va.suspect], "const"),
            "datum_suspect_events": int(e.suspect.sum()),
        }
        return self._summary

    def model_card(self) -> Dict[str, Any]:
        a = self.metrics["split_a_temporal"]["xgboost"]
        b = self.metrics.get("split_b_gaugeout", {}).get("xgboost", {})
        return {
            "name": "TerraSense V2 exceedance model (experimental)",
            "model": "XGBoost regressor (300 trees, depth 4), temporal split A, selected over Random Forest on validation MAE",
            "target": "Exceedance (m) = Peak Flood Level (m) - Warning Level (m)", "units": "metres",
            "inputs": {"count": len(self.cols), "numeric": self.meta["split_a"]["n_numeric"], "one_hot": self.meta["split_a"]["n_ohe"],
                       "rainfall_windows": T_COLS, "feature_order": self.cols,
                       "not_inputs": ["Warning Level", "Danger Level", "Peak Flood Level", "river level", "live rainfall"]},
            "training": {"events": self.meta["split_a_sizes"], "period": "train 1965-2009, validation 2010-2015, test 2016-2020",
                         "dataset": "INDOFLOODS, 4,538 events after 10 documented exclusions (Member 1)"},
            "reported_metrics": {"temporal_val": a["val"], "temporal_test": a["test"], "unseen_gauge_holdout": b.get("holdout") or b},
            "recomputed": self.summary(),
            "baseline": self._baseline(),
            "limitations": [
                "Experimental estimate for the model's training context, not a forecast and not an operational flood warning.",
                "It assumes the warning level has been crossed (it was trained only on recorded flood events) and does not predict whether a flood will occur.",
                "On physically plausible (datum-consistent) events the model has negative R² and a constant median exceedance is more accurate; its positive overall R² comes from about 4% of datum-suspect events.",
                "Unseen-gauge R² is negative, so estimates are offered only for the 155 INDOFLOODS gauges.",
                "Rainfall inputs are EM-Earth antecedent totals (via INDOFLOODS, ending 2019); no live rainfall or river-level source is connected. IPED rainfall is a different product and is not used as an input.",
                "flag_target_extreme is derived from the observed peak (target leakage in training); its measured effect is at most 0.04 m, and for scenarios it is taken from the station's recorded history.",
                "Station attributes dominate the model; estimates are anchored to each station's history.",
            ],
            "provenance": self.manifest, "live_data": False,
        }


@lru_cache(maxsize=1)
def get_model() -> V2Model:
    return V2Model()
