"""Build a CWC delivery (data/cwc/received/) from the National Water Data Portal (NWDP) raw CSVs supplied by Member 2.

Inputs (never modified)
  --extract   folder with cwc_manual_matched_raw.parquet and cwc_telemetry_matched_raw.parquet, written by
              backend/forecast/cwc/nwdp_extract.py from CWC_PREPROCESSING/raw/ (every raw value kept as text)
  --handover  CWC_MEMBER2_HANDOVER/data (cwc_daily_river_levels.parquet: only its daily quality_flag is used)
  --matching  station_matching_audit.csv (INDOFLOODS GaugeID -> CWC station key)

Output (the existing CWC contract, docs/forecast/CWC_DATA_CONTRACT.md; large tables as Parquet)
  delivery.json, stations.csv, thresholds.csv
  observations.parquet           Manual stream, readings at exactly 08:00:00 IST     (reading_type single_reading)
  hourly_observations.parquet    Manual stream, every other reading                  (reading_type hourly)
  telemetry_observations.parquet Telemetry stream, all readings; kept apart, never used for labels or targets
  availability.parquet           one row per gauge-day of each gauge's Manual observation period
  NWDP_BUILD_REPORT.json         counts for every decision below

Rules (each one counted in the build report)
  1. Streams are never mixed. The primary delivery is the Manual stream; Telemetry is a separate file.
  2. Exact times only. A reading's time is the raw "Data Acquisition Time" (IST). Nothing is averaged across times:
     an 08:30 Manual or Telemetry reading is kept as an 08:30 reading and is never presented as 08:00.
  3. Raw values are kept. Empty, non-numeric or sentinel (<= -900) values become quality = missing placeholders with
     the raw text in `remark`; values outside [-10, 3500] m become quality = suspect (kept, never used).
  4. Duplicate records at one (station, time): identical values collapse to one reading; differing values, or differing
     datum metadata, give one suspect reading (median kept only for audit, all raw values in `remark`).
  5. Datum. Each reading carries datum_reference = the raw RL_of_zeroGauge and MeanSeaLevel fields. A day whose records
     carry more than one datum_reference is "mixed" and all its readings are suspect. Labels and targets never span a
     change of datum_reference (eligibility.py, targets.py). Gauge 679 (Yelli): CWC levels (~339 m) and the INDOFLOODS
     warning level (221 m) disagree; its datum is "unresolved", so it gives no warning-threshold labels.
  6b. Plausibility (the contract's rule, validate.PLAUSIBLE_FROM_WARNING_M): a good reading more than 60 m from the
     gauge's INDOFLOODS warning level is marked suspect ("datum or unit problem"), never shifted. For Telemetry this is
     usually a different datum (gauge height instead of Reduced Level). Gauge 679's datum is declared unresolved instead.
  6. Member 2's SUSPECT_DATUM_OR_SPIKE daily flag (Manual-sourced days) marks every Manual reading of that day suspect.
     The original values stay in the file for audit.
  7. Completeness (availability.readings_expected) is set by TerraSense, not by CWC, which supplied no schedule:
     24 on-the-hour readings (00:00-23:00 IST) plus any off-hour reading actually recorded that day. A day is complete
     only if every hour was observed, so a dry-season day with the three synoptic readings (08:00, 13:00, 18:00) is
     partial and can never support a negative occurrence label.
  8. Warning levels: one INDOFLOODS warning level per gauge, applied from the gauge's first Manual reading. CWC's
     revision history of warning levels was not supplied; this is recorded in the delivery and the report.
  9. Alias pairs 208/294 and 562/636 keep both gauge ids (identical series); splitting groups them by station_group.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import sys

import numpy as np
import pandas as pd

from ..config import ARTIFACTS, CWC_RECEIVED

LOW, HIGH, SENTINEL = -10.0, 3500.0, -900.0
DATUM_TEXT = "Reduced Level, m above mean sea level, as reported in the CWC NWDP 'River Water Level' columns"
GAUGE_679_NOTE = ("UNRESOLVED: CWC NWDP levels at YELLI (~339 m, RL_of_zeroGauge 331.3 m) disagree with the INDOFLOODS "
                  "warning level (221 m). Excluded from warning-threshold labels until reconciled; no reading was shifted.")
PER_DAY_NOTE = "recorded per day in availability datum_reference (RL_of_zeroGauge / MeanSeaLevel metadata): "
RAW_COLS = ["st_lower", "rl_zero_raw", "msl_raw", "time_raw", "value_raw", "source_file"]
OBS_COLS = ["gauge_id", "cwc_station_code", "obs_time", "obs_date", "level_m", "reading_type", "quality", "quality_source",
            "remark", "stream", "source_file", "datum_reference"]


def _num(s: pd.Series) -> pd.Series:
    return pd.to_numeric(s.astype(str).str.strip(), errors="coerce")


def _datum_key(rl: pd.Series, msl: pd.Series) -> pd.Series:
    f = lambda x: _num(x).round(4).map(lambda v: "na" if pd.isna(v) else f"{v:.4f}")
    return "rl_zero=" + f(rl) + ";msl=" + f(msl)


def gauge_map(matching: pd.DataFrame) -> pd.DataFrame:
    m = matching[matching["Matched"].astype(str).str.lower() == "true"].copy()
    m["gauge_id"] = m["GaugeID"].str.replace("INDOFLOODS-gauge-", "", regex=False)
    m["st_lower"] = m["CWC_Station_lower"].astype(str).str.strip().str.lower()
    return m[["gauge_id", "st_lower", "CWC_Station_variants", "CWC_River", "CWC_Lat", "CWC_Lon"]]


def clean_stream(raw: pd.DataFrame, stream: str, counts: dict) -> pd.DataFrame:
    """One row per (station, exact time): value, quality, reason. Rules 2-5."""
    d = raw
    d["t"] = pd.to_datetime(d["time_raw"].str.strip(), format="%d-%m-%Y %H:%M", errors="coerce")
    counts["raw_rows"] = int(len(d)); counts["unparseable_time"] = int(d["t"].isna().sum())
    d = d[d["t"].notna() & (d["t"] >= "1991-01-01")]
    counts["rows_from_1991"] = int(len(d))
    d["v"] = _num(d["value_raw"])
    d["kind"] = np.where(d["v"].isna() | (d["v"] <= SENTINEL), "invalid", np.where((d["v"] < LOW) | (d["v"] > HIGH), "out_of_bounds", "valid"))
    dk = d[["rl_zero_raw", "msl_raw"]].drop_duplicates()
    dk["datum_reference"] = _datum_key(dk["rl_zero_raw"].astype(str), dk["msl_raw"].astype(str)).values
    d = d.merge(dk, on=["rl_zero_raw", "msl_raw"], how="left")
    d["datum_reference"] = d["datum_reference"].astype("category")
    d["st_lower"] = d["st_lower"].astype(str)
    counts["invalid_or_sentinel_values"] = int((d["kind"] == "invalid").sum())
    counts["out_of_bounds_values"] = int((d["kind"] == "out_of_bounds").sum())
    d["v_ok"] = d["v"].where(d["v"] > SENTINEL)
    d["is_valid"] = (d["kind"] == "valid").astype(int)
    dup = d.duplicated(["st_lower", "t"], keep=False)
    one = d[~dup]
    single = pd.DataFrame({"st_lower": one["st_lower"].values, "t": one["t"].values, "n": 1, "n_valid": one["is_valid"].values,
                           "vmin": one["v_ok"].values, "vmax": one["v_ok"].values, "vmed": one["v_ok"].values, "n_datum": 1,
                           "datum_reference": one["datum_reference"].values, "source_file": one["source_file"].values,
                           "raw_values": one["value_raw"].astype(str).str.strip().values})
    many = d[dup]
    g = many.groupby(["st_lower", "t"], sort=False)
    multi = g.agg(n=("v", "size"), n_valid=("is_valid", "sum"), vmin=("v_ok", "min"), vmax=("v_ok", "max"), vmed=("v_ok", "median"),
                  n_datum=("datum_reference", "nunique"), datum_reference=("datum_reference", "first"),
                  source_file=("source_file", "first")).reset_index()
    multi["raw_values"] = g["value_raw"].agg(lambda s: "|".join(sorted(set(s.astype(str).str.strip())))[:200]).values
    agg = pd.concat([single, multi], ignore_index=True)
    counts["duplicate_records_collapsed"] = int((agg["n"] - 1).sum())
    q = pd.Series("good", index=agg.index); why = pd.Series("", index=agg.index)
    has_val = agg["vmed"].notna()
    q[~has_val] = "missing"; why[~has_val] = "empty, non-numeric or sentinel value in the raw record"
    oob = has_val & (agg["n_valid"] == 0)
    q[oob] = "suspect"; why[oob] = f"value outside [{LOW:g}, {HIGH:g}] m"
    conflict = has_val & (agg["n_valid"] > 0) & ((agg["vmax"] - agg["vmin"]).abs() > 1e-9)
    q[conflict] = "suspect"; why[conflict] = "duplicate records at this time with different values"
    dmix = has_val & (agg["n_datum"] > 1)
    q[dmix] = "suspect"; why[dmix] = "duplicate records at this time with different datum metadata"
    agg["quality"] = q; agg["quality_source"] = why
    agg["level_m"] = agg["vmed"].where(agg["quality"] != "missing")
    agg["remark"] = np.where(agg["quality"] == "good", "", "raw value(s): " + agg["raw_values"])
    agg["stream"] = stream
    # rule 5: a day with more than one datum_reference is mixed
    agg["date"] = agg["t"].dt.strftime("%Y-%m-%d")
    nd = agg.groupby(["st_lower", "date"])["datum_reference"].transform("nunique")
    mixed = nd > 1
    agg.loc[mixed & (agg["quality"] == "good"), "quality_source"] = "datum metadata changes within the day"
    agg.loc[mixed & (agg["quality"] == "good"), "quality"] = "suspect"
    agg.loc[mixed, "day_datum"] = "mixed"
    agg.loc[~mixed, "day_datum"] = agg.loc[~mixed, "datum_reference"]
    counts["readings_on_datum_mixed_days"] = int(mixed.sum())
    counts["distinct_times"] = int(len(agg))
    counts["off_hour_readings"] = int((agg["t"].dt.minute != 0).sum())
    counts["hour8_readings_by_minute"] = {str(k): int(v) for k, v in agg.loc[agg["t"].dt.hour == 8, "t"].dt.minute.value_counts().items()}
    return agg


def to_gauges(agg: pd.DataFrame, gm: pd.DataFrame) -> pd.DataFrame:
    a = agg.merge(gm[["gauge_id", "st_lower"]], on="st_lower", how="inner")
    a["cwc_station_code"] = "NWDP:" + a["st_lower"]
    a["obs_time"] = a["t"].dt.strftime("%Y-%m-%dT%H:%M:00+05:30")
    a["obs_date"] = a["date"]
    return a


def apply_handover_flags(a: pd.DataFrame, daily: pd.DataFrame, counts: dict) -> pd.DataFrame:
    """Rule 6: Member 2's SUSPECT_DATUM_OR_SPIKE on a Manual-sourced day marks that day's Manual readings suspect."""
    f = daily[(daily["quality_flag"] == "SUSPECT_DATUM_OR_SPIKE") & (daily["source_type"] == "manual")]
    key = set(zip(f["GaugeID"].str.replace("INDOFLOODS-gauge-", "", regex=False), f["date"].astype(str)))
    hit = pd.Series([k in key for k in zip(a["gauge_id"], a["obs_date"])], index=a.index) & (a["quality"] == "good")
    a.loc[hit, "quality"] = "suspect"
    a.loc[hit, "quality_source"] = "Member 2 daily flag SUSPECT_DATUM_OR_SPIKE (datum switch or spike)"
    counts["handover_suspect_days_manual"] = int(len(key))
    counts["readings_marked_suspect_by_handover_flag"] = int(hit.sum())
    return a


def apply_plausibility(a: pd.DataFrame, catalog: pd.DataFrame, counts: dict, stream: str) -> pd.DataFrame:
    """Rule 6b."""
    from .validate import PLAUSIBLE_FROM_WARNING_M
    w = a["gauge_id"].map(catalog.set_index("gauge_id")["warning_m"].astype(float))
    far = (a["quality"] == "good") & ((a["level_m"] - w).abs() > PLAUSIBLE_FROM_WARNING_M) & (a["gauge_id"] != "679")
    a.loc[far, "quality"] = "suspect"
    a.loc[far, "quality_source"] = (f"more than {PLAUSIBLE_FROM_WARNING_M:g} m from the INDOFLOODS warning level "
                                    + ("(Telemetry datum differs from Reduced Level)" if stream == "telemetry" else "(datum or unit problem, or spike)"))
    counts["readings_marked_suspect_implausible_vs_warning"] = int(far.sum())
    counts["gauges_with_implausible_readings"] = sorted(a.loc[far, "gauge_id"].unique().tolist())
    return a


def availability(a: pd.DataFrame) -> pd.DataFrame:
    """Rule 7, one row per gauge-day of each gauge's observation period (no day skipped)."""
    a = a.copy()
    a["on_hour"] = a["t"].dt.minute == 0
    a["observed"] = a["level_m"].notna()
    per = a.groupby(["gauge_id", "obs_date"]).agg(n_off=("on_hour", lambda s: int((~s).sum())), received=("observed", "sum"),
                                                  datum=("day_datum", "first")).reset_index()
    out = []
    for gid, g in per.groupby("gauge_id"):
        days = pd.date_range(g["obs_date"].min(), g["obs_date"].max(), freq="D").strftime("%Y-%m-%d")
        full = pd.DataFrame({"gauge_id": gid, "date": days}).merge(g.rename(columns={"obs_date": "date"}), on=["gauge_id", "date"], how="left")
        out.append(full)
    av = pd.concat(out, ignore_index=True)
    av["readings_expected"] = 24 + av["n_off"].fillna(0).astype(int)
    av["readings_received"] = av["received"].fillna(0).astype(int)
    av["missing_reason"] = ""
    av["datum_reference"] = av["datum"].fillna("")
    av["expected_basis"] = "TerraSense completeness rule: 24 on-the-hour readings plus recorded off-hour readings"
    return av[["gauge_id", "date", "readings_expected", "readings_received", "missing_reason", "datum_reference", "expected_basis"]]


