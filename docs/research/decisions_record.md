# Part 1: record of the approved Stage 5R decisions

> **Integrated version (Stage 7, 2026-11-28).** Carried over from Stage 6 with file paths updated to the integrated repository. The rules and content are unchanged; the original is in `stage6_original/`.

All artifacts are in `research/data_versions/`; the lineage, hashes, statuses and dates are in `research/data_versions/MANIFEST.json`. Earlier files are unchanged: their hashes were verified before and after writing.

## Decision 1: classification v3 (terminology corrected)

**The problem with the original artifact.** `stage5r/data_versions/event_classification_v3_APPROVED.parquet` has correct classifications, but its labelling misleads:
- the file name and the `classification_version` column mark all 4,548 rows "v3_approved", although only 5 rows changed in v3;
- its manifest recorded no approval dates;
- the "APPROVED" label was applied before you confirmed the decision as final.

**Correction.**
- The original file is **kept unchanged as an audit artifact**, marked "SUPERSEDED by v3.1" in the new manifest.
- **`event_classification_v3.1.parquet`** has identical classifications (checked row by row) and adds per-row lineage:
  - `classification_v1`, `classification_v2`, `classification_v3`;
  - `reason_v1`, `reason_v2`, `reason_v3`;
  - `evidence_source_v3`, `station_type_at_v3`;
  - `last_changed_in`;
  - `dataset_version = "v3.1"`.
- **Status:** approved. Approval was given in the Stage 5 review on 2026-11-26 and confirmed in principle, with the terminology correction, on 2026-11-27.
- **The five changed events:** Panam ×3, Mettur ×1 and Bhadra ×1 move to `12_reservoir_regulated_level`; Akhuapada is unchanged.
- **No performance claim.** All five events start in 2018–2019, inside the already-used test period. The frozen Stage 3 classifier was not retrained or modified.

## Decision 2: rainfall source (documentation only)

- **The frozen model keeps EM-Earth.** No switch was made and no retraining done. Aligned IPED is recorded as a promising alternative for future *regression* research.
- **Findings (pre-2016 development data only):**
  - On the comparable subset, aligned IPED gave a modest regression advantage, about **1–4 cm lower MAE**.
  - For the approved temporal classifier there was **no detectable improvement**: PR-AUC difference about **0.000**, with a 95% CI of −0.039 to +0.040 that spans zero.
  - The regression result **does not replace the historical-median baseline** as the recommended output.
  - **Neither EM-Earth nor IPED is a real-time operational rainfall feed.**
- **Mandatory caveat**, carried into the application (disclaimer, rainfall panel, limitations) and into every Stage 6 document:
  > The rainfall accumulation window may include rainfall after the warning-level crossing because INDOFLOODS records the event start date, not the exact warning-crossing time. Do not describe these features as confirmed rainfall-before-warning measurements.

## Decision 3: six station types, and category 11

**Station types.** **`station_metadata_v2.csv`** records Indirasagar (485), Ujani (626), Rengali u/s (705), Mahi (786), Srisailam (913) and Singur (916) as `reservoir`.
- Each row keeps the evidence, sources, confidence and the previous type (`station_type_v1`).
- The Stage 5 file is unchanged.
- New totals: 101 river, 12 reservoir, 1 barrage, 41 unknown.

**Is category 11 the right label?** Stage 4 defined `11_reservoir_threshold_invalid` as: *thresholds equal the reservoir's published FRL, and readings are above the physical maximum and/or held or rounded values, so the target is not meaningful.* That gives two criteria:
- **C1:** thresholds equal the published FRL/MWL.
- **C2:** the readings are shown to be not credible, by a sourced physical bound, an official same-date record, or held values.

C1 holds for all six stations. C2 does not, so the relabelling was applied only where both hold (`category11_assessment.csv`):

| Station | Events | C2 evidence | Result |
|---|---|---|---|
| Ujani | 1 | Peak is 70.8 m above MWL, more than the dam's whole height (56.4 m) | → 11 |
| Rengali u/s | 1 | Peak is 66.2 m above MWL on a 70.5 m dam | → 11 |
| Srisailam | 1 | The official CWC bulletin shows the reservoir below FRL on the day the INDOFLOODS event ends above it | → 11 |
| Singur | 13 | 2020 readings are 132 m above FTL on a 33 m dam; 544.59 m is held across 8 events | → 11 |
| Indirasagar | 1 | No sourced top-of-dam level or same-date official level; the implausibility rests on inference | **stays 4** |
| Mahi | 2 | Dry-season peaks 7–8 m above FRL, but not shown to exceed the physical maximum, not held values, no official same-date level | **stays 4** |

These changes are in **`event_classification_v4.parquet`**: 16 events change from 4 to 11, and 3 stay in category 4 with a documented reason (`retained_reason_v4`). Every row keeps v1, v2 and v3 classifications, their reasons, and `last_changed_in`.

**Effect: none on data or metrics.** Both categories are exclusion categories, and no event changes between included and excluded (this is asserted in the script). The frozen training, validation and test sets and all metrics are unchanged.

**Status of v4: approved on 28 November 2026** (Stage 6 final review, Decision 1). It was first applied on 27 November under the conditional approval in Stage 5R Decision 3. Both steps are recorded in `MANIFEST.json` (`approval_history`); the v4 file itself is unchanged since creation (same sha256).

## Decision 4: model documentation

The addendum is approved. Its distinctions are enforced in the application and its tests:
- training population 3,732 = 3,595 river + 137 unknown-type events;
- probabilities shown only for known river stations with at least 3 earlier completed events;
- the national prior for new or thin-history stations;
- `rain_zero_T1d` never shown as a factor;
- the 384-prediction identity check described as verifying reconstruction identity, not forecasting accuracy.

The model, its features, coefficients, thresholds and calibration are unchanged; the application copy of the model is byte-identical (same sha256).

## Stage 7: integration decision (2026-11-28)

- **Which version is the target.** The "latest improved TerraSense project" was established by comparison, not by assumption (`integration_inventory.md`):
  - the application at commit `aa899d7`, which is file-identical to the last app package delivered in the chat (`terrasense-redesign.zip`);
  - together with the Stage 1–5R output folders.

  No change exists after Stage 6's base commit, and the user confirmed the improved version is the one in the chat.
- **What was integrated.** The Stage 6 changes, reviewed and merged three-way with zero conflicts. The research data, the frozen model, the classification v4 manifest (approved 2026-11-28, history preserved) and station metadata v2 are byte-identical to Stage 6.
- **Calculations unchanged.** `research/scripts/data_integrity_check.py` verified every station rate and every event's eligibility and probability as identical to the Stage 6 source service.
- **Two additions, both wording only.** The FastAPI `description` was reworded from "Flood early-warning research prototype" to the approved research positioning, and the project README's introduction was updated in the same way.
