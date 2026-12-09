"""Paths and fixed definitions for the forecasting research infrastructure (Phase 2, 1 December 2026).

Nothing here trains a model. Two prediction tasks are defined (flood occurrence, future river level) at 24 and 48 hours.
Both use CWC river-level observations (Manual stream, NWDP; docs/forecast/CWC_0800_INTEGRATION.md).

Issue time (working decision, 3 December 2026; subject to project-guide approval)
    A forecast is issued at 08:00 IST (02:30 UTC) on an issue date D: the time of CWC's scheduled morning gauge reading,
    so the issue observation and the 24 h / 48 h targets are the exact 08:00 readings on D, D+1 and D+2. This replaces
    08:30 IST (the IMD rainfall-day boundary), which fell 30 minutes after the CWC reading.
Rainfall day (conservative assumption)
    IPED's daily value for date d is treated as possibly accumulating until 08:30 IST on d+1. At 08:00 IST on D, IPED
    day D-1 may still be accumulating (until 08:30 on D), so the most recent day that may be used is D-2
    (RAIN_LAG_DAYS = 2). With the earlier 08:30 issue time D-1 was safe; keeping D-1 at 08:00 could leak up to 30
    minutes of rain. If IPED's day d in fact ends at 08:30 IST on d, this loses a day of information but never leaks.
    UNRESOLVED (checked 3 December 2026): the supplied IPED material (Member 1 handover: NetCDF time axis "days since
    1991-01-01" with no hour; inspection, validation, preprocessing and verification reports) says IPED is built from
    IMD station observations but does not state the rainfall-day boundary. D-2 is leak-free under either convention
    (day d ending 08:30 on d, or 08:30 on d+1); D-1 is leak-free only under the first. Keep D-2 until the IPED
    publication or its authors confirm the convention.
"""
import os
import pathlib
from datetime import time, timedelta, timezone

ROOT = pathlib.Path(__file__).resolve().parents[2]
HERE = pathlib.Path(__file__).resolve().parent
ARTIFACTS = HERE / "artifacts"

IST = timezone(timedelta(hours=5, minutes=30))
ISSUE_TIME_OF_DAY_IST = time(8, 0)
ISSUE_TIME_TEXT = "08:00 IST"
ISSUE_TIME_STATUS = "working decision (3 December 2026), subject to project-guide approval"
HORIZONS_H = (24, 48)
RAIN_LAG_DAYS = 2                      # the newest rainfall day usable at issue date D is D - RAIN_LAG_DAYS (see above)

DATA_DIR = pathlib.Path(os.environ.get("TERRASENSE_DATA_DIR", ROOT / "data"))
IPED_PATH = pathlib.Path(os.environ.get("TERRASENSE_IPED_PATH", DATA_DIR / "external" / "iped" / "iped_daily_catchment.parquet"))
CWC_DIR = pathlib.Path(os.environ.get("TERRASENSE_CWC_DIR", DATA_DIR / "cwc"))
CWC_RECEIVED = CWC_DIR / "received"          # files exactly as delivered (never edited)
CWC_VALIDATED = CWC_DIR / "validated"        # written only by `python -m backend.forecast.cwc.validate --write`

# Temporal blocks (Phase 1 audit, section "Splitting strategy")
TRAIN_YEARS = (1991, 2010)
VALIDATION_YEARS = (2011, 2015)
TEST_YEARS = (2016, 2020)
SPLIT_GAP_DAYS = 30                     # >= longest feature window (30 d) and >= the longest horizon (2 d)
LONGEST_FEATURE_WINDOW_DAYS = 30
