"""Gauge-day eligibility: which (gauge, IST date) pairs a delivery can support, and why the others are excluded.

Built by the validator from the delivery and published as data/cwc/validated/gauge_day_eligibility.csv. Labels and
training code read eligibility from this table and nowhere else. A gauge-day that is not explicitly eligible is
unknown, never "no flood".

Count definitions (docs/forecast/CWC_DATA_CONTRACT.md)
  readings_expected   readings CWC schedules for that gauge-day.
  readings_received   OBSERVED readings delivered for that gauge-day: rows with a numeric level_m and quality good,
                      estimated or suspect. A placeholder row (quality = missing, empty level_m) records a reading that
                      was expected and NOT observed; it is never counted as received.
  So readings_expected = readings_received + readings not observed, and a placeholder can never make a day "complete".

Columns
  gauge_id, date                        key (IST date)
  readings_expected                     from availability.csv
  readings_received_declared            from availability.csv
  readings_present                      observed readings in the observations file(s): numeric level_m AND quality in
                                        OBSERVED_QUALITIES (a row marked missing is never counted, even if it had a value)
  n_good, n_estimated, n_suspect        by quality, among readings_present
  n_missing_rows                        placeholder rows marked quality = missing (expected but not observed)
  n_good_at_or_above_warning            good readings at or above the warning level in force that day
  missing_reason                        kept from availability.csv ("not given" if a gap has no reason)
  count_check                           consistent | mismatch (declared != present; quarantined) |
                                        placeholder_counted (declared = present + placeholders: the missing rows were
                                        counted as received; quarantined) | rows_exceed_expected (present + placeholders
                                        > expected; quarantined) | exceeds_expected (declared > expected)
  coverage_status                       complete | partial | none | quarantined_count_mismatch | no_availability_row
  threshold_status, warning_level_m     ok | missing | ambiguous | no_value, from thresholds.csv for that date
  datum_status                          ok | unresolved (datum changes reported, not yet reconciled) | no_station_record |
                                        mixed_within_day (more than one datum_reference recorded that day) |
                                        no_datum_reference (per-day datum declared, but not recorded for the day)
  datum_reference                       optional, from availability.csv: the datum metadata in force that day. When a
                                        station's datum_changes says "recorded per day ...", the datum is judged per day
                                        and no label or target may span two different datum_reference values.
  eligible_negative                     True only if the day can support a "below warning" (negative) label: every
                                        expected reading observed and good, no placeholder, counts consistent,
                                        unambiguous threshold, resolved datum (negative_day_reasons below)
  eligible_positive_evidence            True if a good reading on the day can show an exceedance
  exclusion_reasons                     why the day is not eligible for negative labels
"""
from __future__ import annotations

import pandas as pd

from ..pipeline.levels import threshold_in_force, thresholds_for_days

from ..quality import check_policy

PER_DAY_PREFIX = "recorded per day"     # datum_changes text: datum judged per day from availability datum_reference
NO_DATUM_CHANGE = {"", "none", "none known", "no", "nil", "-", "n/a", "na"}
OBSERVED_QUALITIES = ("good", "estimated", "suspect")          # what readings_received counts; "missing" never
COLUMNS = ["gauge_id", "date", "readings_expected", "readings_received_declared", "readings_present", "n_good", "n_estimated",
           "n_suspect", "n_missing_rows", "n_good_at_or_above_warning", "missing_reason", "count_check", "coverage_status",
           "threshold_status", "warning_level_m", "datum_status", "datum_reference", "eligible_negative", "eligible_positive_evidence", "exclusion_reasons"]


def negative_day_reasons(row, policy: str = "primary") -> list:
    """Why a gauge-day cannot support a negative label under a quality policy ([] = it can). The single rule shared by
    the eligibility table, labels.occurrence_label and readiness. Every check is explicit, so no
    single count can make an incomplete day look complete."""
    allowed = check_policy(policy)
    why = []
    if row["coverage_status"] != "complete":
        why.append(f"coverage {row['coverage_status']}")
    if row["count_check"] != "consistent":
        why.append(f"count check {row['count_check']}")
    if int(row["n_missing_rows"]) > 0:
        why.append("missing placeholder row (an expected reading was not observed)")
    exp = row["readings_expected"]
    if pd.isna(exp) or int(exp) < 1:
        why.append("no reading expected")
    elif int(row["readings_present"]) != int(exp):
        why.append(f"{int(row['readings_present'])} of {int(exp)} expected readings observed")
    if int(row["n_suspect"]) > 0:
        why.append("suspect reading")
    if int(row["n_estimated"]) > 0:
        why.append("estimated reading (evaluated separately)" if "estimated" not in allowed else "")
    usable = int(row["n_good"]) + (int(row["n_estimated"]) if "estimated" in allowed else 0)
    if not pd.isna(exp) and int(exp) >= 1 and usable != int(exp):
        why.append("not every expected reading is usable under the quality policy")
    if row["threshold_status"] != "ok":
        why.append(f"warning level {row['threshold_status']}")
    if row["datum_status"] != "ok":
        why.append(f"datum {row['datum_status']}")
    return [w for w in dict.fromkeys(why) if w]


