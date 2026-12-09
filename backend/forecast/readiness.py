"""Task-specific training readiness. Nothing here trains a model or makes a prediction: it counts the labels and
targets that a validated CWC delivery can support, using the same rules as labels.py, and checks them against
documented minimum requirements (docs/forecast/TRAINING_READINESS.md).

Two states are kept apart:
  A. observation availability  - observations.status(): the delivery passed validation and its hashes still match.
  B. training readiness        - this module: per task (occurrence classification, river-level regression) and per
                                 horizon (24 h, 48 h), whether the validated observations support that task.
Validated observations do not imply B. A dataset can meet one task's requirements and not the other's.

Statuses (one per task and horizon)
  no_observations                   no validated, hash-intact, real delivery
  blocked                           at least one requirement is not met (listed)
  requirements_met_pending_review   every documented minimum is met; the team must still review the reported class
                                    counts and coverage and record its decision. training_approved is always False:
                                    code never approves training.

Counting rules
  - The sample unit is (gauge_id, issue day D) with issue time 08:00 IST on D (config.ISSUE_TIME_OF_DAY_IST) and window (t, t + H].
  - Occurrence: positive / negative / unknown exactly as labels.occurrence_label (a unit test checks agreement sample
    by sample). Unknown is reported separately and never counted as either class.
  - River level: the scheduled 08:00 pairs of targets.scheduled_pairs (next scheduled 08:00 Manual reading, exact
    calendar-date join). No window maximum is computed anywhere in readiness.
  - Independent episodes: positive samples of one physical station (station_group) whose windows overlap or touch
    (issue days at most H/24 days apart) share observations and form one episode.
  - Test fixtures never count: their readiness is always blocked.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .config import ARTIFACTS, HORIZONS_H, ISSUE_TIME_OF_DAY_IST

ISSUE_OFFSET = pd.Timedelta(hours=ISSUE_TIME_OF_DAY_IST.hour, minutes=ISSUE_TIME_OF_DAY_IST.minute)
from .cwc.eligibility import negative_day_mask
from .pipeline.levels import MAX_AGE_H
from .quality import check_policy, eligible_mask
from .splits import temporal_block
from . import targets

TASKS = ("occurrence", "level")
BLOCK_NAMES = ("train", "validation", "test")
NEAR_WARNING_M = 1.0              # evaluation.regression_metrics near_warning_m default: targets >= warning - 1 m
STATUS_TEXT = {
    "no_observations": "No validated CWC observations",
    "blocked": "Requirements not met",
    "requirements_met_pending_review": "Minimum data requirements met; awaiting team review (training not approved)",
}

# Each requirement: (id, text, justification). Numbers appear only where the justification derives them.
OCCURRENCE_REQUIREMENTS = [
    ("validated_real_observations", "A real CWC delivery has passed validation and its files still match their hashes",
     "Labels may only come from validated observations; test fixtures are never training data."),
    ("positive_examples", "At least one eligible positive example",
     "A classifier cannot be trained or evaluated without the positive class; positives need a good reading at or above the "
     "warning level in force that day, on a gauge-day with consistent counts and resolved datum."),
    ("negative_examples", "At least one eligible negative example",
     "Negatives need every touched gauge-day complete and clean; unknown is never counted as negative."),
    ("both_classes_in_every_block", "Positives and negatives in each of the train (1991-2010), validation (2011-2015) and test (2016-2020) blocks",
     "Model selection uses the validation block and the final report uses the test block; precision, recall and PR-AUC are "
     "undefined in a block that lacks a class."),
    ("training_positive_diversity", "Training positives from at least 2 independent episodes and at least 2 physical stations",
     "2 is the smallest number at which representation 'across episodes' and 'across gauges' exists at all; with 1, every "
     "positive shares a single hydrograph. Whether the reported counts are adequate beyond this is a team decision."),
    ("training_negative_diversity", "Training negatives from at least 2 physical stations",
     "Same reasoning: with 1 station the negative class describes a single gauge."),
]
LEVEL_REQUIREMENTS = [
    ("validated_real_observations", "A real CWC delivery has passed validation and its files still match their hashes",
     "Targets and the current-level input may only come from validated observations; test fixtures never count."),
    ("usable_samples", "At least one sample with a valid target and a current-level input",
     "The target is the next scheduled 08:00 Manual reading (targets.py) and the current level is the exact 08:00 reading on "
     "the issue day, same gauge, same stream, good quality, same datum, with IPED rainfall available; persistence and the "
     "model need both."),
    ("samples_in_every_block", "Usable samples in each of the train, validation and test blocks",
     "Fitting uses train, model selection validation, and the final report test."),
    ("training_station_diversity", "Training samples from at least 2 physical stations",
     "2 is the smallest number at which representation across gauges exists; adequacy beyond it is a team decision."),
    ("near_warning_samples", "Validation and test each contain at least one usable sample within 1 m below the warning level or above it",
     "The registered metric 'near-warning MAE' (evaluation.regression_metrics, near_warning_m = 1.0) is undefined without them."),
]


def station_groups() -> dict:
    p = ARTIFACTS / "station_catalog.csv"
    if not p.exists():
        return {}
    c = pd.read_csv(p, dtype={"gauge_id": str, "station_group": str})
    return dict(zip(c["gauge_id"], c["station_group"]))


def _evidence(e: pd.DataFrame) -> pd.Series:
    """labels.occurrence_label's per-day evidence rule."""
    return ((e["count_check"] == "consistent") & (e["threshold_status"] == "ok") & (e["datum_status"] == "ok")
            & (e["coverage_status"] != "no_availability_row"))


