"""Datum-shift screening (report only; technical preparation, 3 December 2026).

Finds abrupt, sustained changes in each gauge's river-level distribution that the delivered metadata does not explain,
plus two related symptoms (isolated implausible readings and flat-lined periods), for MANUAL review. It never changes,
deletes, corrects, reclassifies or excludes a reading, a label or a gauge: it returns tables and nothing else reads them.

A statistical level shift does not prove a datum change. Reservoir operation, a flood or drought year, channel change,
gauge relocation, or a new rating can all move the level distribution. The output says "suspected", never "error".

Method (each gauge separately, on the exact-08:00 Manual readings of good quality)
  1. Seasonal anomaly: a = level - (median level of the same calendar month over the gauge's whole record).
  2. Every month boundary b with at least MIN_OBS good readings in each of the WINDOW_MONTHS months before and after is a
     candidate. shift(b) = median(a after) - median(a before); scale = 1.4826 x the median absolute deviation of the
     anomalies around their own window medians (pooled); score = |shift| / scale.
  3. A boundary is reported when |shift| >= MIN_SHIFT_M and score >= MIN_SCORE, keeping the largest score within
     +/- WINDOW_MONTHS months (one report per event).
  4. Sustained: the same comparison with LONG_WINDOW_MONTHS (3 years) on each side has the same sign and at least half the
     size. A shift that is not sustained looks like a single unusual period (e.g. one flood or drought season).
  5. Documented: the reading-level datum_reference differs between the two windows, or changes within +/- 60 days of b,
     or stations.csv datum_changes describes a change. "Documented" means the metadata records a change; it does not
     mean the readings were converted correctly.
Spikes: good readings more than max(SPIKE_MIN_M, SPIKE_MADS x local scale) away from the median of the surrounding
+/- 15 days. Flat lines: runs of at least FLAT_MIN_DAYS consecutive good readings with exactly the same value.

Run:  python -m backend.forecast.cwc.datum_screen --out-dir <folder>     (writes CSV files; never into data/cwc)
"""
from __future__ import annotations

import argparse
import json
import pathlib

import numpy as np
import pandas as pd

from .. import targets

WINDOW_MONTHS = 12
LONG_WINDOW_MONTHS = 36
MIN_OBS = 60                 # good readings per side
MIN_SHIFT_M = 2.0
MIN_SCORE = 3.0
SPIKE_MIN_M = 10.0
SPIKE_MADS = 10.0
FLAT_MIN_DAYS = 30
DOC_DAYS = 60
SCREEN_VERSION = "datum_screen 1.0 (3 December 2026)"


def good_0800(manual: pd.DataFrame) -> pd.DataFrame:
    """Exact-08:00, good-quality Manual readings (targets.exact_0800 selection; duplicates raise)."""
    if "stream" in manual.columns and (manual["stream"].astype("string").str.lower() != "manual").fillna(True).any():
        raise ValueError("datum screening uses the Manual stream only")
    sel = targets.exact_0800(manual)
    src = manual.loc[sel.index]
    out = sel.assign(datum_reference=(src["datum_reference"].astype(object).fillna("").astype(str) if "datum_reference" in src else ""))
    out = out[(out["quality"] == "good") & out["level_m"].notna()].copy()
    out["date"] = pd.to_datetime(out["date"])
    return out.sort_values(["gauge_id", "date"]).reset_index(drop=True)


def _mad(x: np.ndarray) -> float:
    return float(1.4826 * np.median(np.abs(x - np.median(x)))) if len(x) else np.nan


def _side(a: pd.Series, dates: pd.Series, b: pd.Timestamp, months: int):
    lo, hi = b - pd.DateOffset(months=months), b + pd.DateOffset(months=months)
    return a[(dates >= lo) & (dates < b)].values, a[(dates >= b) & (dates < hi)].values