def negative_day_frame(e: pd.DataFrame, policy: str = "primary") -> tuple[pd.Series, pd.Series]:
    """Vectorised negative_day_reasons for a whole eligibility table: (mask, reasons joined by '; '). Same rule, same
    wording, same order (a unit test checks they agree row by row)."""
    allowed = check_policy(policy)
    if e.empty:
        return pd.Series(False, index=e.index, dtype=bool), pd.Series("", index=e.index, dtype=object)
    n = lambda c: pd.to_numeric(e[c], errors="coerce")
    exp, present = n("readings_expected"), n("readings_present").fillna(0)
    est = "estimated" in allowed
    usable = n("n_good").fillna(0) + (n("n_estimated").fillna(0) if est else 0)
    has_exp = exp.notna() & (exp >= 1)
    parts = [
        (e["coverage_status"] != "complete", "coverage " + e["coverage_status"].astype(str)),
        (e["count_check"] != "consistent", "count check " + e["count_check"].astype(str)),
        (n("n_missing_rows").fillna(0) > 0, pd.Series("missing placeholder row (an expected reading was not observed)", index=e.index)),
        (~has_exp, pd.Series("no reading expected", index=e.index)),
        (has_exp & (present != exp), present.fillna(0).astype(int).astype(str) + " of " + exp.fillna(0).astype(int).astype(str) + " expected readings observed"),
        (n("n_suspect").fillna(0) > 0, pd.Series("suspect reading", index=e.index)),
        ((n("n_estimated").fillna(0) > 0) & (not est), pd.Series("estimated reading (evaluated separately)", index=e.index)),
        (has_exp & (usable != exp), pd.Series("not every expected reading is usable under the quality policy", index=e.index)),
        (e["threshold_status"] != "ok", "warning level " + e["threshold_status"].astype(str)),
        (e["datum_status"] != "ok", "datum " + e["datum_status"].astype(str)),
    ]
    reasons = pd.Series("", index=e.index, dtype=object)
    for cond, msg in parts:
        add = cond.fillna(True).astype(bool)
        reasons = reasons.where(~add, reasons.where(reasons == "", reasons + "; ") + msg.astype(str))
    return reasons == "", reasons


def negative_day_mask(e: pd.DataFrame, policy: str = "primary") -> pd.Series:
    """True where negative_day_reasons(row, policy) == []."""
    return negative_day_frame(e, policy)[0]


def datum_status_by_gauge(stations: pd.DataFrame | None) -> dict:
    if stations is None or stations.empty:
        return {}
    out = {}
    for _, r in stations.iterrows():
        ch = str(r.get("datum_changes") if pd.notna(r.get("datum_changes")) else "").strip().lower()
        out[str(r["gauge_id"])] = "ok" if ch in NO_DATUM_CHANGE else ("per_day" if ch.startswith(PER_DAY_PREFIX) else "unresolved")
    return out


