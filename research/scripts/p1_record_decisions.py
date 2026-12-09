"""Part 1: record the approved Stage 5R decisions as new versioned artifacts. Earlier files are read only.
Outputs (stage6/data_versions):
  event_classification_v3.1.parquet  corrected v3: same classifications as stage5r v3, corrected version/approval metadata
  event_classification_v4.parquet    v3.1 + category-11 relabelling for the six-station events that meet both cat-11 criteria
  category11_assessment.csv          criterion-by-criterion check for the 19 events
  station_metadata_v2.csv            Stage 5 station types + the six approved reservoir types
  MANIFEST.json                      lineage, hashes, approval status and dates
"""
import hashlib, json, pathlib
import numpy as np, pandas as pd

DV = pathlib.Path("/home/claude/stage6/data_versions"); DV.mkdir(parents=True, exist_ok=True)
V1 = pathlib.Path("/home/claude/stage2/outputs/event_classification.parquet")
V2 = pathlib.Path("/home/claude/stage5/data_versions/event_classification_v2_APPROVED.parquet")
V3 = pathlib.Path("/home/claude/stage5r/data_versions/event_classification_v3_APPROVED.parquet")
REC = pathlib.Path("/home/claude/stage2/outputs/stage2_event_reconciliation.csv")
ST1 = pathlib.Path("/home/claude/stage5/outputs/station_types.csv")
SIX = pathlib.Path("/home/claude/stage5r/outputs/six_station_review_PROPOSED.csv")
SIXEV = pathlib.Path("/home/claude/stage5r/configs/six_station_evidence.json")
EXPECT = {V1: "573864a1cf1b67969d9d4f7b4df89c119ab8d061b6798e588b614c21431e4a81"}
def sha(p):
    d = hashlib.sha256(); d.update(pathlib.Path(p).read_bytes()); return d.hexdigest()
assert sha(V1) == EXPECT[V1]
m5 = json.load(open("/home/claude/stage5/data_versions/MANIFEST.json")); m5r = json.load(open("/home/claude/stage5r/data_versions/MANIFEST.json"))
assert sha(V2) == m5["v2_approved"]["sha256"] and sha(V3) == m5r["v3_approved"]["sha256"]
H = {"v1": sha(V1), "v2": sha(V2), "v3_original": sha(V3)}
log = []
def L(*a): s = " ".join(map(str, a)); print(s); log.append(s)

D_V2_APPROVED = "2026-11-26"          # Stage 5 brief, Part 1 (Stage 4 approval message)
D_V3_DECISION = "2026-11-26"          # Stage 5 review message, Decision 1 ("Approve the proposed classification v3")
D_STAGE5R = "2026-11-27"              # Stage 5R decisions message (approved in principle; terminology correction; Decision 3)

# ---------------- corrected v3 (v3.1) ----------------
v3 = pd.read_parquet(V3)
rec = pd.read_csv(REC, usecols=["EventID", "classification", "reason"]).rename(columns={"classification": "rc_class", "reason": "reason_v1"})
v31 = pd.DataFrame({"EventID": v3.EventID, "classification_v1": v3.classification_v1, "classification_v2": v3.classification_v2,
                    "classification_v3": v3.classification})
v31 = v31.merge(rec[["EventID", "reason_v1"]], on="EventID", how="left")
v31["reason_v1"] = v31.reason_v1.fillna("")
v31["reason_v2"] = np.where(v31.classification_v2 != v31.classification_v1,
                            np.where(v31.classification_v2 == "11_reservoir_threshold_invalid",
                                     "Stage 4 review: thresholds equal published reservoir FRL; readings above the physical maximum and/or held/rounded values (Nizam Sagar, Narayanpur).",
                                     "Stage 4 review: regulated reservoir storage level (Kadana); plausible readings but not a river flood."), "")
v31["reason_v3"] = np.where(v3.v3_change.values, v3.v3_reason.values, "")
v31["evidence_source_v3"] = np.where(v3.v3_change.values, v3.v3_evidence_source.values, "")
v31["station_type_at_v3"] = v3.station_type.values
v31["classification"] = v31.classification_v3
v31["last_changed_in"] = np.select([v31.classification_v3 != v31.classification_v2, v31.classification_v2 != v31.classification_v1], ["v3", "v2"], "v1")
v31["dataset_version"] = "v3.1"
assert (v31.classification == v3.classification).all()
L("v3.1: classifications identical to the original v3 file:", True, "| rows", len(v31), "| changed in v2:", int((v31.last_changed_in == 'v2').sum()), "| changed in v3:", int((v31.last_changed_in == 'v3').sum()))
v31.to_parquet(DV / "event_classification_v3.1.parquet")

