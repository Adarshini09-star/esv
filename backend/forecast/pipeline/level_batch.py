"""Batch river-level features for many (gauge_id, issue_date) samples (technical preparation, 3 December 2026).

Nothing here trains a model or makes a prediction. It computes the input features that the feature dictionary already
defines (pipeline/levels.LEVEL_COLUMNS, status "contract_only") for a whole sample population, so that a future,
approved experiment does not have to call levels.level_features() once per sample.

Inputs and rules
    - Manual stream only. A frame with any row whose `stream` is not "manual" is refused (ValueError); Telemetry is
      never read, so the two streams cannot mix.
    - Exact 08:00 IST readings only, selected by targets.exact_0800 (hour 8, minute 0, second 0, no fraction). An 08:30
      or 07:59 reading is never used. A second exact-08:00 reading for one gauge-day raises (duplicate records).
    - Quality: quality.eligible_mask (primary policy = good only). Suspect, missing and, under the primary policy,
      estimated readings are never used, interpolated or carried forward; a feature that needed one is NaN.
    - Time: for issue date D (issue time t = 08:00 IST on D) every input is the exact 08:00 reading on a calendar day
      <= D. Nothing after t is read: the arrays are indexed by calendar day and only offsets 0 .. -29 are looked up.
    - Exact calendar-date joins. Each gauge's readings are placed on a dense daily calendar (one slot per date), and
      "1 day ago" is the slot of date D - 1, never the previous row. Missing dates stay empty slots.
    - Datum: a past reading is used only if its datum_reference equals that of the reading on D. Otherwise the feature
      is NaN and qc_datum_break_* is set. The level relative to warning needs, in addition, an unambiguous warning level
      in force on D (levels.thresholds_for_days) and, when an eligibility table is given, datum_status "ok" on D (as in
      targets.scheduled_pairs). Unrecorded datum shifts (docs/forecast/DATUM_SHIFT_SCREENING.md) cannot be seen here.
    - Missing and zero are different: absent inputs give NaN, a real zero (e.g. no change in level) stays 0.0.

Differences from levels.level_features() (the per-sample implementation used by the API)
    level_features() takes the newest eligible reading within 36 h before t and past readings within 12 h of t - k days.
    This builder uses only the exact 08:00 reading on D and on D - k (the stricter rule requested for training samples).
    When those readings exist and share a datum, both give the same values (a unit test checks this). Where the exact
    reading is missing, level_features() may fall back to an older reading; this builder returns NaN. Which rule the
    model should use is listed for approval in docs/forecast/TECHNICAL_PRE_TRAINING_STATUS.md; serving and training must
    use the same one.

Provenance: every output row carries the source time of the D reading, its datum_reference and source file, the dates
used for each change feature, the builder version and the SHA-256 of the validated observations file when built from
the validated folder (build_from_validated()).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from ..config import CWC_VALIDATED, HORIZONS_H, RAIN_LAG_DAYS
from ..quality import QUALITY_ORDER, check_policy, eligible_mask
from .. import targets
from .levels import LEVEL_COLUMNS, MIN_DAYS_FOR_MAX_30D, thresholds_for_days
from .rainfall import rainfall_features

BUILDER_VERSION = "level_batch 1.0 (3 December 2026)"
CHANGE_LAGS = {"level_change_1d_m": 1, "level_change_3d_m": 3, "level_change_7d_m": 7}
WINDOW_DAYS = 30                       # (t - 30 d, t] with one 08:00 reading per day = days D-29 .. D
QC_COLUMNS = ["qc_issue_reading", "qc_datum_reference", "qc_source_file", "qc_warning_status",
              "qc_datum_break_1d", "qc_datum_break_3d", "qc_datum_break_7d", "qc_other_datum_days_30d"]
_DAY_NS = 86_400_000_000_000


def manual_0800(manual: pd.DataFrame, policy: str = "primary") -> pd.DataFrame:
    """Exact-08:00 Manual readings, one row per (gauge_id, date), with eligibility under the policy and the reading's own
    datum_reference / source_file. Refuses other streams; raises on duplicate gauge-days (via targets.exact_0800)."""
    check_policy(policy)
    if "stream" in manual.columns:
        s = manual["stream"].astype("string").str.strip().str.lower()
        if (s != "manual").fillna(True).any():
            raise ValueError("level_batch uses the Manual stream only; the frame contains other streams "
                             f"({sorted(set(s.dropna().unique()) - {'manual'})} or blank). Telemetry must never be mixed in.")
    sel = targets.exact_0800(manual)                       # keeps the original index; raises on duplicates
    src = manual.loc[sel.index]
    out = sel.copy()
    out["datum_reference"] = (src["datum_reference"].astype(object).fillna("").astype(str).replace({"nan": ""})
                              if "datum_reference" in src else "")
    out["source_file"] = src["source_file"].astype(object).fillna("").astype(str) if "source_file" in src else ""
    out["eligible"] = eligible_mask(out, policy).values
    return out.reset_index(drop=True)


def _windows(a: np.ndarray, fill) -> np.ndarray:
    """Rows i -> a[i-WINDOW_DAYS+1 .. i] (past and present only), padded before the calendar start."""
    pad = np.full(WINDOW_DAYS - 1, fill, dtype=a.dtype)
    return np.lib.stride_tricks.sliding_window_view(np.concatenate([pad, a]), WINDOW_DAYS)


def level_features_batch(manual: pd.DataFrame, keys: pd.DataFrame, thresholds: pd.DataFrame | None,
                         eligibility: pd.DataFrame | None = None, policy: str = "primary") -> pd.DataFrame:
    """LEVEL_COLUMNS + QC_COLUMNS for every (gauge_id, issue_date) in keys, in the order of keys."""
    check_policy(policy)
    k = keys[["gauge_id", "issue_date"]].copy().reset_index(drop=True)
    k["gauge_id"] = k["gauge_id"].astype(str)
    k["issue_date"] = pd.to_datetime(k["issue_date"]).dt.strftime("%Y-%m-%d")
    k["_row"] = np.arange(len(k))
    r = manual_0800(manual, policy)
    qcode = {q: i for i, q in enumerate(QUALITY_ORDER)}
    r["qc"] = r["quality"].map(qcode).fillna(qcode["missing"]).astype(int)
    r["dn"] = pd.to_datetime(r["date"]).values.astype("datetime64[ns]").astype("int64") // _DAY_NS
    k["dn"] = pd.to_datetime(k["issue_date"]).values.astype("datetime64[ns]").astype("int64") // _DAY_NS
    ref_cats = pd.Index(sorted(set(r["datum_reference"])))
    r["ref"] = ref_cats.get_indexer(r["datum_reference"])
    empty_ref = ref_cats.get_indexer([""])[0] if "" in ref_cats else -2

    out = pd.DataFrame(index=k.index)
    for c in LEVEL_COLUMNS:
        out[c] = np.nan
    out["level_obs_time"] = None
    out["level_quality_worst_30d"] = "missing"
    out["level_readings_30d"] = 0
    out["level_readings_excluded_30d"] = 0
    out["level_uses_estimated"] = 0
    out["qc_issue_reading"] = "missing"
    out["qc_datum_reference"] = ""
    out["qc_source_file"] = ""
    for lag in (1, 3, 7):
        out[f"qc_datum_break_{lag}d"] = False
    out["qc_other_datum_days_30d"] = 0

    for gid, kg in k.groupby("gauge_id", sort=False):
        rg = r[r["gauge_id"] == gid]
        if rg.empty:
            continue
        d0 = int(min(rg["dn"].min(), kg["dn"].min())) - 7
        n = int(max(rg["dn"].max(), kg["dn"].max())) - d0 + 1
        pos = (rg["dn"].values - d0).astype(int)
        present = np.zeros(n, bool); present[pos] = True
        elig = np.zeros(n, bool); elig[pos] = rg["eligible"].values
        val = np.full(n, np.nan); val[pos] = np.where(rg["eligible"].values, rg["level_m"].values, np.nan)
        qual = np.full(n, -1); qual[pos] = rg["qc"].values
        ref = np.full(n, -1); ref[pos] = rg["ref"].values
        est = np.zeros(n, bool); est[pos] = rg["eligible"].values & (rg["quality"].values == "estimated")
        tim = np.full(n, None, dtype=object); tim[pos] = rg["time"].values
        srcf = np.full(n, "", dtype=object); srcf[pos] = rg["source_file"].values
        refs = np.full(n, "", dtype=object); refs[pos] = rg["datum_reference"].values

        i = (kg["dn"].values - d0).astype(int)
        rows = kg.index.values
        ok_now = elig[i]
        ref_now = ref[i]
        has_ref = ok_now & (ref_now >= 0) & (ref_now != empty_ref)
        out.loc[rows, "qc_issue_reading"] = np.where(~present[i], "missing", np.where(ok_now, "ok", "not_eligible"))
        out.loc[rows, "level_m"] = val[i]
        out.loc[rows, "level_obs_time"] = np.where(ok_now, tim[i], None)
        out.loc[rows, "level_age_hours"] = np.where(ok_now, 0.0, np.nan)
        out.loc[rows, "qc_datum_reference"] = np.where(present[i], refs[i], "")
        out.loc[rows, "qc_source_file"] = np.where(present[i], srcf[i], "")
        used_est = ok_now & est[i]
        for col, lag in CHANGE_LAGS.items():
            j = i - lag                                       # the slot of calendar date D - lag
            ok_past = elig[j]
            same = has_ref & (ref[j] == ref_now)
            out.loc[rows, col] = np.where(ok_now & ok_past & same, val[i] - val[j], np.nan)
            out.loc[rows, f"qc_datum_break_{lag}d"] = ok_now & ok_past & ~same
            used_est |= ok_now & ok_past & same & est[j]

        W_el, W_val, W_ref = _windows(elig, False)[i], _windows(val, np.nan)[i], _windows(ref, -1)[i]
        W_pres, W_q = _windows(present, False)[i], _windows(qual, -1)[i]
        # datum of the sample: the D reading's datum; without an eligible D reading, the newest eligible reading's datum
        last_idx = np.where(W_el, np.arange(WINDOW_DAYS), -1).max(axis=1)
        ref_s = np.where(ok_now, ref_now, np.where(last_idx >= 0, W_ref[np.arange(len(i)), np.maximum(last_idx, 0)], -1))
        valid_ref = (ref_s >= 0) & (ref_s != empty_ref)
        same_w = W_el & (W_ref == ref_s[:, None]) & valid_ref[:, None]
        n_days = same_w.sum(axis=1)
        out.loc[rows, "level_readings_30d"] = n_days
        out.loc[rows, "qc_other_datum_days_30d"] = (W_el & ~same_w).sum(axis=1)
        out.loc[rows, "level_readings_excluded_30d"] = (W_pres & ~W_el).sum(axis=1)
        mx = np.where(same_w, W_val, -np.inf).max(axis=1)
        out.loc[rows, "level_max_30d_m"] = np.where(n_days >= MIN_DAYS_FOR_MAX_30D, mx, np.nan)
        worst = np.where(W_pres, W_q, -1).max(axis=1)
        out.loc[rows, "level_quality_worst_30d"] = [QUALITY_ORDER[w] if w >= 0 else "missing" for w in worst]
        Wtrue_est = _windows(est, False)[i]
        used_est |= (n_days >= MIN_DAYS_FOR_MAX_30D) & (same_w & Wtrue_est).any(axis=1)
        out.loc[rows, "level_uses_estimated"] = used_est.astype(int)

    # level relative to the warning level in force on D (dated thresholds; never the latest value)
    w, wstat = thresholds_for_days(thresholds, k["gauge_id"], k["issue_date"])
    comparable = (wstat == "ok")
    if eligibility is not None and len(eligibility):
        e = eligibility[["gauge_id", "date", "datum_status"]].astype({"gauge_id": str, "date": str}).drop_duplicates(["gauge_id", "date"])
        ds = pd.MultiIndex.from_arrays([k["gauge_id"], k["issue_date"]]).map(
            dict(zip(zip(e["gauge_id"], e["date"]), e["datum_status"])))
        ds = pd.Series(np.asarray(ds, dtype=object), index=k.index)
        comparable &= ds.eq("ok")
        wstat = wstat.where(ds.eq("ok") | (wstat != "ok"), "datum_not_ok")
    out["qc_warning_status"] = wstat.values
    out["level_minus_warning_m"] = np.where(comparable.values & out["level_m"].notna().values,
                                            out["level_m"].values - w.values, np.nan)
    for c in ("level_readings_30d", "level_readings_excluded_30d", "level_uses_estimated", "qc_other_datum_days_30d"):
        out[c] = out[c].astype(int)
    for lag in (1, 3, 7):
        out[f"qc_datum_break_{lag}d"] = out[f"qc_datum_break_{lag}d"].astype(bool)
    return out[LEVEL_COLUMNS + QC_COLUMNS].set_axis(keys.index)


def regression_table(manual: pd.DataFrame, eligibility: pd.DataFrame, thresholds: pd.DataFrame | None, horizon_h: int,
                     iped: pd.DataFrame | None, other_stream: pd.DataFrame | None = None, warnings: dict | None = None,
                     policy: str = "primary") -> pd.DataFrame:
    """The river-level regression population for one horizon: every candidate of targets.scheduled_pairs (target, status
    and exclusion reason unchanged) with the batch level features and the D - RAIN_LAG_DAYS rainfall features joined on
    the exact (gauge_id, issue_date) key. `other_stream` is used only by scheduled_pairs to REJECT stream-mixed pairs."""
    if horizon_h not in HORIZONS_H:
        raise ValueError("horizon must be 24 or 48 hours")
    pairs = targets.scheduled_pairs(manual, eligibility, horizon_h, other_stream, iped, warnings)
    lf = level_features_batch(manual, pairs[["gauge_id", "issue_date"]], thresholds, eligibility, policy)
    out = pd.concat([pairs.reset_index(drop=True), lf.reset_index(drop=True)], axis=1)
    if iped is not None and len(iped):
        rf = rainfall_features(iped, pairs[["gauge_id", "issue_date"]]).drop(columns=["gauge_id", "issue_date"])
        out = pd.concat([out, rf.reset_index(drop=True)], axis=1)
        out["prov_rainfall_window"] = pd.to_datetime(out["iped_latest_day_used"]).dt.strftime(f"IPED days up to %Y-%m-%d (D-{RAIN_LAG_DAYS})")
        out = out.drop(columns=["iped_latest_day_used"])
    valid = out["status"] == "valid"
    bad = valid & ~np.isclose(out["origin_level_m"].astype(float), out["level_m"].astype(float), equal_nan=False)
    if bad.any():                                            # the feature and the pair must describe the same reading
        raise AssertionError(f"{int(bad.sum())} valid pairs whose origin level differs from level_m")
    out["prov_builder"] = BUILDER_VERSION
    return out


def feature_table(keys: pd.DataFrame, manual: pd.DataFrame, thresholds: pd.DataFrame | None, iped: pd.DataFrame,
                  static: pd.DataFrame, station: pd.DataFrame, eligibility: pd.DataFrame | None = None,
                  policy: str = "primary", built_at: str | None = None) -> pd.DataFrame:
    """The full feature table for any sample population (e.g. the labelled occurrence samples): build.assemble()
    (rainfall at D-2, calendar, static, station; columns checked against the feature dictionary) with its empty level
    columns replaced by level_features_batch(), plus the QC columns. Labels are NOT added here; join them on
    (gauge_id, issue_date) from readiness/labels code."""
    from .build import assemble
    out = assemble(keys[["gauge_id", "issue_date"]].reset_index(drop=True), iped, static, station, built_at=built_at)
    lf = level_features_batch(manual, keys[["gauge_id", "issue_date"]].reset_index(drop=True), thresholds, eligibility, policy)
    for c in lf.columns:
        out[c] = lf[c].values
    out["prov_level"] = f"CWC Manual exact-08:00 readings ({BUILDER_VERSION})"
    return out


def build_from_validated(horizon_h: int, validated: pathlib.Path = CWC_VALIDATED, policy: str = "primary") -> tuple[pd.DataFrame, dict]:
    """regression_table() from the validated delivery (hash-checked by observations.status) and the IPED file."""
    from .. import observations
    from .rainfall import IpedUnavailable, load_iped
    st = observations.status(validated)
    if not st["available"]:
        raise observations.ObservationsUnavailable(st["reason"])
    man = observations._table(validated, "observations.csv")
    tel = observations._table(validated, "telemetry_observations.csv")
    elig = observations.eligibility(validated)
    th = observations.thresholds(validated)
    t = th.assign(_f=pd.to_datetime(th.get("effective_from"), errors="coerce")).sort_values(["gauge_id", "_f"])
    warnings = pd.to_numeric(t.groupby("gauge_id")["warning_level_m"].last(), errors="coerce").dropna().to_dict()
    try:
        iped = load_iped()
    except IpedUnavailable:
        iped = None
    tab = regression_table(man, elig, th, horizon_h, iped, tel, {str(a): b for a, b in warnings.items()}, policy)
    rep = json.loads((pathlib.Path(validated) / "VALIDATION_REPORT.json").read_text(encoding="utf-8"))
    src = {f: rep["files"][f].get("validated_sha256") for f in rep["files"] if f.startswith(("observations", "telemetry", "gauge_day", "thresholds"))}
    tab["prov_level"] = "CWC Manual exact-08:00 readings, data/cwc/validated/observations (sha256 " + str(src.get("observations.parquet", src.get("observations.csv", "")))[:16] + ")"
    tab["prov_built_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    summary = {"builder": BUILDER_VERSION, "horizon_h": horizon_h, "policy": policy, "rows": int(len(tab)),
               "valid": int((tab["status"] == "valid").sum()), "source_sha256": src,
               "missing_share_valid": {c: float(tab.loc[tab["status"] == "valid", c].isna().mean()) for c in LEVEL_COLUMNS
                                       if c not in ("level_quality_worst_30d",)}}
    return tab, summary


BUILD_TIME_COLUMNS = ("prov_built_at",)


def table_content_sha256(path: pathlib.Path) -> str:
    """SHA-256 of a saved feature table's content, ignoring when it was built (BUILD_TIME_COLUMNS).

    Two builds from the same validated data give the same value; the file's own SHA-256 differs because the build time
    is stored in it. Covers the row count, every other column's name and Arrow type, and every value in row order."""
    import pyarrow.parquet as pq
    t = pq.read_table(path)
    t = t.drop_columns([c for c in BUILD_TIME_COLUMNS if c in t.column_names])
    h = hashlib.sha256(f"rows={t.num_rows}\n".encode())
    for name, col in zip(t.column_names, t.columns):
        h.update(f"{name}:{col.type}\n".encode())
        v = pd.util.hash_pandas_object(col.to_pandas(), index=False).to_numpy()
        h.update(v.tobytes())
    return h.hexdigest()


def main(argv=None):
    ap = argparse.ArgumentParser(description="Build the river-level regression feature table (no training, no prediction).")
    ap.add_argument("--horizon", type=int, choices=HORIZONS_H, required=True)
    ap.add_argument("--out", required=True, help="output .parquet (a .summary.json is written beside it)")
    ap.add_argument("--policy", default="primary")
    a = ap.parse_args(argv)
    tab, summary = build_from_validated(a.horizon, policy=a.policy)
    out = pathlib.Path(a.out); out.parent.mkdir(parents=True, exist_ok=True)
    tab.to_parquet(out, index=False)
    summary["output_sha256"] = hashlib.sha256(out.read_bytes()).hexdigest()          # changes with every build (build time)
    summary["content_sha256"] = table_content_sha256(out)                              # same for the same data
    out.with_suffix(".summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
