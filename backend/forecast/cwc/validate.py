"""Validate a CWC river-level delivery against the data contract (backend/forecast/cwc/schema.py).

    python -m backend.forecast.cwc.validate                      # check data/cwc/received/, print the report
    python -m backend.forecast.cwc.validate --write              # if there are no errors, publish to data/cwc/validated/
    python -m backend.forecast.cwc.validate --received <dir> --validated <dir>

Errors block publication; warnings are recorded and published with the data. Received files are never modified.
A delivery whose source or licence mentions test, synthetic or example data is refused: only real observations pass.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import sys
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from ..config import CWC_RECEIVED, CWC_VALIDATED, ROOT
from .. import readiness
from ..pipeline.rainfall import IpedUnavailable, load_iped
from . import eligibility
from .schema import FILES, FORBIDDEN_SOURCE_WORDS, OPTIONAL_FILES, QUALITY, READING_TYPES, REQUEST_PERIOD, DELIVERY_FIELDS

STATIONS_CSV = ROOT / "backend" / "research" / "data" / "stations.csv"
PLAUSIBLE_FROM_WARNING_M = 60.0      # a level more than 60 m from the warning level is almost certainly a datum or unit error


class Report:
    def __init__(self):
        self.errors: list[str] = []
        self.warnings: list[str] = []
        self.stats: dict = {}

    def err(self, m): self.errors.append(m)
    def warn(self, m): self.warnings.append(m)

    @property
    def passed(self) -> bool:
        return not self.errors

    def to_dict(self) -> dict:
        return {"passed": self.passed, "errors": self.errors, "warnings": self.warnings, "stats": self.stats}


def _sha(p: pathlib.Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def source_path(folder: pathlib.Path, fname: str) -> pathlib.Path:
    """A contract table may be delivered as CSV or, with the same stem, as Parquet."""
    p = folder / fname
    return p if p.exists() else p.with_suffix(".parquet")


def _read(p: pathlib.Path, rep: Report, fname: str) -> pd.DataFrame | None:
    try:
        if p.suffix == ".parquet":
            df = pd.read_parquet(p)
            for c in df.columns:                      # same semantics as the CSV reader: text, empty = missing
                if df[c].dtype == object or str(df[c].dtype) in ("string", "category"):
                    df[c] = df[c].astype(object).where(df[c].astype(object).astype(str).str.strip() != "", None)
                    if c not in ("obs_time", "remark") and df[c].nunique(dropna=True) < 100000:
                        df[c] = df[c].astype("category")
            rep.stats.setdefault("formats", {})[fname] = "parquet"
        else:
            df = pd.read_csv(p, dtype=str, keep_default_na=False, na_values=[""])
    except Exception as e:
        rep.err(f"{fname}: cannot be read ({e})"); return None
    df.columns = [c.strip() for c in df.columns]
    cols = FILES[OPTIONAL_FILES.get(fname, fname)]
    missing = [c.name for c in cols if c.required and c.name not in df.columns]
    if missing:
        rep.err(f"{fname}: missing required columns {missing}")
    extra = [c for c in df.columns if c not in {c.name for c in cols}]
    if extra:
        rep.warn(f"{fname}: extra columns kept but not used: {extra}")
    for c in cols:
        if c.required and c.name in df.columns and df[c.name].isna().any() and c.name != "level_m":
            rep.err(f"{fname}: {int(df[c.name].isna().sum())} empty values in required column '{c.name}'")
    return df


def _check_delivery(received: pathlib.Path, rep: Report, allow_test_fixture: bool = False) -> dict:
    p = received / "delivery.json"
    if not p.exists():
        rep.err("delivery.json is missing: record the source, licence and delivery date (template in data/cwc/templates/)")
        return {}
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:
        rep.err(f"delivery.json is not valid JSON ({e})"); return {}
    for k in ("source", "licence", "delivered_on", "period"):
        if not str(d.get(k, "")).strip():
            rep.err(f"delivery.json: '{k}' is empty")
    text = " ".join(str(d.get(k, "")) for k in DELIVERY_FIELDS).lower()
    for w in FORBIDDEN_SOURCE_WORDS:
        if w in text:
            if allow_test_fixture:      # unit tests only: recorded, and refused by the observations loader
                rep.stats["test_fixture"] = True
                rep.warn(f"TEST FIXTURE ('{w}'): not observations; never served by the application")
            else:
                rep.err(f"delivery.json mentions '{w}': only real CWC observations can be validated")
    return d


def validate(received: pathlib.Path = CWC_RECEIVED, stations_csv: pathlib.Path = STATIONS_CSV, allow_test_fixture: bool = False) -> tuple[Report, dict]:
    """allow_test_fixture exists for the unit tests only; the command line never sets it."""
    rep = Report()
    received = pathlib.Path(received)
    tables: dict[str, pd.DataFrame] = {}
    if not received.exists() or not any(received.iterdir()):
        rep.err(f"No delivery found in {received}")
        return rep, tables
    delivery = _check_delivery(received, rep, allow_test_fixture)
    for fname in list(FILES) + list(OPTIONAL_FILES):
        p = source_path(received, fname)
        if not p.exists():
            if fname in FILES:
                rep.err(f"{fname} is missing")
            continue
        df = _read(p, rep, fname)
        if df is not None:
            tables[fname] = df
    known = set(pd.read_csv(stations_csv, dtype={"gauge_id": str})["gauge_id"])
    ref = pd.read_csv(stations_csv, dtype={"gauge_id": str}).set_index("gauge_id")

    st = tables.get("stations.csv")
    codes = {}
    if st is not None and {"gauge_id", "cwc_station_code"} <= set(st.columns):
        unknown = sorted(set(st["gauge_id"].dropna()) - known)
        if unknown:
            rep.err(f"stations.csv: gauge_id not among the 155 INDOFLOODS gauges: {unknown[:20]}")
        dup = st["gauge_id"][st["gauge_id"].duplicated()].tolist()
        if dup:
            rep.err(f"stations.csv: duplicated gauge_id {dup[:20]}")
        codes = dict(zip(st["gauge_id"], st["cwc_station_code"]))
        for _, r in st.iterrows():
            if r.get("gauge_id") in ref.index and pd.notna(r.get("latitude")) and pd.notna(r.get("longitude")):
                try:
                    dlat = abs(float(r["latitude"]) - ref.loc[r["gauge_id"], "latitude"]); dlon = abs(float(r["longitude"]) - ref.loc[r["gauge_id"], "longitude"])
                    if max(dlat, dlon) > 0.05:
                        rep.warn(f"stations.csv: gauge {r['gauge_id']} coordinates differ from INDOFLOODS by more than 0.05 degrees")
                except ValueError:
                    rep.err(f"stations.csv: gauge {r['gauge_id']} has non-numeric coordinates")
        rep.stats["stations"] = int(st["gauge_id"].nunique())
        rep.stats["gauges_missing_from_delivery"] = sorted(known - set(st["gauge_id"]))[:200]

    datum_by_gauge = dict(zip(st["gauge_id"], st["datum"])) if st is not None and "datum" in st else {}

    unresolved_datum = set(st.loc[st["datum_changes"].astype(str).str.upper().str.startswith("UNRESOLVED"), "gauge_id"]) \
        if st is not None and "datum_changes" in st else set()
    for fname in ("observations.csv", "hourly_observations.csv", "telemetry_observations.csv"):
        ob = tables.get(fname)
        if ob is None or not {"gauge_id", "obs_time", "obs_date", "level_m", "quality", "reading_type"} <= set(ob.columns):
            continue
        n = len(ob)
        unknown = sorted(set(ob["gauge_id"].dropna()) - known)
        if unknown:
            rep.err(f"{fname}: gauge_id not among the 155 INDOFLOODS gauges: {unknown[:20]}")
        if codes and "cwc_station_code" in ob:
            mism = ob[ob["gauge_id"].map(codes) != ob["cwc_station_code"]]
            if len(mism):
                rep.err(f"{fname}: {len(mism)} rows whose cwc_station_code differs from stations.csv")
        t = pd.to_datetime(ob["obs_time"], errors="coerce", utc=True, format="ISO8601")
        no_offset = ~ob["obs_time"].fillna("").str.contains(r"(?:Z|[+-]\d{2}:?\d{2})$", regex=True)
        if t.isna().any():
            rep.err(f"{fname}: {int(t.isna().sum())} obs_time values are not ISO 8601 timestamps")
        if no_offset.any():
            rep.err(f"{fname}: {int(no_offset.sum())} obs_time values have no UTC offset (e.g. +05:30); times must be unambiguous")
        local_date = t.dt.tz_convert("Asia/Kolkata").dt.strftime("%Y-%m-%d")
        bad_date = (local_date != ob["obs_date"]) & t.notna()
        if bad_date.any():
            rep.err(f"{fname}: {int(bad_date.sum())} rows where obs_date is not obs_time's date in IST")
        if (t > pd.Timestamp.now(tz="UTC")).any():
            rep.err(f"{fname}: readings dated in the future")
        lo, hi = REQUEST_PERIOD
        outside = ((local_date < lo) | (local_date > hi)) & t.notna()
        if outside.any():
            rep.warn(f"{fname}: {int(outside.sum())} readings outside the requested period {lo} to {hi} (kept)")
        q_bad = ~ob["quality"].astype(object).isin(QUALITY)
        if q_bad.any():
            rep.err(f"{fname}: {int(q_bad.sum())} quality values outside {QUALITY}")
        rt_bad = ~ob["reading_type"].astype(object).isin(READING_TYPES)
        if rt_bad.any():
            rep.err(f"{fname}: {int(rt_bad.sum())} reading_type values outside {READING_TYPES}")
        lvl = pd.to_numeric(ob["level_m"], errors="coerce")
        non_num = ob["level_m"].notna() & lvl.isna()
        qual = ob["quality"].astype(object)
        if non_num.any():
            rep.err(f"{fname}: {int(non_num.sum())} level_m values are not numbers")
        if (~np.isfinite(lvl.dropna())).any():
            rep.err(f"{fname}: non-finite level_m values")
        empty_not_missing = lvl.isna() & (qual != "missing")
        if empty_not_missing.any():
            rep.err(f"{fname}: {int(empty_not_missing.sum())} empty level_m values not marked quality = missing")
        value_but_missing = lvl.notna() & (qual == "missing")
        if value_but_missing.any():
            rep.err(f"{fname}: {int(value_but_missing.sum())} rows marked missing but carrying a level")
        dup = ob.duplicated(["gauge_id", "obs_time", "reading_type"])
        if dup.any():
            rep.err(f"{fname}: {int(dup.sum())} duplicated (gauge_id, obs_time, reading_type) rows")
        warn_ref = ob["gauge_id"].map(ref["warning_m"]) if "warning_m" in ref else None
        if warn_ref is not None:
            far = ((lvl - warn_ref.astype(float)).abs() > PLAUSIBLE_FROM_WARNING_M) & (qual == "good")
            declared = far & ob["gauge_id"].astype(object).isin(unresolved_datum)
            if declared.any():                   # a datum problem already declared unresolved in stations.csv
                rep.warn(f"{fname}: {int(declared.sum())} good readings more than {PLAUSIBLE_FROM_WARNING_M:g} m from the INDOFLOODS warning "
                         f"level at gauges with an unresolved datum {sorted(ob.loc[declared, 'gauge_id'].astype(str).unique())[:20]} "
                         "(no warning-threshold labels there)")
            far = far & ~declared
            if far.any():
                g = sorted(ob.loc[far, "gauge_id"].unique())[:20]
                rep.err(f"{fname}: {int(far.sum())} levels more than {PLAUSIBLE_FROM_WARNING_M:g} m from the INDOFLOODS warning level "
                        f"(datum or unit problem?) at gauges {g}")
        if fname in ("hourly_observations.csv", "telemetry_observations.csv") and (ob["reading_type"].astype(object) != "hourly").any():
            rep.err(f"{fname}: every reading_type must be 'hourly'")
        rep.stats[fname] = {"rows": n, "gauges": int(ob["gauge_id"].nunique()), "readings_with_level": int(lvl.notna().sum()),
                            "first": str(local_date.min()), "last": str(local_date.max())}
        if rep.stats.get("formats", {}).get(fname) == "parquet":
            # Large Parquet tables: once checked, keep only what eligibility, labels and targets read. The published copy
            # is the received file itself (publish copies its bytes), so nothing delivered is dropped.
            keep = pd.DataFrame({"gauge_id": ob["gauge_id"].astype(str).astype("category"), "obs_time": t,
                                 "obs_date": ob["obs_date"].astype(str).astype("category"), "level_m": lvl,
                                 "quality": ob["quality"].astype(str).astype("category"),
                                 "reading_type": ob["reading_type"].astype(str).astype("category")})
            tables[fname] = keep
        del t, local_date, lvl, no_offset, ob

    th = tables.get("thresholds.csv")
    if th is not None and {"gauge_id", "warning_level_m", "effective_from"} <= set(th.columns):
        w = pd.to_numeric(th["warning_level_m"], errors="coerce")
        d = pd.to_numeric(th["danger_level_m"], errors="coerce") if "danger_level_m" in th else pd.Series(np.nan, index=th.index)   # optional column
        if w.isna().any():
            rep.err(f"thresholds.csv: {int(w.isna().sum())} warning_level_m values are not numbers")
        if ((d.notna()) & (w.notna()) & (d < w)).any():
            rep.warn("thresholds.csv: some danger levels are below the warning level")
        ef = pd.to_datetime(th["effective_from"], errors="coerce"); et = pd.to_datetime(th["effective_to"], errors="coerce") if "effective_to" in th else pd.Series(pd.NaT, index=th.index)
        if ef.isna().any():
            rep.err("thresholds.csv: effective_from must be a date (YYYY-MM-DD) on every row")
        if ((et.notna()) & (et < ef)).any():
            rep.err("thresholds.csv: effective_to before effective_from")
        tt = th.assign(_f=ef, _t=et.fillna(pd.Timestamp.max)).sort_values(["gauge_id", "_f"])
        for gid, g in tt.groupby("gauge_id"):
            if (g["_f"].iloc[1:].values <= g["_t"].iloc[:-1].values).any():
                rep.err(f"thresholds.csv: overlapping effective periods for gauge {gid}")
        if datum_by_gauge and "datum" in th:
            mism = th[th["gauge_id"].map(datum_by_gauge).notna() & (th["gauge_id"].map(datum_by_gauge) != th["datum"])]
            if len(mism):
                rep.err(f"thresholds.csv: datum differs from stations.csv for gauges {sorted(mism['gauge_id'].unique())[:20]}")
        cur = tt.groupby("gauge_id").tail(1).set_index("gauge_id")
        diff = [(g, float(cur.loc[g, "warning_level_m"]), float(ref.loc[g, "warning_m"])) for g in cur.index if g in ref.index
                and pd.notna(pd.to_numeric(cur.loc[g, "warning_level_m"], errors="coerce"))
                and abs(float(cur.loc[g, "warning_level_m"]) - float(ref.loc[g, "warning_m"])) > 0.01]
        if diff:
            rep.warn(f"thresholds.csv: latest warning level differs from INDOFLOODS at {len(diff)} gauges, e.g. {diff[:5]}")
        rep.stats["thresholds"] = {"rows": len(th), "gauges": int(th["gauge_id"].nunique())}

    _check_availability_and_eligibility(rep, tables, st, th)
    rep.stats["delivery"] = {k: delivery.get(k) for k in ("source", "licence", "delivered_on", "period")}
    rep.stats["training_readiness"] = _training_readiness(rep, tables)
    return rep, tables


def _check_availability_and_eligibility(rep: Report, tables: dict, st: pd.DataFrame | None, th: pd.DataFrame | None) -> None:
    """Availability must cover every gauge-day of each gauge's observation period; counts must match; every observation,
    threshold and availability gauge needs a station record. Builds the gauge-day eligibility table."""
    av = tables.get("availability.csv")
    obs_frames = [tables[f] for f in ("observations.csv", "hourly_observations.csv") if f in tables
                  and {"gauge_id", "obs_date", "level_m", "quality"} <= set(tables[f].columns)]
    station_ids = set(st["gauge_id"].dropna().astype(str)) if st is not None and "gauge_id" in st else set()
    for fname in ("observations.csv", "hourly_observations.csv", "telemetry_observations.csv", "availability.csv", "thresholds.csv"):
        t = tables.get(fname)
        if t is not None and "gauge_id" in t and st is not None:
            lacking = sorted(set(t["gauge_id"].dropna().astype(str)) - station_ids)
            if lacking:
                rep.err(f"{fname}: gauges without a record in stations.csv: {lacking[:20]}")
    if av is None or not obs_frames or not {"gauge_id", "date", "readings_expected", "readings_received"} <= set(av.columns):
        return
    ob = pd.concat(obs_frames, ignore_index=True)
    d = pd.to_datetime(av["date"], format="%Y-%m-%d", errors="coerce")
    if d.isna().any():
        rep.err(f"availability.csv: {int(d.isna().sum())} dates are not YYYY-MM-DD")
    if av.duplicated(["gauge_id", "date"]).any():
        rep.err(f"availability.csv: {int(av.duplicated(['gauge_id', 'date']).sum())} duplicated (gauge_id, date) rows")
    exp = pd.to_numeric(av["readings_expected"], errors="coerce"); rec = pd.to_numeric(av["readings_received"], errors="coerce")
    bad = exp.isna() | rec.isna() | (exp < 0) | (rec < 0) | (exp % 1 != 0) | (rec % 1 != 0)
    if bad.any():
        rep.err(f"availability.csv: {int(bad.sum())} rows whose readings_expected / readings_received are not whole numbers >= 0")
    if (rec > exp).any():
        rep.err(f"availability.csv: {int((rec > exp).sum())} rows where readings_received exceeds readings_expected")
    # explicit coverage: every date of each gauge's observation period must have an availability row
    od = pd.to_datetime(ob["obs_date"].astype(str), format="%Y-%m-%d", errors="coerce")
    have = set(zip(av["gauge_id"].astype(str), d.dt.strftime("%Y-%m-%d")))
    obs_keys = set(zip(ob["gauge_id"].astype(str), ob["obs_date"]))
    no_row = sorted(k for k in obs_keys if k not in have)
    if no_row:
        rep.err(f"observations: {len(no_row)} gauge-days have readings but no availability row, e.g. {no_row[:5]}")
    gaps = []
    for gid, g in pd.DataFrame({"g": ob["gauge_id"].astype(str), "d": od}).dropna().groupby("g"):
        for day in pd.date_range(g["d"].min(), g["d"].max(), freq="D").strftime("%Y-%m-%d"):
            if (gid, day) not in have:
                gaps.append((gid, day))
    if gaps:
        rep.err(f"availability.csv: {len(gaps)} gauge-days inside a gauge's observation period are not represented "
                f"(every day must be listed, with readings_received = 0 if unobserved), e.g. {gaps[:5]}")
    e = eligibility.build(ob, av, th, st)
    tables["gauge_day_eligibility.csv"] = e
    mism = e[e["coverage_status"] == "quarantined_count_mismatch"]
    if len(mism):
        rep.warn(f"{len(mism)} gauge-days quarantined: readings_received in availability.csv differs from the observed readings "
                 f"present (excluded from labels and features), e.g. {list(zip(mism['gauge_id'], mism['date']))[:5]}")
    ph = e[e["count_check"] == "placeholder_counted"]
    if len(ph):
        rep.warn(f"{len(ph)} of those gauge-days count 'missing' placeholder rows as received. readings_received must count "
                 f"observed readings only (numeric level, quality good / estimated / suspect); fix availability.csv and validate "
                 f"again, e.g. {list(zip(ph['gauge_id'], ph['date']))[:5]}")
    over = e[e["count_check"] == "rows_exceed_expected"]
    if len(over):
        rep.warn(f"{len(over)} gauge-days have more observed readings plus placeholders than readings_expected (quarantined), "
                 f"e.g. {list(zip(over['gauge_id'], over['date']))[:5]}")
    nr = int((e["missing_reason"] == "not given").sum())
    if nr:
        rep.warn(f"{nr} gauge-days with fewer readings than expected give no missing_reason (recorded as 'not given')")
    no_th = e[e["threshold_status"] != "ok"]
    if len(no_th):
        rep.warn(f"{len(no_th)} gauge-days have no unambiguous warning level in force (no labels possible there): "
                 f"{ {k: int(v) for k, v in no_th['threshold_status'].value_counts().items()} }")
    unresolved = sorted(e.loc[e["datum_status"] == "unresolved", "gauge_id"].unique())
    if unresolved:
        rep.warn(f"Datum changes reported but not reconciled at gauges {unresolved[:20]}: their days are excluded from labels")
    rep.stats["eligibility"] = eligibility.summary(e)


def _training_readiness(rep: Report, tables: dict) -> dict:
    """Task-specific readiness (backend/forecast/readiness.py), kept apart from whether the delivery passed. Computed on
    the same tables that are published, so it stays valid exactly as long as their hashes match."""
    if not rep.passed:
        return readiness.unavailable("The delivery did not pass validation.")
    e = tables.get("gauge_day_eligibility.csv")
    if e is None:
        return readiness.unavailable("Gauge-day eligibility could not be built (availability or observations missing).")
    obs = [tables[f] for f in ("observations.csv", "hourly_observations.csv") if f in tables]
    th = tables.get("thresholds.csv")
    warnings = {}
    if th is not None and {"gauge_id", "warning_level_m"} <= set(th.columns):
        t = th.assign(_f=pd.to_datetime(th.get("effective_from"), errors="coerce")).sort_values(["gauge_id", "_f"])
        warnings = pd.to_numeric(t.groupby("gauge_id")["warning_level_m"].last(), errors="coerce").dropna().to_dict()
    try:
        iped = load_iped()
    except IpedUnavailable as ex:
        rep.warn(f"IPED rainfall unavailable for the readiness assessment ({ex}); every sample fails the rainfall check")
        iped = None
    return readiness.assess(pd.concat(obs, ignore_index=True), e, validated_real=True, test_fixture=bool(rep.stats.get("test_fixture")),
                            manual_0800=tables.get("observations.csv"), other_stream=tables.get("telemetry_observations.csv"),
                            iped=iped, warnings={str(k): v for k, v in warnings.items()})


def publish(rep: Report, tables: dict, received: pathlib.Path, validated: pathlib.Path) -> None:
    if not rep.passed:
        raise RuntimeError("Validation failed; nothing published")
    validated.mkdir(parents=True, exist_ok=True)
    hashes = {}
    as_parquet = bool(rep.stats.get("formats"))
    for fname, df in tables.items():
        src = source_path(received, fname)
        pq = src.suffix == ".parquet" if src.exists() else as_parquet
        out = validated / (pathlib.Path(fname).stem + ".parquet") if pq else validated / fname
        if pq and src.exists():
            out.write_bytes(src.read_bytes())            # the validated file is the received file, byte for byte
        elif pq:
            df.astype({c: object for c in df.columns if str(df[c].dtype) == "category"}).to_parquet(out, index=False)
        else:
            df.to_csv(out, index=False)
        hashes[out.name] = {"received_sha256": _sha(src) if src.exists() else None, "validated_sha256": _sha(out),
                            "derived": not src.exists(), "table": fname}
    hashes["delivery.json"] = {"received_sha256": _sha(received / "delivery.json")}
    (validated / "delivery.json").write_bytes((received / "delivery.json").read_bytes())
    report = {**rep.to_dict(), "validated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "files": hashes,
              "test_fixture": bool(rep.stats.get("test_fixture")),
              "observation_availability": {"passed": rep.passed, "meaning": "structure and data-quality checks passed; "
                                           "says nothing about whether any model can be trained"},
              "training_readiness": rep.stats.get("training_readiness", {}), "training_approved": False}
    (validated / "VALIDATION_REPORT.json").write_text(json.dumps(report, indent=2), encoding="utf-8")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--received", default=str(CWC_RECEIVED)); ap.add_argument("--validated", default=str(CWC_VALIDATED))
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args(argv)
    rep, tables = validate(pathlib.Path(a.received))
    print(json.dumps(rep.to_dict(), indent=2, default=str))
    if a.write and rep.passed:
        publish(rep, tables, pathlib.Path(a.received), pathlib.Path(a.validated))
        print(f"Published to {a.validated}")
    elif a.write:
        print("Not published: fix the errors above and run again.")
    return 0 if rep.passed else 1


if __name__ == "__main__":
    sys.exit(main())