# ---------------- category 11 assessment for the 19 six-station events ----------------
six = json.load(open(SIXEV))["stations"]
CRIT = {  # C1: thresholds equal published FRL/MWL. C2: readings shown NOT credible by a sourced physical bound, an official record or held values.
 "626": (True, True, "Peak 568.36 m is 70.8 m above the published MWL (497.58 m), more than the dam's whole height (56.4 m): physically impossible."),
 "705": (True, True, "Peak 191.56 m is 66.2 m above the published MWL (125.4 m) for a 70.5 m dam: the crest cannot be that far above MWL, so the level is physically impossible."),
 "913": (True, True, "Official CWC bulletin records the reservoir at 268.68 m (below FRL 269.75 m) on 27 Aug 2019, the day the INDOFLOODS event ends above FRL with a 308.21 m peak: readings contradicted by the official record."),
 "916": (True, True, "2020 readings (655.84-655.88 m) are 132 m above the published FTL for a 33 m dam (physically impossible), and the 2019 value 544.59 m is repeated in 8 events (held value)."),
 "485": (True, False, "Peak 284.36 m is 22.2 m above FRL, but no top-of-dam elevation or same-date official level was sourced; implausibility rests on inference (early-monsoon drawdown), not a sourced physical bound."),
 "786": (True, False, "Dry-season peaks of 288.54 and 289.50 m are 7-8 m above FRL for a 43 m dam; implausible but not shown to exceed the physical maximum, not held values, and no official same-date level was sourced."),
}
v31["gid"] = v31.EventID.str.extract(r"gauge-(\d+)-")[0]
rows = []
for g, (c1, c2, why) in CRIT.items():
    for eid in v31[v31.gid == g].EventID:
        rows.append(dict(EventID=eid, gid=g, station=six[g]["station"], current_class=v31.loc[v31.EventID == eid, "classification"].iloc[0],
                         C1_thresholds_equal_published_FRL_MWL=c1, C2_readings_not_credible_sourced=c2, evidence=why,
                         decision="relabel to 11_reservoir_threshold_invalid" if (c1 and c2) else "retain 4_threshold_datum_mismatch"))
A = pd.DataFrame(rows); A.to_csv(DV / "category11_assessment.csv", index=False)
assert len(A) == 19 and (A.current_class == "4_threshold_datum_mismatch").all()
L("category 11 assessment:\n" + A.groupby(["station", "decision"]).size().to_string())

# ---------------- v4 ----------------
v4 = v31.drop(columns=["gid", "dataset_version", "classification"]).copy()
rel = set(A[A.decision.str.startswith("relabel")].EventID)
v4["classification_v4"] = np.where(v4.EventID.isin(rel), "11_reservoir_threshold_invalid", v4.classification_v3)
v4["reason_v4"] = v4.EventID.map(dict(zip(A.EventID, A.evidence))).where(v4.EventID.isin(rel), "")
v4["evidence_source_v4"] = v4.EventID.map(lambda e: " | ".join(six[e.split("-")[2]]["sources"]) if e in rel else "")
v4["retained_reason_v4"] = v4.EventID.map(dict(zip(A.EventID, A.evidence))).where(v4.EventID.isin(set(A.EventID) - rel), "")
v4["classification"] = v4.classification_v4
v4["last_changed_in"] = np.where(v4.EventID.isin(rel), "v4", v31.last_changed_in)
v4["dataset_version"] = "v4"
v4.to_parquet(DV / "event_classification_v4.parquet")
L("v4: relabelled", len(rel), "events; retained", 19 - len(rel), "in category 4")
EXCL = {"1_confirmed_corruption", "2_recording_corruption_strong", "3_stage_discharge_inconsistent", "4_threshold_datum_mismatch", "10_implausible_duration",
        "11_reservoir_threshold_invalid", "12_reservoir_regulated_level"}
moved_in_or_out = (v4.classification_v3.isin(EXCL) != v4.classification_v4.isin(EXCL)).sum()
L("events whose excluded/included status changes from v3.1 to v4:", int(moved_in_or_out), "(must be 0)")
assert moved_in_or_out == 0

# ---------------- station metadata v2 ----------------
st = pd.read_csv(ST1, dtype={"gid": str}); s6 = pd.read_csv(SIX, dtype={"gid": str})
st2 = st.copy(); st2["station_type_v1"] = st.station_type; st2["metadata_version"] = "station_metadata_v2"; st2["changed_in"] = ""
for r in s6.itertuples():
    i = st2.index[st2.gid == r.gid][0]
    st2.loc[i, ["station_type", "basis", "justification", "sources", "confidence", "reviewed_in", "review_priority", "changed_in"]] = [
        r.proposed_type, "published reservoir levels matched to INDOFLOODS thresholds + CWC metadata + event behaviour (not the name)",
        r.assessment, r.sources, r.confidence, "stage5r; approved Stage 5R Decision 3 (" + D_STAGE5R + ")", "none", "station_metadata_v2"]
