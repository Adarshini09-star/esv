"""Build backend/forecast/artifacts/ from the handover sources. Read-only on every source.

    python -m backend.forecast.build_artifacts --catchment <M2>/ORIGINAL_INDOFLOODS/raw/catchment_characteristics_indofloods.csv \
                                               --metadata <M2>/ORIGINAL_INDOFLOODS/raw/metadata_indofloods.csv \
                                               --iped <M1>/IPED/iped_daily_catchment.parquet

Outputs (small, committed with the app; the large IPED file is not):
  static_features.csv       selected catchment attributes (feature_dictionary.STATIC), nothing imputed
  station_features.csv      station features (feature_dictionary.STATION)
  station_catalog.csv       per gauge: names, groups, sub-basin, datum and regulation flags, IPED coverage, holdouts
  datum_suspect_events.csv  the Phase 1 audit's 170 datum-suspect events
  event_frequency.csv       gauge x month historical event frequency (full record; descriptive)
  iped_coverage.json        IPED date range, per-gauge coverage and file hash
  feature_dictionary.json   the feature dictionary as data
  MANIFEST.json             source and output hashes, build checks
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
from dataclasses import asdict
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from . import feature_dictionary as FD
from .baselines import LABEL, event_frequency_table
from .config import ARTIFACTS, ROOT
from .pipeline.rainfall import load_iped
from .pipeline.static import static_table
from .pipeline.station import station_table
from .splits import gauge_flags, holdout_groups, subbasin

STATIONS = ROOT / "backend/research/data/stations.csv"
EVENTS = ROOT / "backend/research/data/events.csv"
V2_PROFILES = ROOT / "backend/v2/artifacts/station_profiles.csv"
V2_EVENTS = ROOT / "backend/v2/artifacts/historical_events.csv"


def sha(p) -> str:
    return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--catchment", required=True); ap.add_argument("--metadata", required=True); ap.add_argument("--iped", required=True)
    ap.add_argument("--out", default=str(ARTIFACTS))
    a = ap.parse_args(argv)
    out = pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True)
    checks = {}

    static = static_table(a.catchment, a.metadata)
    assert len(static) == 155 and static["gauge_id"].is_unique
    static.to_csv(out / "static_features.csv", index=False)
    checks["static_columns"] = len(static.columns) - 1

    stations = pd.read_csv(STATIONS, dtype={"gauge_id": str})
    station = station_table(STATIONS)
    station.to_csv(out / "station_features.csv", index=False)
    assert set(station["gauge_id"]) == set(static["gauge_id"])

    profiles = pd.read_csv(V2_PROFILES, dtype={"GaugeID": str}); v2ev = pd.read_csv(V2_EVENTS, dtype={"GaugeID": str, "EventID": str})
    flags = gauge_flags(station, profiles, v2ev)
    checks["datum_suspect_gauges"] = len(flags.datum_suspect_gauges); checks["datum_suspect_events"] = len(flags.datum_suspect_events)
    checks["regulated_gauges"] = len(flags.regulated_gauges)
    assert checks["datum_suspect_gauges"] == 11 and checks["datum_suspect_events"] == 170, checks
    pd.DataFrame({"EventID": sorted(flags.datum_suspect_events)}).to_csv(out / "datum_suspect_events.csv", index=False)

    iped = load_iped(a.iped)
    cov = iped.groupby("gauge_id").agg(iped_first=("date", "min"), iped_last=("date", "max"), iped_days=("date", "nunique"),
                                       iped_rain_missing_days=("pcp_mean_mm", lambda s: int(s.isna().sum())),
                                       iped_missing_area_fraction=("missing_area_fraction", "mean")).reset_index()
    events = pd.read_csv(EVENTS, dtype={"gauge_id": str})
    ev_in = events[(pd.to_datetime(events["start_date"]) >= "1991-01-11") & (pd.to_datetime(events["start_date"]) <= "2020-12-31")]
    latest = ev_in.groupby("gauge_id")["start_date"].max().rename("latest_event_1991_2020")

    cat = stations[["gauge_id", "station_name", "river", "basin", "state", "station_type", "station_group", "warning_m", "danger_m",
                    "record_start", "record_end"]].copy()
    cat["station_group"] = cat["station_group"].astype(str)
    cat["sub_basin"] = subbasin(stations)
    cat["is_regulated"] = cat["gauge_id"].isin(flags.regulated_gauges).astype(int)
    cat["stage_only"] = station.set_index("gauge_id").loc[cat["gauge_id"], "stage_only"].values
    cat["datum_suspect"] = cat["gauge_id"].isin(flags.datum_suspect_gauges).astype(int)
    hg = holdout_groups(cat["station_group"]); hs = holdout_groups(cat["sub_basin"])
    cat["holdout_unseen_gauge"] = cat["station_group"].isin(hg).astype(int)
    cat["holdout_unseen_subbasin"] = cat["sub_basin"].isin(hs).astype(int)
    cat = cat.merge(cov, on="gauge_id", how="left").merge(latest, on="gauge_id", how="left")
    for c in ("iped_first", "iped_last"):
        cat[c] = pd.to_datetime(cat[c]).dt.strftime("%Y-%m-%d")
    cat.to_csv(out / "station_catalog.csv", index=False)
    g562 = cat.set_index("gauge_id").loc[["562", "636"], ["station_group", "holdout_unseen_gauge", "sub_basin"]]
    assert g562["station_group"].nunique() == 1 and g562["holdout_unseen_gauge"].nunique() == 1 and g562["sub_basin"].nunique() == 1
    checks["holdout_unseen_gauge_stations"] = int(cat["holdout_unseen_gauge"].sum())
    checks["holdout_unseen_subbasin_stations"] = int(cat["holdout_unseen_subbasin"].sum())
    checks["sub_basins"] = int(cat["sub_basin"].nunique())

    ef = event_frequency_table(events[["gauge_id", "start_date"]], stations[["gauge_id", "record_start", "record_end"]])
    ef.to_csv(out / "event_frequency.csv", index=False)
    checks["event_frequency_events_counted"] = int(ef["events_started"].sum())

    coverage = {"source": "IPED daily catchment rainfall (Peringiyil et al., 2025, Scientific Data 12, 333)",
                "first_day": str(iped["date"].min().date()), "last_day": str(iped["date"].max().date()),
                "gauges": int(iped["gauge_id"].nunique()), "rows": int(len(iped)),
                "file_sha256": sha(a.iped), "catchments_missing_area_over_half": int((cov["iped_missing_area_fraction"] > 0.5).sum())}
    (out / "iped_coverage.json").write_text(json.dumps(coverage, indent=2))

    (out / "feature_dictionary.json").write_text(json.dumps({
        "features": [asdict(f) for f in FD.FEATURES], "excluded_static": FD.EXCLUDED_STATIC,
        "forbidden": FD.FORBIDDEN_FEATURES, "event_frequency_label": LABEL}, indent=2, ensure_ascii=False))

    manifest = {"built_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "sources": {"catchment": {"path": a.catchment, "sha256": sha(a.catchment)}, "metadata": {"path": a.metadata, "sha256": sha(a.metadata)}, "iped": {"path": a.iped, "sha256": coverage["file_sha256"]},
                            "stations": {"path": str(STATIONS.relative_to(ROOT)), "sha256": sha(STATIONS)},
                            "events": {"path": str(EVENTS.relative_to(ROOT)), "sha256": sha(EVENTS)},
                            "v2_station_profiles (read only)": {"path": str(V2_PROFILES.relative_to(ROOT)), "sha256": sha(V2_PROFILES)},
                            "v2_historical_events (read only)": {"path": str(V2_EVENTS.relative_to(ROOT)), "sha256": sha(V2_EVENTS)}},
                "outputs": {p.name: sha(p) for p in sorted(out.iterdir()) if p.is_file() and p.name != "MANIFEST.json"},
                "checks": checks}
    (out / "MANIFEST.json").write_text(json.dumps(manifest, indent=2))
    print(json.dumps(checks, indent=2))


if __name__ == "__main__":
    main()