def screen_gauge(g: pd.DataFrame, datum_changes_text: str = "") -> list[dict]:
    """Suspected shifts for one gauge (rows of good_0800 for that gauge)."""
    if len(g) < 2 * MIN_OBS:
        return []
    d = g["date"]; lev = g["level_m"].astype(float)
    clim = lev.groupby(d.dt.month).transform("median")
    a = lev - clim
    first, last = d.min(), d.max()
    bounds = pd.date_range((first + pd.DateOffset(months=WINDOW_MONTHS)).to_period("M").to_timestamp(),
                           (last - pd.DateOffset(months=WINDOW_MONTHS)).to_period("M").to_timestamp(), freq="MS")
    cand = []
    for b in bounds:
        x, y = _side(a, d, b, WINDOW_MONTHS)
        if len(x) < MIN_OBS or len(y) < MIN_OBS:
            continue
        shift = float(np.median(y) - np.median(x))
        scale = _mad(np.concatenate([x - np.median(x), y - np.median(y)]))
        score = abs(shift) / scale if scale and scale > 0 else np.inf
        if abs(shift) >= MIN_SHIFT_M and score >= MIN_SCORE:
            cand.append((b, shift, score, len(x), len(y)))
    kept = []
    for c in sorted(cand, key=lambda c: -c[2]):            # one report per event: best score within +/- WINDOW_MONTHS
        if all(abs((c[0] - k[0]).days) > WINDOW_MONTHS * 30.4 for k in kept):
            kept.append(c)
    out = []
    documented_text = "" if str(datum_changes_text).strip().lower() in ("", "none known", "nan") else str(datum_changes_text)
    for b, shift, score, nx, ny in sorted(kept, key=lambda c: c[0]):
        xl, yl = _side(a, d, b, LONG_WINDOW_MONTHS)
        long_shift = float(np.median(yl) - np.median(xl)) if len(xl) >= MIN_OBS and len(yl) >= MIN_OBS else np.nan
        sustained = bool(np.isfinite(long_shift) and np.sign(long_shift) == np.sign(shift) and abs(long_shift) >= 0.5 * abs(shift))
        lo, hi = b - pd.DateOffset(months=WINDOW_MONTHS), b + pd.DateOffset(months=WINDOW_MONTHS)
        bef = g[(d >= lo) & (d < b)]; aft = g[(d >= b) & (d < hi)]
        refs_b = sorted(set(bef["datum_reference"]) - {""}); refs_a = sorted(set(aft["datum_reference"]) - {""})
        near = g[(d >= b - pd.Timedelta(days=DOC_DAYS)) & (d < b + pd.Timedelta(days=DOC_DAYS))]
        ref_change = refs_b != refs_a or near["datum_reference"].replace("", np.nan).dropna().nunique() > 1
        # date of the largest day-to-day jump near the boundary (a finer estimate of when the change happened)
        w = g[(d >= b - pd.Timedelta(days=90)) & (d < b + pd.Timedelta(days=90))]
        jump_date, jump_m = (None, np.nan)
        if len(w) > 1:
            dd = w["level_m"].diff()
            i = dd.abs().idxmax()
            if pd.notna(i):
                jump_date, jump_m = w.loc[i, "date"].strftime("%Y-%m-%d"), float(dd.loc[i])
        out.append({
            "gauge_id": g["gauge_id"].iloc[0], "suspected_shift_month": b.strftime("%Y-%m"),
            "shift_m": round(shift, 3), "score": round(float(score), 1) if np.isfinite(score) else None,
            "sustained_3y": sustained, "shift_3y_m": round(long_shift, 3) if np.isfinite(long_shift) else None,
            "largest_daily_jump_near": jump_date, "largest_daily_jump_m": round(jump_m, 3) if np.isfinite(jump_m) else None,
            "before_period": f"{bef['date'].min():%Y-%m-%d}..{bef['date'].max():%Y-%m-%d}", "before_n": int(nx),
            "before_median_m": round(float(bef["level_m"].median()), 3),
            "before_p05_p95_m": f"{bef['level_m'].quantile(.05):.2f}..{bef['level_m'].quantile(.95):.2f}",
            "after_period": f"{aft['date'].min():%Y-%m-%d}..{aft['date'].max():%Y-%m-%d}", "after_n": int(ny),
            "after_median_m": round(float(aft["level_m"].median()), 3),
            "after_p05_p95_m": f"{aft['level_m'].quantile(.05):.2f}..{aft['level_m'].quantile(.95):.2f}",
            "datum_reference_before": ";".join(refs_b) or "(none)", "datum_reference_after": ";".join(refs_a) or "(none)",
            "metadata_documents_change": bool(ref_change),
            "stations_csv_datum_changes": documented_text or "none known",
            "classification": "documented in metadata" if ref_change else "statistically suspected (not documented)",
        })
    return out