st2.loc[st2.changed_in == "", "changed_in"] = "station_metadata_v1 (stage5)"
st2.to_csv(DV / "station_metadata_v2.csv", index=False)
L("station types v1 -> v2:\n" + pd.concat([st.station_type.value_counts().rename("v1"), st2.station_type.value_counts().rename("v2")], axis=1).fillna(0).astype(int).to_string())

# ---------------- manifest ----------------
man = {
 "_note": "Lineage of event classifications and station metadata. All earlier files are preserved unchanged; their hashes were verified before writing.",
 "event_classification": {
  "v1": {"path": str(V1), "sha256": H["v1"], "status": "frozen (Stage 2 rules)", "date": "Stage 2"},
  "v2": {"path": str(V2), "sha256": H["v2"], "status": "approved", "approved_on": D_V2_APPROVED, "approved_by": "user, Stage 5 brief Part 1",
         "changes": "51 events -> 11 (Nizam Sagar, Narayanpur); 3 -> 12 (Kadana)"},
  "v3_original_audit_artifact": {"path": str(V3), "sha256": H["v3_original"], "status": "SUPERSEDED by v3.1 - kept unchanged as an audit artifact",
         "created_on": D_V3_DECISION, "terminology_issue": "The file name and its classification_version column ('v3_approved') label every one of 4,548 rows as a v3 approval, although only 5 rows changed in v3; the manifest recorded no approval dates and the 'APPROVED' label was applied before the user's confirmation that the decision was final. Classifications themselves are correct and identical to v3.1."},
  "v3.1": {"path": str(DV / "event_classification_v3.1.parquet"), "sha256": sha(DV / "event_classification_v3.1.parquet"),
           "status": "approved", "decision_dates": {"approved_in_stage5_review": D_V3_DECISION, "approved_in_principle_with_terminology_correction": D_STAGE5R},
           "changes_vs_v2": "Panam (175) x3, Mettur (877) x1, Bhadra (367) x1 -> 12_reservoir_regulated_level; Akhuapada (694) unchanged",
           "correction": "Metadata only: per-row lineage (classification_v1/v2/v3, reasons, evidence, last_changed_in), dataset_version 'v3.1', dated approval record. No classification differs from the original v3 file.",
           "caveat": "All 5 changed events start 2018-2019 (already-used 2016-2020 test period); no performance improvement is claimed. Frozen Stage 3 classifier not retrained or modified."},
  "v4": {"path": str(DV / "event_classification_v4.parquet"), "sha256": sha(DV / "event_classification_v4.parquet"),
         "status": "applied under the conditional approval in Stage 5R Decision 3 ('if it is appropriate, relabel'); for confirmation at review", "date": D_STAGE5R,
         "changes_vs_v3.1": f"{len(rel)} events 4_threshold_datum_mismatch -> 11_reservoir_threshold_invalid (Ujani 1, Rengali u/s 1, Srisailam 1, Singur 13); 3 events retained in category 4 (Indirasagar 1, Mahi 2) because criterion C2 is not established from sourced evidence",
         "effect": "None on any dataset or metric: all 19 events were excluded before and remain excluded (both categories are exclusion categories). Frozen training/validation/test sets unchanged.",
         "assessment": str(DV / "category11_assessment.csv")}},
 "station_metadata": {
  "v1": {"path": str(ST1), "sha256": sha(ST1), "status": "Stage 5 (in force until v2)", "counts": st.station_type.value_counts().to_dict()},
  "v2": {"path": str(DV / "station_metadata_v2.csv"), "sha256": sha(DV / "station_metadata_v2.csv"), "status": "approved", "approved_on": D_STAGE5R,
         "approved_by": "user, Stage 5R decisions Decision 3", "changes": "485, 626, 705, 786, 913, 916: unknown -> reservoir", "counts": st2.station_type.value_counts().to_dict()}},
}
json.dump(man, open(DV / "MANIFEST.json", "w"), indent=1)
for p, h in ((V1, H["v1"]), (V2, H["v2"]), (V3, H["v3_original"])): assert sha(p) == h
L("earlier artifacts re-verified unchanged")
(pathlib.Path("/home/claude/stage6/logs/p1_record_decisions.log")).write_text("\n".join(log) + "\n")
