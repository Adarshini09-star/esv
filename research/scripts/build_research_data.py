"""Assemble the versioned research data the Stage 6 backend serves. Every column comes from a named source; nothing is
invented. Earlier-stage files are read only. Output: stage6/app/backend/research/data/ (+ manifest with hashes).

Sources
  events    raw INDOFLOODS flood events (observed: dates, levels, thresholds, published flood type)
            + stage6 event_classification_v4 (data-quality category)
            + stage3 events_prepared (frozen model inputs: EM-Earth windows, season, leakage-safe station history, split)
  stations  stage6 station_metadata_v2 (approved types + evidence) + CWC/INDOFLOODS gauge inventory (location, thresholds)
  model     stage5 reconstructed LR set C (byte-identical copy; identical to the approved Stage 3 model)
"""
import hashlib, json, pathlib, shutil, sys
import numpy as np, pandas as pd

S6 = pathlib.Path("/home/claude/stage6"); OUT = S6 / "app" / "backend" / "research" / "data"; OUT.mkdir(parents=True, exist_ok=True)
RAW = pathlib.Path("/home/claude/member2/raw/TERRASENSE_MEMBER2_STAGE1_HANDOVER/ORIGINAL_INDOFLOODS/raw")
PREP = pathlib.Path("/home/claude/stage3/outputs/events_prepared.parquet"); PREP_SHA = "ab657c351e36296f28840a617814023d00183041e422f855d96f9d9ea767ce8e"
V4 = S6 / "data_versions" / "event_classification_v4.parquet"; STM = S6 / "data_versions" / "station_metadata_v2.csv"
INV = pathlib.Path("/home/claude/indofloods/raw/TERRASENSE_MEMBER1_FINAL_HANDOVER/CWC/indofloods_cwc_gauge_inventory.csv")
MODEL = pathlib.Path("/home/claude/stage5/outputs/lr_setC_reconstructed.joblib"); CARD = pathlib.Path("/home/claude/stage5/outputs/model_card_reconstruction.json")
sys.path.insert(0, "/home/claude/stage3/scripts")
from s3_common import station_mapping  # noqa: E402

def sha(p): return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
assert sha(PREP) == PREP_SHA
EXCLUDED = {"1_confirmed_corruption", "2_recording_corruption_strong", "3_stage_discharge_inconsistent", "4_threshold_datum_mismatch",
            "10_implausible_duration", "11_reservoir_threshold_invalid", "12_reservoir_regulated_level"}
CLASS_TEXT = {
 "0_plausible": "Plausible record", "5_valid_hydrological_extreme": "Valid hydrological extreme (supported by discharge)",
 "6_plausible_unverified": "Plausible, not independently verified", "7_isolated_jump_unverified": "Isolated large exceedance, not verified",
 "8_suspect_period_not_jump": "Same gauge/period as a 2012 corrupted cluster, level plausible", "9_geographic_extreme_or_flag_only": "Quality flag only; level ordinary",
 "1_confirmed_corruption": "Excluded: confirmed recording corruption", "2_recording_corruption_strong": "Excluded: strong evidence of recording corruption (2012 cluster)",
 "3_stage_discharge_inconsistent": "Excluded: level inconsistent with discharge at the same gauge", "4_threshold_datum_mismatch": "Excluded: level series and threshold do not share a reference",
 "10_implausible_duration": "Excluded: stage above warning for over a year", "11_reservoir_threshold_invalid": "Excluded: reservoir gauge, thresholds are operating levels and readings are not credible",
 "12_reservoir_regulated_level": "Excluded from river-flood statistics: regulated reservoir storage level"}

fe = pd.read_csv(RAW / "floodevents_indofloods.csv", parse_dates=["Start Date", "End Date", "Peak FL Date"])
fe["GaugeID"] = fe.EventID.str.rsplit("-", n=1).str[0]
fe = fe.merge(pd.read_csv(RAW / "metadata_indofloods.csv")[["GaugeID", "Warning Level", "Danger Level"]], on="GaugeID", how="left")
assert fe["Warning Level"].notna().all()
v4 = pd.read_parquet(V4)[["EventID", "classification", "classification_v1", "last_changed_in"]]
prep = pd.read_parquet(PREP)
FEAT = [f"T{k}d" for k in range(1, 11)] + ["month_sin", "month_cos", "rain_zero_T1d", "hist_median_ex", "hist_n_prior", "hist_severe_rate"]
P = prep[["EventID", "station_group", "split", "clf_eligible", "flood_month", "hist_n_prior_severe", "hist_fallback"] + FEAT]
ev = fe.merge(v4, on="EventID", how="left").merge(P.drop(columns="station_group"), on="EventID", how="left")
assert ev.classification.notna().all()
ev["gauge_id"] = ev.EventID.str.extract(r"gauge-(\d+)-")[0]
ev["event_id"] = ev.EventID.str.replace("INDOFLOODS-gauge-", "", regex=False)
SM = station_mapping(); SM["gid"] = SM.GaugeID.str.replace("INDOFLOODS-gauge-", ""); SM["grp"] = SM.station_group.str.replace("INDOFLOODS-gauge-", "")
alias = dict(zip(SM.gid, SM.grp)); alias_rule = dict(zip(SM.gid, SM.grouping_rule))
ev["station_group"] = ev.gauge_id.map(alias)
assert ev.station_group.notna().all()
assert (ev.dropna(subset=["split"]).apply(lambda r: "INDOFLOODS-gauge-" + r.station_group, axis=1) == P.set_index("EventID").loc[ev.dropna(subset=["split"]).EventID, "station_group"].values).all()
ev["danger_level_m"] = ev["Danger Level"]; ev["warning_level_m"] = ev["Warning Level"]; ev["peak_level_m"] = ev["Peak Flood Level (m)"]
ev["severe"] = np.where(ev.danger_level_m.isna(), np.nan, (ev.peak_level_m >= ev.danger_level_m).astype(float))
chk = ev.dropna(subset=["severe"]); assert ((chk["Flood Type"] == "Severe Flood") == (chk.severe == 1)).all(), "severe definition disagrees with publisher"
ev["excluded"] = ev.classification.isin(EXCLUDED)
ev["classification_text"] = ev.classification.map(CLASS_TEXT)
ev["model_period"] = ev.split.map({"train": "train_before_2010", "val": "validation_2010_2015", "test": "test_2016_2020"}).fillna("not_in_model_data")
keep = ["event_id", "EventID", "gauge_id", "station_group", "Start Date", "End Date", "Peak FL Date", "Event Duration (days)", "peak_level_m",
        "warning_level_m", "danger_level_m", "Peak Discharge Q (cumec)", "Flood Type", "severe", "classification", "classification_v1",
        "last_changed_in", "classification_text", "excluded", "model_period", "clf_eligible", "flood_month", "hist_n_prior_severe", "hist_fallback"] + FEAT
