"""River-level reading quality policy. One definition, used by the validator, the level features and the labels.

    quality     primary features and targets    "including_estimated" analysis    notes
    good        used                            used
    estimated   NOT used                        used, flagged (level_uses_estimated = 1)   evaluated separately
    suspect     NOT used                        NOT used                           excluded everywhere
    missing     NOT used (no value)             NOT used

Excluded readings are never replaced by interpolated or carried-forward values: they are simply absent, and every
feature that needed them is missing (NaN) instead.
"""
from __future__ import annotations

import pandas as pd

QUALITY_POLICY = {"good": "primary", "estimated": "separate", "suspect": "excluded", "missing": "excluded"}
POLICIES = {"primary": frozenset({"good"}), "including_estimated": frozenset({"good", "estimated"})}
QUALITY_ORDER = ["good", "estimated", "suspect", "missing"]     # worst last


def check_policy(policy: str) -> frozenset:
    if policy not in POLICIES:
        raise ValueError(f"unknown quality policy {policy!r}; use one of {sorted(POLICIES)}")
    return POLICIES[policy]


def eligible_mask(readings: pd.DataFrame, policy: str = "primary") -> pd.Series:
    """True for readings with a numeric level whose quality the policy accepts. Unknown quality codes are excluded."""
    allowed = check_policy(policy)
    q = readings["quality"].astype("string").str.strip().str.lower() if "quality" in readings else pd.Series("missing", index=readings.index)
    return q.isin(allowed).fillna(False) & pd.to_numeric(readings["level_m"], errors="coerce").notna()