def spikes(g: pd.DataFrame) -> pd.DataFrame:
    s = g.set_index("date")["level_m"].astype(float)
    med = s.rolling("31D", center=True, min_periods=5).median()
    dev = (s - med).abs()
    loc = dev.rolling("31D", center=True, min_periods=5).median() * 1.4826
    lim = np.maximum(SPIKE_MIN_M, SPIKE_MADS * loc.fillna(0))
    hit = dev > lim
    return pd.DataFrame({"gauge_id": g["gauge_id"].iloc[0], "date": s.index[hit].strftime("%Y-%m-%d"),
                         "level_m": s[hit].values, "local_median_m": med[hit].round(3).values,
                         "deviation_m": (s - med)[hit].round(3).values})


def flat_lines(g: pd.DataFrame) -> pd.DataFrame:
    """Runs of >= FLAT_MIN_DAYS consecutive calendar days with identical good readings."""
    s = g[["date", "level_m"]].reset_index(drop=True)
    brk = (s["level_m"] != s["level_m"].shift()) | (s["date"].diff().dt.days != 1)
    run = brk.cumsum()
    r = s.groupby(run).agg(start=("date", "min"), end=("date", "max"), n=("date", "size"), level_m=("level_m", "first"))
    r = r[r["n"] >= FLAT_MIN_DAYS]
    return r.assign(gauge_id=g["gauge_id"].iloc[0], start=r["start"].dt.strftime("%Y-%m-%d"),
                    end=r["end"].dt.strftime("%Y-%m-%d"))[["gauge_id", "start", "end", "n", "level_m"]]


def screen(manual: pd.DataFrame, stations: pd.DataFrame | None = None) -> dict:
    """{'shifts', 'spikes', 'flat_lines', 'coverage'} DataFrames for every gauge. Report only."""
    r = good_0800(manual)
    text = {} if stations is None else dict(zip(stations["gauge_id"].astype(str), stations.get("datum_changes", pd.Series(dtype=str)).astype(str)))
    sh, sp, fl, cov = [], [], [], []
    for gid, g in r.groupby("gauge_id", sort=True):
        g = g.reset_index(drop=True)
        found = screen_gauge(g, text.get(gid, ""))
        sh += found
        sp.append(spikes(g)); fl.append(flat_lines(g))
        cov.append({"gauge_id": gid, "good_0800_readings": int(len(g)), "first": f"{g['date'].min():%Y-%m-%d}",
                    "last": f"{g['date'].max():%Y-%m-%d}", "screened": bool(len(g) >= 2 * MIN_OBS), "suspected_shifts": len(found)})
    cols = ["gauge_id", "suspected_shift_month", "shift_m", "score", "sustained_3y", "shift_3y_m", "largest_daily_jump_near",
            "largest_daily_jump_m", "before_period", "before_n", "before_median_m", "before_p05_p95_m", "after_period", "after_n",
            "after_median_m", "after_p05_p95_m", "datum_reference_before", "datum_reference_after", "metadata_documents_change",
            "stations_csv_datum_changes", "classification"]
    return {"shifts": pd.DataFrame(sh, columns=cols),
            "spikes": pd.concat(sp, ignore_index=True) if sp else pd.DataFrame(),
            "flat_lines": pd.concat(fl, ignore_index=True) if fl else pd.DataFrame(),
            "coverage": pd.DataFrame(cov)}


def main(argv=None):
    ap = argparse.ArgumentParser(description="Report-only datum-shift screening of the validated Manual readings.")
    ap.add_argument("--out-dir", required=True)
    a = ap.parse_args(argv)
    from .. import observations
    from ..config import CWC_VALIDATED
    st = observations.status(CWC_VALIDATED)
    if not st["available"]:
        raise observations.ObservationsUnavailable(st["reason"])
    res = screen(observations._table(CWC_VALIDATED, "observations.csv"), observations._table(CWC_VALIDATED, "stations.csv"))
    out = pathlib.Path(a.out_dir).resolve()
    if "data" in out.parts and "cwc" in out.parts:
        raise SystemExit("refusing to write inside data/cwc: screening output is never part of the delivery")
    out.mkdir(parents=True, exist_ok=True)
    for k, df in res.items():
        df.to_csv(out / f"datum_screen_{k}.csv", index=False)
    print(json.dumps({"version": SCREEN_VERSION, **{k: int(len(v)) for k, v in res.items()}}, indent=2))


if __name__ == "__main__":
    main()
