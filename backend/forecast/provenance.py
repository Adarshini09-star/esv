"""Provenance for every input: what it is, where it came from and when it applies.

Every value the forecasting API returns, or would pass to a model, is an InputRecord. The `kind` decides how the
interface labels it. Kinds never mix silently: a model trained on one rainfall product is not fed another.
"""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any, Optional


class InputKind(str, Enum):
    OBSERVED_LEVEL = "observed_level"                    # CWC river level, from a validated delivery only
    HISTORICAL_RAINFALL_IPED = "historical_rainfall_iped"  # IPED daily catchment rainfall (1991-2023)
    FORECAST_RAINFALL = "forecast_rainfall"              # not accepted until a compatibility study is documented
    MANUAL_SCENARIO = "manual_scenario"                  # typed in by a person; never an observation
    STATIC_CATCHMENT = "static_catchment"                # INDOFLOODS catchment attributes
    STATION_METADATA = "station_metadata"                # coordinates, station type, thresholds
    CALENDAR = "calendar"                                # derived from the issue time only


ACCEPTED_REQUEST_KINDS = {InputKind.MANUAL_SCENARIO.value, InputKind.OBSERVED_LEVEL.value}
REJECTED_REQUEST_KINDS = {
    InputKind.FORECAST_RAINFALL.value: "Forecast rainfall is not accepted: no compatibility study between a forecast product "
                                       "and IPED (the training rainfall) has been documented.",
}


@dataclass
class InputRecord:
    name: str
    value: Any
    unit: str
    kind: str
    source: str
    observed_at: Optional[str]          # the time the value refers to (for a window: its end)
    retrieved_at: Optional[str]         # when TerraSense obtained it (dataset build or delivery time)
    window: Optional[str] = None        # e.g. "IPED days D-10 .. D-1"
    warnings: list = field(default_factory=list)

    def to_dict(self) -> dict:
        d = asdict(self)
        v = d["value"]
        if isinstance(v, float) and not math.isfinite(v):
            d["value"] = None            # missing stays missing (JSON null), with a warning
        if d["value"] is None and not d["warnings"]:
            d["warnings"] = ["missing"]
        return d