E = ev[keep].rename(columns={"Start Date": "start_date", "End Date": "end_date", "Peak FL Date": "peak_date", "Event Duration (days)": "duration_days",
                             "Peak Discharge Q (cumec)": "peak_discharge_cumec", "Flood Type": "flood_type_published"})
for c in ("start_date", "end_date", "peak_date"): E[c] = E[c].dt.strftime("%Y-%m-%d")
E.to_csv(OUT / "events.csv", index=False)

st = pd.read_csv(STM, dtype={"gid": str}); inv = pd.read_csv(INV); inv["gid"] = inv.GaugeID.str.replace("INDOFLOODS-gauge-", "")
S = st.merge(inv[["gid", "Latitude", "Longitude", "Basin_Harmonized", "Historical_End_Date"]], on="gid", how="left")
S["station_group"] = S.gid.map(alias); S["grouping_rule"] = S.gid.map(alias_rule)
S = S.rename(columns={"gid": "gauge_id", "Station": "station_name", "River": "river", "State": "state", "Latitude": "latitude", "Longitude": "longitude",
                      "Basin_Harmonized": "basin", "record_start": "record_start", "Historical_End_Date": "record_end",
                      "basis": "type_basis", "justification": "type_justification", "sources": "type_sources", "confidence": "type_confidence"})
S = S[["gauge_id", "station_group", "station_name", "river", "basin", "state", "latitude", "longitude", "station_type", "station_type_v1", "type_basis",
       "type_justification", "type_sources", "type_confidence", "grouping_rule", "warning_m", "danger_m", "streamflow_entries", "level_entries", "record_start", "record_end"]]
S.to_csv(OUT / "stations.csv", index=False)

(OUT / "model").mkdir(exist_ok=True); shutil.copyfile(MODEL, OUT / "model" / "lr_setC_frozen.joblib")
assert sha(MODEL) == sha(OUT / "model" / "lr_setC_frozen.joblib")
card = json.load(open(CARD))
man = {"built_by": "stage6/scripts/build_research_data.py", "dataset": "INDOFLOODS (Kuntla & Saharia 2025, IIT Delhi; academic use) flood events as published (event start dates 1965-2020)",
       "files": {"events.csv": {"sha256": sha(OUT / "events.csv"), "rows": len(E)}, "stations.csv": {"sha256": sha(OUT / "stations.csv"), "rows": len(S)},
                 "model/lr_setC_frozen.joblib": {"sha256": sha(OUT / "model" / "lr_setC_frozen.joblib"), "source": str(MODEL), "source_sha256": sha(MODEL)}},
       "sources": {"raw_events": {"path": str(RAW / "floodevents_indofloods.csv"), "sha256": sha(RAW / "floodevents_indofloods.csv")},
                   "classification_v4": {"path": str(V4), "sha256": sha(V4)}, "station_metadata_v2": {"path": str(STM), "sha256": sha(STM)},
                   "model_inputs": {"path": str(PREP), "sha256": PREP_SHA}, "gauge_inventory": {"path": str(INV), "sha256": sha(INV)}},
       "model": {"frozen_key": card["frozen_key"], "params": card["params"], "features": card["features"], "n_train": card["n_train"],
                 "training_population": {"river": 3595, "unknown_type": 137}, "identity_check": "reproduced all 384 saved Stage 3 predictions exactly (max |diff| = 0.0)",
                 "not": "not retrained, retuned, recalibrated or replaced"},
       "excluded_categories": sorted(EXCLUDED)}
json.dump(man, open(OUT / "manifest.json", "w"), indent=1)
print(f"events {len(E)} (excluded {int(E.excluded.sum())}), stations {len(S)}; types {S.station_type.value_counts().to_dict()}")
print("events with model inputs:", int(E.hist_severe_rate.notna().sum()), "; missing rainfall:", int(E[[f'T{k}d' for k in range(1, 11)]].isna().any(axis=1).sum()))
