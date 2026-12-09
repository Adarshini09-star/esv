"""Build the shared feature table keyed by (gauge_id, issue_time).

    python -m backend.forecast.pipeline.build --start 1991-01-02 --end 2023-12-31 --out data/derived/forecast_features.parquet

Every output row carries provenance columns. Columns outside the feature dictionary are refused. River-level columns are
present (contract) but empty, with prov_level = "unavailable", until a validated CWC delivery exists.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from .. import feature_dictionary as FD
from ..config import ARTIFACTS, IPED_PATH, IST, ISSUE_TIME_OF_DAY_IST, RAIN_LAG_DAYS
from .calendar import calendar_features
from .levels import LEVEL_COLUMNS
from .rainfall import load_iped, rainfall_features

KEY = ["gauge_id", "issue_date", "issue_time"]
PROV = ["prov_rainfall", "prov_rainfall_window", "prov_static", "prov_station", "prov_level", "prov_built_at"]


def issue_time_utc(issue_date: pd.Series) -> pd.Series:
    local = pd.to_datetime(issue_date).dt.normalize() + pd.Timedelta(hours=ISSUE_TIME_OF_DAY_IST.hour, minutes=ISSUE_TIME_OF_DAY_IST.minute)
    return local.dt.tz_localize(IST).dt.tz_convert("UTC")


def assemble(issue: pd.DataFrame, iped: pd.DataFrame, static: pd.DataFrame, station: pd.DataFrame,
             iped_label: str = "IPED", built_at: str | None = None) -> pd.DataFrame:
    built_at = built_at or datetime.now(timezone.utc).isoformat(timespec="seconds")
    out = rainfall_features(iped, issue[["gauge_id", "issue_date"]])
    out["issue_time"] = issue_time_utc(out["issue_date"])
    out = pd.concat([out, calendar_features(out["issue_date"])], axis=1)
    out = out.merge(static, on="gauge_id", how="left").merge(station, on="gauge_id", how="left")
    for c in LEVEL_COLUMNS:                                       # contract columns: empty until CWC data is validated
        out[c] = np.nan if c != "level_quality_worst_30d" else "missing"
    out["level_obs_time"] = None
    out["prov_rainfall"] = iped_label
    out["prov_rainfall_window"] = out["iped_latest_day_used"].dt.strftime(f"IPED days up to %Y-%m-%d (D-{RAIN_LAG_DAYS})")
    out["prov_static"] = "INDOFLOODS catchment_characteristics (backend/forecast/artifacts/static_features.csv)"
    out["prov_station"] = "backend/research/data/stations.csv"
    out["prov_level"] = "unavailable: CWC observations not received"
    out["prov_built_at"] = built_at
    out = out.drop(columns=["iped_latest_day_used"])
    check_columns(out)
    return out


def check_columns(df: pd.DataFrame) -> None:
    allowed = set(KEY) | set(PROV) | set(FD.BY_NAME)
    extra = [c for c in df.columns if c not in allowed]
    if extra:
        raise ValueError(f"Columns not in the feature dictionary: {extra}")
    bad = [c for c in df.columns if c in FD.FORBIDDEN_FEATURES]
    if bad:
        raise ValueError(f"Forbidden (outcome-derived) columns: {bad}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", default="1991-01-02"); ap.add_argument("--end", default="2023-12-31")
    ap.add_argument("--iped", default=str(IPED_PATH)); ap.add_argument("--out", required=True)
    ap.add_argument("--monsoon-only", action="store_true")
    a = ap.parse_args()
    iped = load_iped(a.iped)
    static = pd.read_csv(ARTIFACTS / "static_features.csv", dtype={"gauge_id": str})
    station = pd.read_csv(ARTIFACTS / "station_features.csv", dtype={"gauge_id": str})
    dates = pd.date_range(a.start, a.end, freq="D")
    if a.monsoon_only:
        dates = dates[dates.month.isin([6, 7, 8, 9])]
    issue = pd.MultiIndex.from_product([sorted(iped["gauge_id"].unique()), dates], names=["gauge_id", "issue_date"]).to_frame(index=False)
    h = hashlib.sha256(pathlib.Path(a.iped).read_bytes()).hexdigest()[:16]
    df = assemble(issue, iped, static, station, iped_label=f"IPED daily catchment rainfall (sha256 {h})")
    out = pathlib.Path(a.out); out.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(out, index=False)
    summary = {"rows": len(df), "gauges": int(df.gauge_id.nunique()), "issue_dates": [a.start, a.end],
               "rain_10d_missing_share": float(df["rain_10d_mm"].isna().mean()), "iped_sha256_prefix": h}
    out.with_suffix(".summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