def stations_and_thresholds(a: pd.DataFrame, gm: pd.DataFrame, catalog: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    rows, th = [], []
    first = a.groupby("gauge_id")["obs_date"].min()
    refs = a.groupby("gauge_id")["day_datum"].agg(lambda s: sorted(set(s) - {"mixed"}))
    cat = catalog.set_index("gauge_id")
    for _, m in gm.iterrows():
        g = m["gauge_id"]
        if g not in first.index:
            continue
        r = refs.get(g, [])
        if g == "679":
            ch = GAUGE_679_NOTE
        elif len(r) <= 1:
            ch = "none known"
        else:
            ch = PER_DAY_NOTE + " -> ".join(r)
        rows.append({"gauge_id": g, "cwc_station_code": "NWDP:" + m["st_lower"], "station_name": m["CWC_Station_variants"],
                     "river": m["CWC_River"], "latitude": m["CWC_Lat"], "longitude": m["CWC_Lon"], "datum": DATUM_TEXT,
                     "datum_changes": ch, "station_type": cat.loc[g, "station_type"] if g in cat.index else ""})
        w = cat.loc[g, "warning_m"] if g in cat.index else np.nan
        if pd.notna(w) and str(w).strip() != "":
            th.append({"gauge_id": g, "cwc_station_code": "NWDP:" + m["st_lower"], "warning_level_m": float(w),
                       "danger_level_m": cat.loc[g, "danger_m"], "highest_flood_level_m": "", "datum": DATUM_TEXT,
                       "effective_from": first[g], "effective_to": "",
                       "remark": "INDOFLOODS warning level; CWC revision history not supplied, applied to the whole period"})
    return pd.DataFrame(rows), pd.DataFrame(th)


def build(extract: pathlib.Path, handover: pathlib.Path, matching: pathlib.Path, out: pathlib.Path) -> dict:
    counts: dict = {"inputs": {}}
    for p in [extract / "cwc_manual_matched_raw.parquet", extract / "cwc_telemetry_matched_raw.parquet",
              handover / "cwc_daily_river_levels.parquet", matching]:
        counts["inputs"][p.name] = hashlib.sha256(p.read_bytes()).hexdigest()
    gm = gauge_map(pd.read_csv(matching))
    catalog = pd.read_csv(ARTIFACTS / "station_catalog.csv", dtype={"gauge_id": str, "station_group": str})
    daily = pd.read_parquet(handover / "cwc_daily_river_levels.parquet", columns=["GaugeID", "date", "source_type", "quality_flag"])
    out.mkdir(parents=True, exist_ok=True)
    streams = {}
    for stream in ("manual", "telemetry"):
        c = counts.setdefault(stream, {})
        raw = pd.read_parquet(extract / f"cwc_{stream}_matched_raw.parquet", columns=RAW_COLS)
        for col in ("st_lower", "rl_zero_raw", "msl_raw", "source_file"):
            raw[col] = raw[col].astype("category")
        agg = clean_stream(raw, stream, c); del raw
        a = to_gauges(agg, gm)
        if stream == "manual":
            a = apply_handover_flags(a, daily, c)
        a = apply_plausibility(a, catalog, c, stream)
        a["reading_type"] = np.where((a["t"].dt.hour == 8) & (a["t"].dt.minute == 0) & (a["t"].dt.second == 0), "single_reading", "hourly")
        c["gauge_rows"] = int(len(a)); c["gauges"] = int(a["gauge_id"].nunique())
        c["quality"] = {k: int(v) for k, v in a["quality"].value_counts().items()}
        c["exact_0800_readings"] = int((a["reading_type"] == "single_reading").sum())
        c["exact_0800_good"] = int(((a["reading_type"] == "single_reading") & (a["quality"] == "good")).sum())
        streams[stream] = a
    m = streams["manual"]
    m[m["reading_type"] == "single_reading"][OBS_COLS].to_parquet(out / "observations.parquet", index=False)
    m[m["reading_type"] == "hourly"][OBS_COLS].to_parquet(out / "hourly_observations.parquet", index=False)
    tl = streams["telemetry"].copy(); tl["reading_type"] = "hourly"
    tl[OBS_COLS].to_parquet(out / "telemetry_observations.parquet", index=False)
    av = availability(m); av.to_parquet(out / "availability.parquet", index=False)
    st, th = stations_and_thresholds(m, gm, catalog)
    st.to_csv(out / "stations.csv", index=False); th.to_csv(out / "thresholds.csv", index=False)
    # 08:00 day-level audit: what Member 2's averaged water_level_0800_m hides
    h8 = m[m["t"].dt.hour == 8].assign(minute=lambda x: x["t"].dt.minute)
    pat = h8.groupby(["gauge_id", "obs_date"])["minute"].agg(lambda s: ",".join(str(v) for v in sorted(set(s))))
    counts["manual"]["gauge_days_by_hour8_minutes"] = {k: int(v) for k, v in pat.value_counts().items()}
    counts["availability"] = {"gauge_days": int(len(av)), "gauges": int(av["gauge_id"].nunique()),
                              "complete_24_hour_days": int((av["readings_received"] >= av["readings_expected"]).sum()),
                              "days_without_any_reading": int((av["readings_received"] == 0).sum())}
    counts["stations"] = int(len(st)); counts["threshold_gauges"] = int(len(th))
    counts["gauges_with_per_day_datum_changes"] = sorted(st.loc[st["datum_changes"].str.startswith(PER_DAY_NOTE), "gauge_id"].tolist())
    counts["unavailable_gauges"] = sorted(set(catalog["gauge_id"]) - set(st["gauge_id"]))
    delivery = {"source": "Central Water Commission (CWC) river water levels, National Water Data Portal (NWDP, NWIC) CKAN packages "
                          "d951a09c-6cf8-470e-be77-e80116f13d34 (Manual - Hourly) and 68600163-c5a0-4327-aa1a-fa7157b86cce "
                          "(Telemetry - Hourly), downloaded by Member 2 on 2026-11-14 and 2026-12-02; converted to the TerraSense "
                          "contract by backend/forecast/cwc/nwdp.py",
                "licence": "NWDP licence field: Other (Open)", "provided_to": "TerraSense team", "delivered_on": "2026-12-02",
                "period": "1991-01-01 to 2026-12-01 (Manual stream; 137 of 155 INDOFLOODS gauges)", "contact": "Member 2",
                "notes": "Built from the raw NWDP CSVs, not from the averaged daily table. Readings_expected is a TerraSense "
                         "completeness rule (24 hourly readings), not a CWC schedule. Warning levels from INDOFLOODS. "
                         "18 gauges in classified Ganga/Brahmaputra/Meghna basins are not released on NWDP."}
    (out / "delivery.json").write_text(json.dumps(delivery, indent=2), encoding="utf-8")
    (out / "NWDP_BUILD_REPORT.json").write_text(json.dumps(counts, indent=2, default=str), encoding="utf-8")
    return counts


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--extract", required=True); ap.add_argument("--handover", required=True)
    ap.add_argument("--matching", required=True); ap.add_argument("--out", default=str(CWC_RECEIVED))
    a = ap.parse_args(argv)
    c = build(pathlib.Path(a.extract), pathlib.Path(a.handover), pathlib.Path(a.matching), pathlib.Path(a.out))
    print(json.dumps(c, indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
