# Data provenance: every displayed metric

> **Integrated version (Stage 7, 2026-11-28).** Carried over from Stage 6 with file paths updated to the integrated repository. The rules and content are unchanged; the original is in `stage6_original/`.

Every value in an API response is an object `{value, kind, source, note?, unit?}`. `kind` is one of: `observed`, `metadata`, `derived`, `model_input`, `model_estimate`, `unavailable`, `not_applicable`. The UI shows `kind` as a tag next to each value.

## Versioned data files

The files are in `backend/research/data/`, built by `research/scripts/build_research_data.py`; their hashes are in `data/manifest.json`.

| File | Built from (all read-only) |
|---|---|
| `events.csv` (4,548 rows) | INDOFLOODS raw `floodevents_indofloods.csv` and `metadata_indofloods.csv` (thresholds) · `research/data_versions/event_classification_v4.parquet` · `stage3/outputs/events_prepared.parquet` (frozen model inputs; sha256 checked) |
| `stations.csv` (155 rows) | `research/data_versions/station_metadata_v2.csv` · CWC/INDOFLOODS gauge inventory (location, basin, record end) · Stage 3 `station_mapping()` (same-station aliases) |
| `model/lr_setC_frozen.joblib` | Byte copy of `stage5/outputs/lr_setC_reconstructed.joblib` (identical sha256), the reconstructed Stage 3 LR set C |
| `research_presentation_v1.1.json` | Copy of `research/configs/research_presentation_v1.1.json` (v1.0 kept unchanged as the earlier version; v1.1 only adds the period statements): disclaimer, labels, definitions, eligibility, caveats |

## Station view

| Displayed | Meaning | Kind | Source |
|---|---|---|---|
| Station name, river, basin, state, gauge id | Identification | metadata | INDOFLOODS / CWC inventory |
| Station Classification (type, basis, evidence, confidence, sources, previous type) | Approved station type and its evidence | metadata | station_metadata_v2 (Stage 5 review + Stage 5R Decision 3) |
| Warning level, danger level | Gauge thresholds as published | metadata | CWC/INDOFLOODS inventory |
| Historical Severe-Flood Rate | severe ÷ included events at the station group | derived | INDOFLOODS events + classification v4 |
| National average (when used) | severe ÷ included events at all stations | derived | Same; always labelled "National average" |
| Earlier Recorded Events: recorded, included, without danger level, excluded by reason | Counts behind the rate | derived | Same |
| Period | First included start to last included end | derived | Same |
| Experimental probabilities: "n of m events" | Count of events meeting every eligibility rule | derived | Backend eligibility rules |
| Recorded events table | Per event: start, peak, reached danger level, included/excluded, probability available | observed / derived | INDOFLOODS + v4 |

## Event view

| Displayed | Meaning | Kind | Source |
|---|---|---|---|
| Start, end, duration, peak level, peak date, peak discharge, published flood type | As published | observed | INDOFLOODS flood events (a missing discharge is shown as "not recorded") |
| Reached danger level | peak ≥ danger level | derived | Computed; matches the published flood type for every event |
| Data-quality review | Category text and version | derived | Classification v4 |
| Model period | Train (before 2010), validation (2010–15), test (2016–20), or not in model data | metadata | Stage 3 split |
| Period statement (top of the probability panel) | "In-sample: this event was used during model fitting." (before 2016) or "Held-out test period: these years were already used once for evaluation." (2016–2020) | metadata | Stage 3 split + config v1.1 |
| **Historical Rainfall Context**: 1-day window, 3-, 7- and 10-day totals | EM-Earth catchment means, the frozen model inputs T1d, T3d, T7d, T10d | model_input | EM-Earth (Tang et al. 2022) via INDOFLOODS. **Historical (1950–2019), not live.** Window: see caveat |
| Historical rate at event start, earlier events | Leakage-safe history: only events that ended before this event began | model_input | Stage 3 `add_history` (frozen) |
| **Experimental Model Probability** | Frozen LR set C, computed at request time | model_estimate | Model file sha256 shown in the source string |
| Explanation bars | Exact log-odds shift per group relative to the average training event | model_estimate | Coefficients and scaler of the frozen model |

**Rainfall timing caveat** (shown on every event and in the disclaimer):
> The rainfall accumulation window may include rainfall after the warning-level crossing because INDOFLOODS records the event start date, not the exact warning-crossing time. These values are not confirmed rainfall-before-warning measurements.

## Values that are never shown

- No live or simulated readings.
- No alert levels, thresholds or colour bands.
- No synthetic values. The two test-only fixtures (a new station; one blanked rainfall value) exist only in temporary test folders.
