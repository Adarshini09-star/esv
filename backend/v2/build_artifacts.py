"""Build the V2 exceedance-model artifacts used by the TerraSense backend (run once; provenance record).

    python -m backend.v2.build_artifacts <path-to-TERRASENSE_MEMBER2_STAGE1_HANDOVER>

Copies the UNMODIFIED trained model (TRAINING_ARTIFACTS/models/v2/xgb_temporal.pkl) and the saved preprocessing
parameters (TRAINING_ARTIFACTS/splits/v2/v2_meta.json), and extracts from the handover's own tables:
  * feature_order.json      the 170 training columns in the exact order of X_train_a.parquet
  * station_profiles.csv    per gauge: the 108 static training-schema values (constant within every gauge; verified),
                            gauge start date (metadata_indofloods.csv), name, river, warning/danger level (context only,
                            never model inputs), the station's recorded flag_target_extreme, and data-quality cautions
  * historical_events.csv   the 4,538 INDOFLOODS events used by V2: date, T1d-T10d, split, recorded flag, observed levels
  * reference_predictions.csv  the handover's saved predictions for the 1,289 validation and test events (exactness check)
  * MANIFEST.json           source paths, SHA-256 of every input and output
Nothing is re-fitted, re-trained or re-estimated here. The script stops if any check fails.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import shutil
import sys

import numpy as np
import pandas as pd

OUT = pathlib.Path(__file__).resolve().parent / "artifacts"
STATIC_DYNAMIC = {f"T{i}d" for i in range(1, 11)} | {
    "flood_month", "flood_year", "flood_season", "gauge_data_age_days", "flag_target_extreme", "flag_age_negative",
    "flag_precip_zero_T1d", "flag_precip_extreme_T10d", "flag_precip_non_monotonic"}


def sha(p: pathlib.Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main(root: pathlib.Path) -> None:
    ta = root / "TRAINING_ARTIFACTS"
    src = {
        "model": ta / "models/v2/xgb_temporal.pkl",
        "v2_meta": ta / "splits/v2/v2_meta.json",
        "X_train_a": ta / "splits/v2/X_train_a.parquet",
        "model_ready": ta / "splits/indofloods_model_ready.parquet",
        "metadata": root / "ORIGINAL_INDOFLOODS/raw/metadata_indofloods.csv",
        "v2_metrics": ta / "evaluation/v2/v2_metrics.json",
        "training_script": ta / "training_scripts/phase_v2_train.py",
        "pred_val_a": ta / "predictions/v2/predictions_val_a.parquet",
        "pred_test_a": ta / "predictions/v2/predictions_test_a.parquet",
    }
    for k, p in src.items():
        assert p.exists(), f"missing {k}: {p}"
    OUT.mkdir(parents=True, exist_ok=True)

    meta = json.loads(src["v2_meta"].read_text())
    a = meta["split_a"]
    cols = list(pd.read_parquet(src["X_train_a"]).columns)
    assert len(cols) == a["n_features"] == 170 and a["n_numeric"] == 119 and a["n_ohe"] == 51

    df = pd.read_parquet(src["model_ready"])
    assert len(df) == 4538
    md = pd.read_csv(src["metadata"])

    # ---- static values: constant within every gauge (checked), taken from the training table itself
    numeric = list(a["train_medians"])
    cats = list(a["ohe_categories"])
    static = [c for c in numeric + cats if c not in STATIC_DYNAMIC]
    assert len(static) == 108, len(static)
    nun = df.groupby("GaugeID")[static].nunique(dropna=False).max()
    assert (nun <= 1).all(), f"static feature varies within a gauge: {nun[nun > 1].to_dict()}"
    prof = df.groupby("GaugeID")[static].first()

    # ---- gauge start date from metadata; must reproduce gauge_data_age_days for every event
    md = md.set_index("GaugeID")
    start = pd.to_datetime(md["Start_date"])
    age = (df["Start Date"] - df["GaugeID"].map(start)).dt.days
    assert (age.values == df["gauge_data_age_days"].values).all(), "gauge start date does not reproduce gauge_data_age_days"

    # ---- recorded flag_target_extreme per gauge (target-derived in training; see README)
    fl = df.groupby("GaugeID")["flag_target_extreme"].agg(["min", "max"])
    exc = df["Peak Flood Level (m)"] - df["Warning Level"]
    emin = exc.groupby(df["GaugeID"]).min()

    p = prof.copy()
    p.insert(0, "gauge_start_date", start.reindex(p.index).dt.strftime("%Y-%m-%d"))
    p.insert(0, "warning_level_m", md["Warning Level"].reindex(p.index))
    p.insert(1, "danger_level_m", md["Danger Level"].reindex(p.index))
    p.insert(0, "river", md["River Name/ Tributory/ SubTributory"].reindex(p.index))
    p.insert(0, "station_name", md["Station"].reindex(p.index))
    p["station_flag_target_extreme"] = np.where(fl["min"] == fl["max"], fl["min"].astype(int).astype(str), "varies")
    p["min_recorded_exceedance_m"] = emin.round(4)
    p["datum_caution"] = emin > 2.0            # smallest recorded event already >2 m above warning (Stage 1 audit rule)
    p["n_events"] = df.groupby("GaugeID").size()
    p.index.name = "GaugeID"
    p.to_csv(OUT / "station_profiles.csv")

    ev = pd.DataFrame({
        "EventID": df["EventID"], "GaugeID": df["GaugeID"], "start_date": df["Start Date"].dt.strftime("%Y-%m-%d"),
        **{f"T{i}d": df[f"T{i}d"] for i in range(1, 11)},
        "flag_target_extreme": df["flag_target_extreme"].astype(int),
        "split": df["split"], "peak_flood_level_m": df["Peak Flood Level (m)"], "warning_level_m": df["Warning Level"],
        "danger_level_m": df["Danger Level"], "exceedance_m": exc.round(6),
    })
    ev.to_csv(OUT / "historical_events.csv", index=False)

    # the handover's own saved xgb_temporal predictions (validation + test): the reference the backend must reproduce
    ref = pd.concat([pd.read_parquet(src["pred_val_a"]).assign(split="val"), pd.read_parquet(src["pred_test_a"]).assign(split="test")])
    ref = ref[["EventID", "split", "Exceedance (m)", "xgb_pred"]].rename(columns={"Exceedance (m)": "exceedance_m", "xgb_pred": "saved_xgb_pred"})
    assert len(ref) == 1289 and ref.EventID.isin(df.EventID).all()
    ref.to_csv(OUT / "reference_predictions.csv", index=False, float_format="%.17g")

    (OUT / "feature_order.json").write_text(json.dumps(cols, indent=1) + "\n")
    shutil.copyfile(src["v2_meta"], OUT / "v2_meta.json")
    shutil.copyfile(src["model"], OUT / "xgb_temporal.pkl")
    shutil.copyfile(src["v2_metrics"], OUT / "v2_metrics.json")

    manifest = {
        "model": "V2 exceedance regression, XGBoost, temporal split A (train < 2010), selected on validation MAE",
        "target": meta["target"], "units": "metres", "seed": meta["seed"],
        "excluded_from_features": meta["excluded_from_features"],
        "sources": {k: {"path": str(v.relative_to(root)), "sha256": sha(v)} for k, v in src.items()},
        "outputs": {f.name: sha(f) for f in sorted(OUT.iterdir()) if f.name != "MANIFEST.json"},
        "checks": ["static features constant within every gauge (108)", "gauge start date reproduces gauge_data_age_days (4,538/4,538)",
                   "model file byte-identical to the handover (sha256 equal)"],
        "built_from": "TERRASENSE_MEMBER2_STAGE1_HANDOVER (Member 1 for Member 2)",
    }
    assert manifest["outputs"]["xgb_temporal.pkl"] == manifest["sources"]["model"]["sha256"]
    (OUT / "MANIFEST.json").write_text(json.dumps(manifest, indent=1) + "\n")
    print("V2 artifacts written to", OUT)
    print(" stations:", len(p), "| datum caution:", int(p["datum_caution"].sum()),
          "| flag varies:", int((p["station_flag_target_extreme"] == "varies").sum()), "| events:", len(ev))


if __name__ == "__main__":
    main(pathlib.Path(sys.argv[1]).resolve())