def assess_samples(readings: pd.DataFrame, eligibility: pd.DataFrame, horizon_h: int, policy: str = "primary") -> pd.DataFrame:
    """One row per (gauge_id, issue_date): occurrence status (positive|negative|unknown), whether an eligible reading
    exists within MAX_AGE_H before t (informative only), and flags for why a label is unknown. Occurrence only: the
    river-level regression samples are built by targets.scheduled_pairs. Vectorised equivalent of labels.occurrence_label over every issue day the delivery can speak
    to; works on integer gauge codes and day numbers so that millions of readings fit in memory."""
    check_policy(policy)
    if horizon_h not in HORIZONS_H:
        raise ValueError("horizon must be 24 or 48 hours")
    k = horizon_h // 24
    cols = ["gauge_id", "issue_date", "occurrence", "has_current_level", "f_missing", "f_quality", "f_datum", "f_threshold"]
    if eligibility.empty:
        return pd.DataFrame(columns=cols)
    DAY = 86_400_000_000_000
    e = eligibility.copy()
    e["gauge_id"] = e["gauge_id"].astype(str); e["date"] = e["date"].astype(str)
    e = e[e["date"].str.match(r"^\d{4}-\d{2}-\d{2}$", na=False)].drop_duplicates(["gauge_id", "date"])
    e["ok_day"] = negative_day_mask(e, policy).values
    num = lambda c: pd.to_numeric(e[c], errors="coerce").fillna(0)
    e["f_missing"] = ((e["coverage_status"] != "complete") | (e["count_check"] != "consistent") | (num("n_missing_rows") > 0)).values
    e["f_quality"] = ((num("n_suspect") > 0) | ((num("n_estimated") > 0) & (policy == "primary"))).values
    e["f_datum"] = (e["datum_status"] != "ok").values
    e["f_threshold"] = (e["threshold_status"] != "ok").values
    e["evidence"] = _evidence(e).values
    e["warning"] = pd.to_numeric(e["warning_level_m"], errors="coerce")
    e["dn"] = (pd.to_datetime(e["date"]).values.astype("datetime64[ns]").astype("int64") // DAY)

    rg = readings["gauge_id"].astype(str)
    gauges = pd.Index(sorted(set(e["gauge_id"]) | set(rg.unique())))
    e["gi"] = gauges.get_indexer(e["gauge_id"])
    gi = gauges.get_indexer(rg)
    del rg
    t = pd.to_datetime(readings["obs_time"], utc=True, format="ISO8601") if not pd.api.types.is_datetime64_any_dtype(readings["obs_time"]) \
        else readings["obs_time"]
    t = t.dt.tz_convert("UTC") if getattr(t.dt, "tz", None) is not None else t.dt.tz_localize("UTC")
    ist_ns = t.values.astype("datetime64[ns]").astype("int64") + 19_800_000_000_000             # +05:30
    del t
    dn = ist_ns // DAY
    level = pd.to_numeric(readings["level_m"], errors="coerce").values
    elig = eligible_mask(readings, policy).values
    KEY = 1_000_000
    ekey = pd.Index(e["gi"].values.astype("int64") * KEY + e["dn"].values)
    pos_e = ekey.get_indexer(gi.astype("int64") * KEY + dn)
    have = pos_e >= 0
    evidence = np.where(have, e["evidence"].values[np.where(have, pos_e, 0)], False)
    warning = np.where(have, e["warning"].values[np.where(have, pos_e, 0)], np.nan)
    valid = elig & evidence & ~np.isnan(warning)
    hit = valid & (level >= warning)
    excl = ~elig
    off = ISSUE_OFFSET.value
    anchor = (ist_ns - off - 1) // DAY                       # latest issue day D with t_D < obs_time
    del ist_ns, pos_e, evidence, warning
    parts = []
    for j in range(k):
        parts.append(pd.DataFrame({"gi": gi, "dn": anchor - j, "valid": valid, "hit": hit, "excl": excl}))
    w = pd.concat(parts, ignore_index=True); del parts
    agg = w.groupby(["gi", "dn"]).agg(n_valid=("valid", "sum"), n_hit=("hit", "sum"), n_excl=("excl", "sum")).reset_index()
    del w
    cand = pd.concat([e[["gi", "dn"]], agg[["gi", "dn"]]]).drop_duplicates().reset_index(drop=True)
    ck = cand["gi"].values.astype("int64") * KEY + cand["dn"].values
    allok = np.ones(len(cand), dtype=bool)
    flags = {f: np.zeros(len(cand), dtype=bool) for f in ("f_missing", "f_quality", "f_datum", "f_threshold")}
    refs = []
    has_ref = "datum_reference" in e.columns
    ref_codes = pd.Categorical(e["datum_reference"].astype(object).fillna("").astype(str).replace({"nan": ""})).codes if has_ref else None
    empty_code = -2
    if has_ref:
        cats = pd.Categorical(e["datum_reference"].astype(object).fillna("").astype(str).replace({"nan": ""})).categories
        empty_code = int(np.where(cats == "")[0][0]) if (cats == "").any() else -2
    for j in range(k + 1):
        pj = ekey.get_indexer(ck + j)
        present = pj >= 0
        sel = np.where(present, pj, 0)
        allok &= present & e["ok_day"].values[sel]
        flags["f_missing"] |= ~present | e["f_missing"].values[sel]
        for f in ("f_quality", "f_datum", "f_threshold"):
            flags[f] |= present & e[f].values[sel]
        if has_ref:
            rc = np.where(present, ref_codes[sel], -1)
            refs.append(np.where(rc == empty_code, -1, rc))
    if has_ref:
        R = np.vstack(refs)
        nonempty = R >= 0
        first = np.where(nonempty.any(axis=0), R.max(axis=0, initial=-1), -1)
        change = (nonempty & (R != first)).any(axis=0)
        allok &= ~change
        flags["f_datum"] |= change
    s = cand.assign(all_days_ok=allok, **flags).merge(agg, on=["gi", "dn"], how="left")
    for c in ("n_valid", "n_hit", "n_excl"):
        s[c] = s[c].fillna(0).astype(int)
    pos = s["n_hit"] > 0
    full = s["all_days_ok"] & (s["n_excl"] == 0) & (s["n_valid"] > 0)
    s["occurrence"] = "unknown"
    s.loc[full & ~pos, "occurrence"] = "negative"
    s.loc[pos, "occurrence"] = "positive"
    s["f_quality"] = s["f_quality"] | (s["n_excl"] > 0)
    # current-level input: newest eligible reading at or before t, no older than MAX_AGE_H
    tt = pd.to_datetime(readings["obs_time"], utc=True, format="ISO8601") if not pd.api.types.is_datetime64_any_dtype(readings["obs_time"]) \
        else readings["obs_time"]
    tn = tt.values.astype("datetime64[ns]").astype("int64")[elig]
    el = pd.DataFrame({"gi": gi[elig], "tn": tn}).sort_values("tn")
    s["tn"] = (s["dn"].values * DAY + off - 19_800_000_000_000)          # issue time t in UTC ns
    q = s[["gi", "tn"]].reset_index().sort_values("tn")
    m = pd.merge_asof(q, el.assign(last=el["tn"]), on="tn", by="gi", direction="backward")
    m["ok"] = m["last"].notna() & ((m["tn"] - m["last"]) <= MAX_AGE_H * 3_600_000_000_000)
    s["has_current_level"] = m.set_index("index")["ok"].reindex(s.index).fillna(False).astype(bool).values
    s["gauge_id"] = gauges[s["gi"].values]
    s["issue_date"] = pd.to_datetime(s["dn"].values * DAY).strftime("%Y-%m-%d")
    return s[cols].sort_values(["gauge_id", "issue_date"]).reset_index(drop=True)


def _episodes(pos: pd.DataFrame, k: int) -> pd.Series:
    """Episode number per positive sample: same station group, issue days at most k days apart (overlapping or
    touching windows)."""
    if pos.empty:
        return pd.Series(dtype=object)
    p = pos.assign(_d=pd.to_datetime(pos["issue_date"])).sort_values(["station_group", "_d"])
    new = (p["station_group"] != p["station_group"].shift()) | ((p["_d"] - p["_d"].shift()).dt.days > k)
    return (p["station_group"] + "#" + new.cumsum().astype(str)).reindex(pos.index)


def _block_counts(df: pd.DataFrame, value_col: str, classes: tuple) -> dict:
    blk = temporal_block(pd.to_datetime(df["issue_date"])) if len(df) else pd.Series(dtype=object)
    out = {}
    for b in (*BLOCK_NAMES, "gap", "outside"):
        sub = df[blk == b] if len(df) else df
        out[b] = {c: int((sub[value_col] == c).sum()) for c in classes}
    return out, blk


def _requirement_list(spec, met: dict) -> list:
    return [{"id": i, "requirement": t, "justification": j, "met": bool(met.get(i, False))} for i, t, j in spec]


UNKNOWN_REASONS = (("missing_observations", "f_missing"), ("quality", "f_quality"), ("datum", "f_datum"), ("threshold", "f_threshold"))


def _per_station(df: pd.DataFrame, col: str, classes: tuple) -> dict:
    if df.empty:
        return {}
    t = df.groupby("station_group")[col].value_counts().unstack(fill_value=0)
    return {g: {c: int(t.loc[g, c]) if c in t.columns else 0 for c in classes} for g in t.index}


def _summarise_occurrence(s: pd.DataFrame, horizon_h: int, validated_real: bool, fixture: bool, exceedance_share: pd.Series | None = None) -> dict:
    k = horizon_h // 24
    s = s.copy()
    known = s["occurrence"].isin(["positive", "negative"])
    s["cls"] = s["occurrence"].where(~known | s["rainfall_available"], "excluded_no_rainfall")
    counts = {"candidate_samples": int(len(s)), "positive": int((s["cls"] == "positive").sum()), "negative": int((s["cls"] == "negative").sum()),
              "unknown": int((s["cls"] == "unknown").sum()), "labelled_but_no_rainfall": int((s["cls"] == "excluded_no_rainfall").sum())}
    assert counts["positive"] + counts["negative"] + counts["unknown"] + counts["labelled_but_no_rainfall"] == len(s)
    unk = s[s["cls"] == "unknown"]
    primary = pd.Series("other", index=unk.index, dtype=object)
    for name, f in reversed(UNKNOWN_REASONS):
        primary = primary.where(~unk[f].astype(bool), name)
    exclusions = {"unknown_by_primary_reason": {k2: int(v) for k2, v in primary.value_counts().items()},
                  "unknown_with_condition": {name: int(unk[f].sum()) for name, f in UNKNOWN_REASONS},
                  "excluded_missing_rainfall": counts["labelled_but_no_rainfall"],
                  "unknown_without_rainfall": int((~unk["rainfall_available"]).sum()),
                  "source_stream_mismatch": "0 by construction: labels use the Manual stream only; Telemetry never completes a window"}
    by_block, blk = _block_counts(s, "cls", ("positive", "negative", "unknown"))
    pos = s[s["cls"] == "positive"].copy(); neg = s[s["cls"] == "negative"]
    pos["episode"] = _episodes(pos, k)
    tr = blk == "train"
    tr_pos = pos[tr.reindex(pos.index).fillna(False).astype(bool)] if len(pos) else pos
    tr_neg = neg[tr.reindex(neg.index).fillna(False).astype(bool)] if len(neg) else neg
    for b in BLOCK_NAMES:
        in_b = (blk == b).reindex(pos.index).fillna(False).astype(bool) if len(pos) else pd.Series(dtype=bool)
        by_block[b]["positive_episodes"] = int(pos.loc[in_b, "episode"].nunique()) if len(pos) else 0
    coverage = {
        "positive": {"samples": counts["positive"], "gauges": int(pos["gauge_id"].nunique()), "stations": int(pos["station_group"].nunique()),
                     "independent_episodes": int(pos["episode"].nunique()) if len(pos) else 0},
        "negative": {"samples": counts["negative"], "gauges": int(neg["gauge_id"].nunique()), "stations": int(neg["station_group"].nunique())},
        "train": {"positive_episodes": int(tr_pos["episode"].nunique()) if len(tr_pos) else 0,
                  "positive_stations": int(tr_pos["station_group"].nunique()), "negative_stations": int(tr_neg["station_group"].nunique())},
    }
    met = {"validated_real_observations": validated_real and not fixture,
           "positive_examples": counts["positive"] > 0, "negative_examples": counts["negative"] > 0,
           "both_classes_in_every_block": all(by_block[b]["positive"] > 0 and by_block[b]["negative"] > 0 for b in BLOCK_NAMES),
           "training_positive_diversity": coverage["train"]["positive_episodes"] >= 2 and coverage["train"]["positive_stations"] >= 2,
           "training_negative_diversity": coverage["train"]["negative_stations"] >= 2}
    tb = by_block["train"]
    notes = [f"Training block: {tb['positive']} positives at {coverage['train']['positive_stations']} stations vs {tb['negative']} negatives at "
             f"{coverage['train']['negative_stations']} stations. Negatives need all 24 hourly Manual readings on every touched day; if "
             f"hourly reading was mainly done during flood watch, complete days (and so negatives) are a biased sample. Review before training."]
    if exceedance_share is not None and len(exceedance_share):
        top = exceedance_share.sort_values(ascending=False).head(10)
        notes.append("Stations with the highest share of good 08:00 readings at or above the warning level (a warning level is "
                     "normally rarely reached; a high share suggests a datum or warning-level mismatch or a regulated site): "
                     + ", ".join(f"{g}: {v:.0%}" for g, v in top.items()) + ". Not filtered; for team review.")
    return {"counts": counts, "exclusions": exclusions, "by_block": by_block, "coverage": coverage, "review_notes": notes,
            "by_station": _per_station(s[s["cls"].isin(["positive", "negative"])], "cls", ("positive", "negative")),
            "requirements": _requirement_list(OCCURRENCE_REQUIREMENTS, met), "title": "Occurrence classification",
            "target": "Whether any valid Manual reading in (08:00 on D, 08:00 on D + H] reaches the warning level in force; "
                      "negative only when every hour of every touched day was observed, clean and below warning"}


def _summarise_level(pairs: pd.DataFrame, horizon_h: int, validated_real: bool, fixture: bool) -> dict:
    p = pairs.copy()
    usable = p["status"] == "valid"
    p["use"] = usable.map({True: "usable", False: "not_usable"})
    counts = {"candidate_samples": int(len(p)), "usable": int(usable.sum()), "excluded": int((~usable).sum()),
              "stage_only_valid_without_rainfall": int((p["exclusion_reason"] == "rainfall_unavailable").sum())}
    exclusions = {f"excluded_{r}": int((p["exclusion_reason"] == r).sum()) for r in targets.REASONS}
    by_block, blk = _block_counts(p, "use", ("usable",))
    near = usable & (p["target_minus_warning_m"] >= -NEAR_WARNING_M)
    for b in BLOCK_NAMES:
        by_block[b]["near_warning"] = int((near & (blk == b)).sum()) if len(p) else 0
        sub = p[(blk == b)] if len(p) else p
        by_block[b]["excluded"] = {r: int((sub["exclusion_reason"] == r).sum()) for r in targets.REASONS}
    u = p[usable]
    tr_u = u[(blk == "train").reindex(u.index).fillna(False).astype(bool)] if len(u) else u
    coverage = {"usable": {"samples": counts["usable"], "gauges": int(u["gauge_id"].nunique()), "stations": int(u["station_group"].nunique())},
                "train": {"stations": int(tr_u["station_group"].nunique())},
                "near_warning_samples": int(near.sum())}
    met = {"validated_real_observations": validated_real and not fixture, "usable_samples": counts["usable"] > 0,
           "samples_in_every_block": all(by_block[b]["usable"] > 0 for b in BLOCK_NAMES),
           "training_station_diversity": coverage["train"]["stations"] >= 2,
           "near_warning_samples": by_block["validation"]["near_warning"] > 0 and by_block["test"]["near_warning"] > 0}
    notes = ["The target is one scheduled reading (08:00 on D + H/24), not the maximum during the window; a flood peak between "
             "readings is not represented.",
             f"{counts['stage_only_valid_without_rainfall']} otherwise valid pairs lack IPED rainfall (IPED ends 2023-12-31); they are kept "
             "as stage-only pairs and not counted as usable."]
    return {"counts": counts, "exclusions": exclusions, "by_block": by_block, "coverage": coverage, "review_notes": notes,
            "by_station": _per_station(u, "use", ("usable",)), "requirements": _requirement_list(LEVEL_REQUIREMENTS, met),
            "title": "River-level regression", "target": targets.TARGET_TEXT.format(h=horizon_h)}


def _finish(d: dict, task: str, horizon_h: int, fixture: bool) -> dict:
    blockers = [r["requirement"] for r in d["requirements"] if not r["met"]]
    if fixture:
        blockers.insert(0, "Test fixture: never real training data")
    status = "blocked" if blockers else "requirements_met_pending_review"
    title = d.pop("title")
    return {"task": task, "horizon_h": horizon_h, "title": f"{title}, {horizon_h} h", "status": status, "status_text": STATUS_TEXT[status],
            "training_approved": False, **d, "blockers": blockers, "counted_from_test_fixture": bool(fixture)}


def assess(readings: pd.DataFrame, eligibility: pd.DataFrame, validated_real: bool, test_fixture: bool,
           groups: dict | None = None, policy: str = "primary", manual_0800: pd.DataFrame | None = None,
           other_stream: pd.DataFrame | None = None, iped: pd.DataFrame | None = None, warnings: dict | None = None) -> dict:
    """Readiness for every task and horizon, keyed 'occurrence_24h', 'occurrence_48h', 'level_24h', 'level_48h'. Each
    entry is computed independently from the same validated tables. manual_0800 defaults to the exact-08:00 readings
    found in `readings`; iped None means no rainfall is available (every sample then fails the rainfall check)."""
    groups = station_groups() if groups is None else groups
    sg = lambda g: g.map(groups).fillna("gauge:" + g).astype(str)
    out = {}
    share = None
    if manual_0800 is not None and warnings:
        m = targets.exact_0800(manual_0800)
        m = m[m["quality"] == "good"].assign(w=lambda x: x["gauge_id"].map(pd.Series(warnings, dtype=float)))
        e_ok = eligibility.loc[eligibility["datum_status"] == "ok", "gauge_id"].astype(str).unique()
        m = m[m["w"].notna() & m["gauge_id"].isin(e_ok)]
        share = (m["level_m"] >= m["w"]).groupby(m["gauge_id"]).mean()
    for h in HORIZONS_H:
        smp = assess_samples(readings, eligibility, h, policy)
        smp["rainfall_available"] = targets.rainfall_available(iped, smp).values
        smp["station_group"] = sg(smp["gauge_id"].astype(str))
        out[f"occurrence_{h}h"] = _finish(_summarise_occurrence(smp, h, validated_real, test_fixture, share), "occurrence", h, test_fixture)
        pairs = targets.scheduled_pairs(readings if manual_0800 is None else manual_0800, eligibility, h, other_stream, iped, warnings)
        pairs["station_group"] = sg(pairs["gauge_id"].astype(str))
        out[f"level_{h}h"] = _finish(_summarise_level(pairs, h, validated_real, test_fixture), "level", h, test_fixture)
    return {key: out[key] for key in (f"{t}_{h}h" for h in HORIZONS_H for t in TASKS)}


def unavailable(reason: str) -> dict:
    """Readiness when there are no validated, hash-intact, real observations."""
    out = {}
    for h in HORIZONS_H:
        for task in TASKS:
            title = "Occurrence classification" if task == "occurrence" else "River-level regression"
            spec = OCCURRENCE_REQUIREMENTS if task == "occurrence" else LEVEL_REQUIREMENTS
            out[f"{task}_{h}h"] = {"task": task, "horizon_h": h, "title": f"{title}, {h} h", "status": "no_observations",
                                   "status_text": STATUS_TEXT["no_observations"], "training_approved": False, "counts": None,
                                   "exclusions": None, "review_notes": None, "by_block": None, "coverage": None, "by_station": None,
                                   "target": None, "requirements": _requirement_list(spec, {}),
                                   "blockers": [reason], "counted_from_test_fixture": False}
    return out
