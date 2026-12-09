# Station and model display rules

> **Integrated version (Stage 7, 2026-11-28).** Carried over from Stage 6 with file paths updated to the integrated repository. The rules and content are unchanged; the original is in `stage6_original/`.

These rules are implemented in `backend/research/service.py` (server side). The frontend only displays what the backend returns.

**Inputs**

| What | Source |
|---|---|
| Station types | `station_metadata_v2.csv` (never inferred from names) |
| Data-quality categories | Classification v4 |
| Rule parameters and text | `research/configs/research_presentation_v1.1.json` (rules identical to v1.0; v1.1 adds only the period statements) |

## 1. Primary output: Historical Severe-Flood Rate (per station)

**Definitions**
- **Severe event:** the peak level reached or exceeded the gauge's published danger level. This is identical to the INDOFLOODS label "Severe Flood" (checked for every event at build time).
- **Included event:** an event whose v4 category is not an exclusion category and whose gauge has a published danger level.
- **Exclusion categories:** 1, 2, 3, 4, 10, 11, 12.
- **Earlier completed events:** all recorded events in the published record (start dates 1965–2020; all completed by the record's end), counted over the station group. Gauges that are the same physical station share one record.

| Situation | What is shown | `basis` |
|---|---|---|
| Station type `reservoir` | **No rate.** Text: reservoir operating levels are not equivalent to river flood levels. Recorded, included and excluded counts are still shown. | `not_applicable` |
| Events recorded, but the gauge has no published danger level | **No rate, no substitute** ("No national average is substituted"). Example: Gopalkheda 562/636. | `unavailable_no_danger_level` |
| At least 3 included events | Station rate, with **k of n** and the period | `station` |
| Fewer than 3 included events, or none (including a new station) | **National average**, labelled as such, with its own numerator, denominator and station count, plus the reason. Currently 33.6% = 1,424 of 4,239 events at 136 stations. | `national_average` (`is_national_average: true`) |

River, barrage and unknown-type stations all receive historical information under these rules. Unknown-type stations are labelled "Station type unconfirmed".

## 2. Secondary output: Experimental Model Probability (per past event)

A probability is computed only when **all** of the following hold. Otherwise the response has **no probability field** and lists every failing reason.

1. Station type is `river`.
2. The event passes the data-quality review (v4 category not excluded).
3. The gauge has a published danger level.
4. At least **3 earlier completed events with a danger level** existed at the station when the event began. This is `hist_n_prior_severe` from the frozen Stage 3 history, so the history input is station-specific, not the national fallback.
5. All 16 frozen model inputs are present.
6. The frozen model file loaded successfully.

Reservoir, barrage, unknown-type and new stations therefore never receive a probability. A system-wide test checks every one of the 4,548 events.

**Currently eligible:** 3,665 events at 84 river stations.

| Period | Eligible events | Note |
|---|---|---|
| Before 2010 | 2,868 | In-sample |
| 2010–2015 | 478 | In-sample |
| 2016–2020 | 319 | Held-out test years, already used once |

**When a probability is shown:**
- It always appears **alongside** the station's historical severe-flood rate at the event start and the number of earlier events.
- It is labelled "Experimental model estimate for this past event", with the conditional, association and in-sample notes.
- The explanation is the exact grouped log-odds decomposition: station history, rainfall in the 1-day window, rainfall over the preceding 2–10 days, and time of year. The `rain_zero_T1d` contribution is folded into the 1-day rainfall group and never shown on its own.
- No threshold is applied, no colour band is used, and no declaration or alert is produced.

## 3. Missing and invalid data

- **Missing values are `null` with a reason**, displayed in italics such as "Not available" or "Discharge not recorded for this event". They are never 0. This is tested for rainfall and discharge.
- **Invalid identifiers** return HTTP **400** `invalid_identifier`; unknown but well-formed identifiers return **404** `not_found`. The page shows the message and no values.
- **Backend unreachable:** the proxy returns 503 and the page shows "Research data could not be loaded … No values are shown."
