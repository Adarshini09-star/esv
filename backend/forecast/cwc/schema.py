"""Data contract for the river-level dataset requested from the Central Water Commission (CWC).

Request: daily water levels for the 155 INDOFLOODS gauges, 1991-01-01 to 2020-12-31 (and, asked separately, historical
hourly monsoon readings). The delivery is placed in data/cwc/received/ and checked by backend/forecast/cwc/validate.py.

    python -m backend.forecast.cwc.schema --markdown   # data dictionary (docs/forecast/CWC_DATA_CONTRACT.md tables)
    python -m backend.forecast.cwc.schema --json       # machine-readable schema (data/cwc/schema/cwc_contract.schema.json)
    python -m backend.forecast.cwc.schema --templates  # header-only CSV templates (data/cwc/templates/)
"""
from __future__ import annotations

import json
import pathlib
import sys
from dataclasses import asdict, dataclass

REQUEST_PERIOD = ("1991-01-01", "2020-12-31")
QUALITY = ["good", "estimated", "suspect", "missing"]
READING_TYPES = ["single_reading", "daily_mean", "daily_max", "hourly"]
FORBIDDEN_SOURCE_WORDS = ("fixture", "synthetic", "simulated", "test data", "dummy", "fake", "example")


@dataclass(frozen=True)
class Col:
    name: str
    type: str          # string | date | datetime_tz | float | int | enum
    required: bool
    unit: str
    description: str
    allowed: tuple = ()


FILES = {
    "stations.csv": [
        Col("gauge_id", "string", True, "-", "INDOFLOODS gauge number (e.g. 739). Must be one of the 155 INDOFLOODS gauges."),
        Col("cwc_station_code", "string", True, "-", "CWC's own station code (as used on India-WRIS or in CWC registers)."),
        Col("station_name", "string", True, "-", "Station name as given by CWC."),
        Col("river", "string", False, "-", "River / tributary."),
        Col("latitude", "float", False, "degrees N", "Station latitude as given by CWC (used to cross-check the INDOFLOODS coordinates)."),
        Col("longitude", "float", False, "degrees E", "Station longitude as given by CWC."),
        Col("datum", "string", True, "-", "Gauge datum the levels refer to (e.g. 'GTS', 'local gauge zero 245.00 m above MSL')."),
        Col("datum_changes", "string", False, "-", "Any datum change with its date, or 'none known'."),
        Col("station_type", "string", False, "-", "River gauge, dam, barrage or reservoir, if CWC records it."),
    ],
    "observations.csv": [
        Col("gauge_id", "string", True, "-", "INDOFLOODS gauge number."),
        Col("cwc_station_code", "string", True, "-", "CWC station code (must match stations.csv)."),
        Col("obs_time", "datetime_tz", True, "ISO 8601 with UTC offset", "Time of the reading, e.g. 2005-08-10T08:00:00+05:30. For a daily summary: the end of the day it summarises."),
        Col("obs_date", "date", True, "YYYY-MM-DD (IST)", "The date of the reading in IST (redundant check on obs_time)."),
        Col("level_m", "float", False, "m above the gauge datum", "Water level. Empty only when quality is 'missing'."),
        Col("reading_type", "enum", True, "-", "What the value is.", tuple(READING_TYPES)),
        Col("quality", "enum", True, "-", "Data-quality indicator from CWC, mapped to these four values (keep CWC's original code in quality_source).", tuple(QUALITY)),
        Col("quality_source", "string", False, "-", "CWC's original quality code or remark, unchanged."),
        Col("remark", "string", False, "-", "Free text from CWC (e.g. gauge washed away)."),
    ],
    "availability.csv": [
        Col("gauge_id", "string", True, "-", "INDOFLOODS gauge number."),
        Col("date", "date", True, "YYYY-MM-DD (IST)", "One row per day in the requested period."),
        Col("readings_expected", "int", True, "count", "Readings CWC normally takes that day (e.g. 1, 3, or 24 in monsoon)."),
        Col("readings_received", "int", True, "count", "OBSERVED readings delivered for that day: rows with a numeric level_m and quality good, estimated or suspect. Do NOT count placeholder rows with quality = missing; they record expected readings that were not observed."),
        Col("missing_reason", "string", False, "-", "Why readings are missing (not observed, instrument fault, not digitised...)."),
    ],
    "thresholds.csv": [
        Col("gauge_id", "string", True, "-", "INDOFLOODS gauge number."),
        Col("cwc_station_code", "string", True, "-", "CWC station code."),
        Col("warning_level_m", "float", True, "m above the gauge datum", "Warning level in force during the period below."),
        Col("danger_level_m", "float", False, "m above the gauge datum", "Danger level in force during the period below."),
        Col("highest_flood_level_m", "float", False, "m above the gauge datum", "Highest flood level on record, with its date in remark if known."),
        Col("datum", "string", True, "-", "Datum of these levels (must match the observations)."),
        Col("effective_from", "date", True, "YYYY-MM-DD", "First day these levels applied."),
        Col("effective_to", "date", False, "YYYY-MM-DD", "Last day they applied; empty if still in force."),
        Col("remark", "string", False, "-", "Reason for a revision, if known."),
    ],
}
OPTIONAL_FILES = {"hourly_observations.csv": "observations.csv",     # same columns, reading_type = hourly (separate request)
                  "telemetry_observations.csv": "observations.csv"}  # a second stream (e.g. CWC Telemetry): validated and
                                                                     # hashed, but never used for eligibility, labels or targets