def build(observations: pd.DataFrame, availability: pd.DataFrame, thresholds: pd.DataFrame | None,
          stations: pd.DataFrame | None) -> pd.DataFrame:
    q = observations["quality"].astype(str).str.strip().str.lower()
    level = pd.to_numeric(observations["level_m"], errors="coerce")
    observed = level.notna() & q.isin(OBSERVED_QUALITIES)                               # observed readings only
    ob = pd.DataFrame({"gauge_id": observations["gauge_id"].astype(str).values, "obs_date": observations["obs_date"].astype(str).values,
                       "readings_present": observed.values.astype(int), "n_good": (observed & (q == "good")).values.astype(int),
                       "n_estimated": (observed & (q == "estimated")).values.astype(int),
                       "n_suspect": (observed & (q == "suspect")).values.astype(int), "n_missing_rows": (q == "missing").values.astype(int)})
    per = ob.groupby(["gauge_id", "obs_date"], sort=False).sum().reset_index().rename(columns={"obs_date": "date"})
    per = per[(per[["readings_present", "n_missing_rows"]].sum(axis=1) > 0)]

    av = availability.copy()
    av["gauge_id"] = av["gauge_id"].astype(str)
    av = av.rename(columns={"readings_received": "readings_received_declared"})
    for c in ("readings_expected", "readings_received_declared"):
        av[c] = pd.to_numeric(av[c], errors="coerce")
    av["missing_reason"] = av.get("missing_reason", pd.Series(index=av.index, dtype=object))
    av["datum_reference"] = av["datum_reference"].astype(object).fillna("").astype(str) if "datum_reference" in av else ""
    df = av[["gauge_id", "date", "readings_expected", "readings_received_declared", "missing_reason", "datum_reference"]].merge(per, on=["gauge_id", "date"], how="outer", indicator=True)
    for c in ("readings_present", "n_good", "n_estimated", "n_suspect", "n_missing_rows"):
        df[c] = df[c].fillna(0).astype(int)

    gap = df["readings_received_declared"] < df["readings_expected"]
    df["missing_reason"] = df["missing_reason"].where(df["missing_reason"].notna() & (df["missing_reason"].astype(str).str.strip() != ""),
                                                      None)
    df.loc[gap & df["missing_reason"].isna(), "missing_reason"] = "not given"

    df["count_check"] = "consistent"
    declared, present, ph, expected = (df["readings_received_declared"], df["readings_present"], df["n_missing_rows"], df["readings_expected"])
    df.loc[declared != present, "count_check"] = "mismatch"
    df.loc[(declared != present) & (ph > 0) & (declared == present + ph), "count_check"] = "placeholder_counted"
    df.loc[present + ph > expected, "count_check"] = "rows_exceed_expected"
    df.loc[declared > expected, "count_check"] = "exceeds_expected"
    cov = pd.Series("complete", index=df.index, dtype=object)
    cov[df["readings_received_declared"] < df["readings_expected"]] = "partial"
    cov[(df["readings_received_declared"] == 0) & (df["readings_present"] == 0)] = "none"
    cov[df["readings_expected"] < 1] = "none"                                  # CWC expected no reading that day
    cov[df["count_check"] != "consistent"] = "quarantined_count_mismatch"
    cov[df["_merge"] == "right_only"] = "no_availability_row"
    df["coverage_status"] = cov

    wv, ws = thresholds_for_days(thresholds, df["gauge_id"], df["date"])
    df["warning_level_m"] = wv.where(ws == "ok", None).astype(object)
    df["threshold_status"] = ws
    dat = datum_status_by_gauge(stations)
    df["datum_status"] = df["gauge_id"].map(dat).fillna("no_station_record")
    df["datum_reference"] = df["datum_reference"].fillna("").astype(str)
    per_day = df["datum_status"] == "per_day"
    df.loc[per_day, "datum_status"] = "ok"
    df.loc[per_day & (df["datum_reference"] == ""), "datum_status"] = "no_datum_reference"
    df.loc[(df["datum_status"] == "ok") & (df["datum_reference"] == "mixed"), "datum_status"] = "mixed_within_day"

    warn = df[["gauge_id", "date", "warning_level_m"]]
    good = observed & (q == "good")
    g = pd.DataFrame({"gauge_id": ob["gauge_id"].values[good.values], "date": ob["obs_date"].values[good.values],
                      "level": level.values[good.values]}).merge(warn, on=["gauge_id", "date"], how="inner")
    g = g[g["warning_level_m"].notna() & (g["level"] >= pd.to_numeric(g["warning_level_m"]))]
    hits = g.groupby(["gauge_id", "date"]).size().rename("n_good_at_or_above_warning").reset_index()
    df = df.drop(columns=[c for c in ("n_good_at_or_above_warning",) if c in df]).merge(hits, on=["gauge_id", "date"], how="left")
    df["n_good_at_or_above_warning"] = df["n_good_at_or_above_warning"].fillna(0).astype(int)

    df["eligible_negative"], df["exclusion_reasons"] = negative_day_frame(df, "primary")
    df["eligible_positive_evidence"] = ((df["n_good"] > 0) & (df["count_check"] == "consistent") & (df["threshold_status"] == "ok")
                                        & (df["datum_status"] == "ok") & (df["coverage_status"] != "no_availability_row"))
    return df[COLUMNS].sort_values(["gauge_id", "date"]).reset_index(drop=True)


def summary(e: pd.DataFrame) -> dict:
    """Gauge-day counts only. Class counts per task and horizon come from backend/forecast/readiness.py."""
    ex = e["eligible_positive_evidence"] & (e["n_good_at_or_above_warning"] > 0)
    return {"gauge_days": int(len(e)), "eligible_negative": int(e["eligible_negative"].sum()),
            "eligible_positive_evidence": int(e["eligible_positive_evidence"].sum()),
            "exceedance_days": int(ex.sum()), "gauges_with_exceedance_days": int(e.loc[ex, "gauge_id"].nunique()),
            "count_check": {k: int(v) for k, v in e["count_check"].value_counts().items()},
            "coverage_status": {k: int(v) for k, v in e["coverage_status"].value_counts().items()},
            "threshold_status": {k: int(v) for k, v in e["threshold_status"].value_counts().items()},
            "datum_status": {k: int(v) for k, v in e["datum_status"].value_counts().items()},
            "gauges_with_eligible_days": int(e.loc[e["eligible_negative"], "gauge_id"].nunique())}
