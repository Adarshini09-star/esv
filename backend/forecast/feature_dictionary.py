"""The feature dictionary: every feature the shared pipeline can produce, with source, unit and time definition.

This list is the single source of truth. The pipeline refuses to emit a column that is not in it, the tests check that
every emitted column is documented, and docs/forecast/FEATURE_DICTIONARY.md is generated from it
(`python -m backend.forecast.feature_dictionary --markdown`).

Time notation: D is the issue date; the issue time t is 08:00 IST on D (backend/forecast/config.py). "IPED day d" is
IPED's daily value labelled d. Every rainfall feature uses IPED days D-L and earlier only, L = RAIN_LAG_DAYS = 2.

Not features, by rule: anything derived from an observed peak or from a flood outcome (V2's flag_target_extreme, event
counts, minimum recorded exceedance, datum-caution flags), and the 1990-2015 socio-economic attributes.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass


@dataclass(frozen=True)
class Feature:
    name: str
    group: str            # rainfall | rainfall_quality | calendar | static | station | level | level_quality
    unit: str
    source: str
    time_definition: str
    missing: str          # what happens when inputs are missing
    status: str = "available"   # available | contract_only (needs CWC data) | analysis_only
    note: str = ""


IPED = "IPED daily catchment rainfall (Peringiyil et al., 2025), area-weighted over the INDOFLOODS catchment; M1/IPED/iped_daily_catchment.parquet"
STATIC_SRC = "INDOFLOODS catchment_characteristics_indofloods.csv (Kuntla & Saharia, 2025)"
STATION_SRC = "backend/research/data/stations.csv (INDOFLOODS metadata + CWC gauge inventory; Stage 6 station typing)"
CWC = "CWC water-level observations, Manual stream (NWDP; validated delivery in data/cwc/validated, contract in docs/forecast/CWC_DATA_CONTRACT.md)"
MISSING_WINDOW = "NaN if any IPED day in the window is missing; the window's missing-day count is reported separately"

from .config import RAIN_LAG_DAYS as L

_rain = []
for k in (1, 3, 5, 7, 10, 30):
    _rain.append(Feature(f"rain_{k}d_mm", "rainfall", "mm", IPED, f"Sum of the {k} IPED day(s) D-{k + L - 1} .. D-{L} (catchment mean)", MISSING_WINDOW,
                         note=(f"Same definition as API_{k}d_mm in M1/IPED/scripts/event_feature_extractor.py, which ends at D-1; here it ends at D-{L} "
                               "because of the 08:00 IST issue time") if k in (1, 3, 5, 7, 10) else "Rolling 30-day sum"))
for k, tag in ((0.85, "085"), (0.90, "090")):
    _rain.append(Feature(f"api_k{tag}_mm", "rainfall", "mm", IPED,
                         f"Antecedent precipitation index: sum over j = 1..10 of P(D-{L}-j+1) x {k}^j (newest day D-{L})", "NaN if any of the 10 days is missing",
                         note=f"Same as API_decay_k{int(k*100)}_mm in the IPED event extractor, shifted to end at D-{L}"))
_rain += [
    Feature("rain_spread_1d_mm", "rainfall", "mm", IPED, f"IPED ensemble standard deviation for day D-{L} (catchment mean)", "NaN if missing"),
    Feature("rain_spread_mean_10d_mm", "rainfall", "mm", IPED, f"Mean of the ensemble standard deviation over IPED days D-{9 + L} .. D-{L}",
            "Mean of available days (as in the IPED event extractor); NaN if all 10 are missing"),
    Feature("rain_missing_days_10d", "rainfall_quality", "days", IPED, f"Number of IPED days D-{9 + L} .. D-{L} with no rainfall value", "Never missing"),
    Feature("rain_missing_days_30d", "rainfall_quality", "days", IPED, f"Number of IPED days D-{29 + L} .. D-{L} with no rainfall value", "Never missing"),
    Feature("rain_missing_area_fraction_10d", "rainfall_quality", "fraction (0-1)", IPED,
            f"Mean IPED missing_area_fraction over days D-{9 + L} .. D-{L} (share of the catchment without grid coverage)", "NaN if all 10 are missing"),
]

CALENDAR = [
    Feature("issue_month", "calendar", "month (1-12)", "issue time", "Calendar month of D (IST)", "Never missing"),
    Feature("month_sin", "calendar", "unitless", "issue time", "sin(2 pi (month - 1) / 12)", "Never missing"),
    Feature("month_cos", "calendar", "unitless", "issue time", "cos(2 pi (month - 1) / 12)", "Never missing"),
    Feature("is_monsoon", "calendar", "0/1", "issue time", "1 if D falls in June-September (south-west monsoon)", "Never missing"),
    Feature("issue_year", "calendar", "year", "issue time", "Calendar year of D", "Never missing", status="analysis_only",
            note="For temporal analysis and splits; not a default model input (it would let a model learn calendar trends)"),
]

# Static catchment attributes: chosen, not copied wholesale. Units from INDOFLOODS' variable description where it states
# them, WorldClim conventions for climate; otherwise "as published (unit not stated)".
_AS_PUB = "as published (unit not stated in INDOFLOODS documentation)"
STATIC = [
    Feature("catchment_area_km2", "static", "km2", "INDOFLOODS metadata_indofloods.csv ('Catchment Area', delineated from the catchment shapefile)", "Static", "NaN if missing; never imputed by the pipeline"),
    Feature("drainage_area", "static", _AS_PUB, STATIC_SRC, "Static", "As above"),
    Feature("stream_order", "static", "Strahler order", STATIC_SRC, "Static", "As above"),
    Feature("catchment_relief", "static", _AS_PUB, STATIC_SRC, "Static", "As above"),
    Feature("relief_ratio", "static", "ratio", STATIC_SRC, "Static", "As above"),
    Feature("drainage_density", "static", _AS_PUB, STATIC_SRC, "Static", "As above"),
    Feature("form_factor", "static", "ratio", STATIC_SRC, "Static", "As above"),
    Feature("circularity_ratio", "static", "ratio", STATIC_SRC, "Static", "As above"),
    Feature("compactness_coefficient", "static", "ratio", STATIC_SRC, "Static", "As above"),
    Feature("sinuosity_index", "static", "ratio", STATIC_SRC, "Static", "As above"),
    Feature("maximal_flow_length", "static", _AS_PUB, STATIC_SRC, "Static", "As above"),
    Feature("catchment_length", "static", _AS_PUB, STATIC_SRC, "Static", "As above"),
    Feature("basin_magnitude", "static", "count", STATIC_SRC, "Static", "As above"),
    Feature("channel_frequency", "static", _AS_PUB, STATIC_SRC, "Static", "As above"),
    Feature("ruggedness_number", "static", _AS_PUB, STATIC_SRC, "Static", "As above"),
    Feature("annual_precipitation_mm", "static", "mm", STATIC_SRC + " (WorldClim Bio12)", "Climatological normal", "As above"),
    Feature("precip_wettest_month_mm", "static", "mm", STATIC_SRC + " (WorldClim Bio13)", "Climatological normal", "As above"),
    Feature("precip_wettest_quarter_mm", "static", "mm", STATIC_SRC + " (WorldClim Bio16)", "Climatological normal", "As above"),
    Feature("precip_seasonality_cv", "static", "% (coefficient of variation)", STATIC_SRC + " (WorldClim Bio15)", "Climatological normal", "As above"),
    Feature("annual_mean_temperature_c", "static", "degC", STATIC_SRC + " (WorldClim Bio1)", "Climatological normal", "As above"),
    Feature("climate_class", "static", "category", STATIC_SRC + " (Koppen-Geiger major group)", "Static", "'No dominant class' kept as published; NaN if missing"),
    Feature("land_cover", "static", "category", STATIC_SRC + " (ESA CCI-LC 2015)", "Static (2015 snapshot)", "As above"),
    Feature("soil_type", "static", "category", STATIC_SRC + " (WRB)", "Static", "As above"),
    Feature("lithology", "static", "category", STATIC_SRC + " (GLiM)", "Static", "As above"),
]
STATIC_SOURCE_COLUMNS = {
    "catchment_area_km2": "Catchment Area", "drainage_area": "Drainage Area", "stream_order": "Stream Order",
    "catchment_relief": "Catchment Relief", "relief_ratio": "Relief Ratio", "drainage_density": "Drainage Density",
    "form_factor": "Form Factor", "circularity_ratio": "Circularity Ratio", "compactness_coefficient": "Compactness Coefficient",
    "sinuosity_index": "Sinuosity Index", "maximal_flow_length": "Maximal Flow Length", "catchment_length": "Catchment Length",
    "basin_magnitude": "Basin Magnitude", "channel_frequency": "Channel Frequency", "ruggedness_number": "Ruggedness Number",
    "annual_precipitation_mm": "Annual Precipitation", "precip_wettest_month_mm": "Precipitation of Wettest Month",
    "precip_wettest_quarter_mm": "Precipitation of Wettest Quarter", "precip_seasonality_cv": "Precipitation Seasonality",
    "annual_mean_temperature_c": "Annual Mean Temperature", "climate_class": "KoppenGeiger Climate Type",
    "land_cover": "Land cover", "soil_type": "Soil type", "lithology": "lithology type",
}
EXCLUDED_STATIC = {
    "1990-2015 socio-economic (GDP PPP, GDP per capita, HDI, night light, road density, urban %, population)":
        "Dated 1990-2015; out of date for any issue time after 2015 and not a physical flood driver. Excluded from forecasting models.",
    "Elongation Ratio": "Published values are about 1e-10 for every catchment (a unit or computation error), so they carry no information.",
    "Stream counts and lengths by order (1st-8th), bifurcation and length ratios": "48 highly collinear morphometry columns; "
        "stream order, basin magnitude, channel frequency and drainage density summarise them. Can be revisited after a first model.",
    "Remaining WorldClim temperature and dry-season precipitation variables": "Weakly related to flood generation; the wet-season and annual values are kept.",
}

STATION = [
    Feature("latitude", "station", "degrees N", STATION_SRC, "Static", "Never missing for the 155 gauges"),
    Feature("longitude", "station", "degrees E", STATION_SRC, "Static", "Never missing for the 155 gauges"),
    Feature("station_type", "station", "category: river | reservoir | barrage | unknown", STATION_SRC, "Static (Stage 6 typing)", "'unknown' where evidence was insufficient (41 gauges)"),
    Feature("is_regulated", "station", "0/1", STATION_SRC, "1 if station_type is reservoir or barrage", "Unknown types are 0 and are reported separately"),
    Feature("stage_only", "station", "0/1", STATION_SRC + " (streamflow_entries = 0)", "Static", "Never missing"),
    Feature("warning_level_m", "station", "m (gauge datum)", STATION_SRC, "Threshold as published; the date it took effect is not yet known",
            "Never missing", status="available",
            note="Context only: used to express levels relative to warning and to define labels. Not a stand-alone model input, because it identifies the gauge."),
    Feature("danger_level_m", "station", "m (gauge datum)", STATION_SRC, "As above", "NaN at gauges 562 and 636", status="available",
            note="Context only, as above"),
]

_LV = "Latest eligible reading at or before t (08:00 IST on D: the exact 08:00 Manual reading when it exists); eligible = good under the primary quality policy (good or estimated under including_estimated)"
LEVEL = [
    Feature("level_m", "level", "m (gauge datum)", CWC, _LV, "NaN if no reading within 36 h before t", status="contract_only"),
    Feature("level_obs_time", "level", "ISO 8601 with offset", CWC, "Timestamp of that reading", "NaN if none", status="contract_only"),
    Feature("level_age_hours", "level_quality", "hours", CWC, "t minus level_obs_time", "NaN if none", status="contract_only"),
    Feature("level_minus_warning_m", "level", "m", CWC + " and the dated CWC thresholds", "level_m minus the warning level in force on the date of that reading (dated thresholds; never the latest value)",
            "NaN if either is missing", status="contract_only"),
    Feature("level_change_1d_m", "level", "m", CWC, "level_m minus the latest eligible reading at or before t - 24 h (within 12 h of it); excluded readings are never substituted", "NaN if either reading is missing or excluded", status="contract_only"),
    Feature("level_change_3d_m", "level", "m", CWC, "As above with t - 72 h", "As above", status="contract_only"),
    Feature("level_change_7d_m", "level", "m", CWC, "As above with t - 168 h", "As above", status="contract_only"),
    Feature("level_max_30d_m", "level", "m (gauge datum)", CWC, "Maximum eligible reading in (t - 30 d, t]", "NaN if fewer than 15 days with an eligible reading in the window", status="contract_only"),
    Feature("level_readings_30d", "level_quality", "count", CWC, "Number of days with at least one eligible reading in (t - 30 d, t]", "Never missing", status="contract_only"),
    Feature("level_readings_excluded_30d", "level_quality", "count", CWC,
            "Readings in (t - 30 d, t] not used under the quality policy (suspect, missing, and estimated under the primary policy)",
            "Never missing", status="contract_only"),
    Feature("level_uses_estimated", "level_quality", "0/1", CWC,
            "1 if any value above used an estimated reading (only possible under the including_estimated policy)", "Never missing",
            status="contract_only", note="Rows with 1 are evaluated separately from good-only rows"),
    Feature("level_quality_worst_30d", "level_quality", "category: good | suspect | estimated | missing", CWC,
            "Worst quality flag among readings in (t - 30 d, t]", "'missing' if there are no readings", status="contract_only"),
]

FEATURES = _rain + CALENDAR + STATIC + STATION + LEVEL
BY_NAME = {f.name: f for f in FEATURES}

# Never allowed as inputs to a forecasting model (target leakage or outcome-derived).
FORBIDDEN_FEATURES = {
    "flag_target_extreme": "V2 feature derived from the observed peak (target leakage).",
    "min_recorded_exceedance_m": "Derived from observed peaks.",
    "datum_caution": "Derived from observed peaks; used only to filter and report, never as an input.",
    "n_events": "Count of recorded floods over all years: encodes outcomes, including future ones.",
    "station_flag_target_extreme": "Derived from flag_target_extreme.",
    "peak_flood_level_m": "The outcome.", "exceedance_m": "The outcome.", "Event Duration (days)": "Outcome.",
    "Flood Type": "Outcome.", "Peak Discharge Q (cumec)": "Outcome.",
}


def markdown() -> str:
    lines = ["# Forecasting feature dictionary", "",
             "Generated from `backend/forecast/feature_dictionary.py` (do not edit by hand). D = issue date; t = 08:00 IST on D.", ""]
    for group in ("rainfall", "rainfall_quality", "calendar", "static", "station", "level", "level_quality"):
        rows = [f for f in FEATURES if f.group == group]
        lines += [f"## {group.replace('_', ' ').capitalize()}", "", "| Feature | Unit | Source | Time definition | Missing values | Status | Note |",
                  "| --- | --- | --- | --- | --- | --- | --- |"]
        lines += [f"| `{f.name}` | {f.unit} | {f.source} | {f.time_definition} | {f.missing} | {f.status} | {f.note} |" for f in rows]
        lines.append("")
    lines += ["## Excluded static attributes", "", "| Attribute | Reason |", "| --- | --- |"]
    lines += [f"| {k} | {v} |" for k, v in EXCLUDED_STATIC.items()]
    lines += ["", "## Never allowed as model inputs", "", "| Name | Reason |", "| --- | --- |"]
    lines += [f"| `{k}` | {v} |" for k, v in FORBIDDEN_FEATURES.items()]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    if "--markdown" in sys.argv:
        sys.stdout.write(markdown())