# Any of these tables may be delivered as Parquet instead of CSV (same name, .parquet), e.g. for millions of hourly readings.

DELIVERY_FIELDS = {
    "source": "Organisation and system the data came from (e.g. 'Central Water Commission, India-WRIS download').",
    "licence": "Terms of use as stated by the provider, including any redistribution limits.",
    "provided_to": "Who received it (project guide / college).",
    "delivered_on": "Date received (YYYY-MM-DD).",
    "period": "Period covered, e.g. '1991-01-01 to 2020-12-31'.",
    "contact": "Provider contact or request reference number.",
    "notes": "Anything the provider said about methods, units, datums or gaps.",
}


def as_json() -> dict:
    return {"request_period": REQUEST_PERIOD, "quality_values": QUALITY, "reading_types": READING_TYPES,
            "files": {f: [asdict(c) for c in cols] for f, cols in FILES.items()},
            "optional_files": OPTIONAL_FILES, "delivery_json": DELIVERY_FIELDS}


def markdown() -> str:
    out = []
    for f, cols in FILES.items():
        out += [f"### `{f}`", "", "| Column | Type | Required | Unit | Description |", "| --- | --- | --- | --- | --- |"]
        for c in cols:
            allowed = f" Allowed: {', '.join('`'+a+'`' for a in c.allowed)}." if c.allowed else ""
            out.append(f"| `{c.name}` | {c.type} | {'yes' if c.required else 'no'} | {c.unit} | {c.description}{allowed} |")
        out.append("")
    out += ["### `delivery.json`", "", "| Field | Meaning |", "| --- | --- |"] + [f"| `{k}` | {v} |" for k, v in DELIVERY_FIELDS.items()]
    return "\n".join(out) + "\n"


def write_templates(root: pathlib.Path) -> None:
    t = root / "templates"; t.mkdir(parents=True, exist_ok=True)
    for f, cols in FILES.items():
        (t / f).write_text(",".join(c.name for c in cols) + "\n", encoding="utf-8")
    (t / "hourly_observations.csv").write_text(",".join(c.name for c in FILES["observations.csv"]) + "\n", encoding="utf-8")
    (t / "delivery.json").write_text(json.dumps({k: "" for k in DELIVERY_FIELDS}, indent=2) + "\n", encoding="utf-8")
    s = root / "schema"; s.mkdir(parents=True, exist_ok=True)
    (s / "cwc_contract.schema.json").write_text(json.dumps(as_json(), indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    if "--markdown" in sys.argv:
        sys.stdout.write(markdown())
    elif "--json" in sys.argv:
        print(json.dumps(as_json(), indent=2))
    elif "--templates" in sys.argv:
        from ..config import CWC_DIR
        write_templates(CWC_DIR); print(f"templates written to {CWC_DIR / 'templates'}")
