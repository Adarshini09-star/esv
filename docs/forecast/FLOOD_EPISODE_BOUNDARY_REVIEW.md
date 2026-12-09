# Flood-episode boundary review

**Date:** 3 December 2026
**Scope:** review and recommendations only. The temporal blocks (train 1991–2010, validation 2011–2015, test 2016–2020), the 30-day gaps and the protected test block are unchanged. No sample was moved.
**Tool:** `backend/forecast/cwc/episode_review.py`, report-only, with tests in `tests/unit/test_alias_and_episode_review.py`.
- `crossing_episodes()` lists the episodes.
- `proposed_episode_blocks()` shows which samples *would* move under an episode rule. No code calls it to assign blocks.

**Labels used below:**
- **[Confirmed]**: a fact in the data.
- **[Suspected]**: a statistical or physical signal that needs review.
- **[Recommendation]**: a proposed action, not applied.

## 1. Definitions

**Episode** (`readiness._episodes`): positive occurrence samples at one physical station (`station_group`) whose issue days are at most H/24 days apart, so their windows touch or overlap.

**Block** (`splits.temporal_block`):
- train, validation or test by issue-date year;
- `gap` within ±30 days of 2011-01-01 and 2016-01-01;
- `outside` for 2021 onward and before 1991.

**No gap** separates test (ending 2020-12-31) from `outside` (2021 onward), because `outside` is not used by any task today.

## 2. The six 24-hour episodes (and seven at 48 hours)

**[Confirmed]** values, from the validated delivery and the recomputed samples:

| Episode | Gauge (type) | Issue days | Days | Samples by block | Continuous? | Good 08:00 readings in span, at or above warning | Physical reading |
|---|---|---|---|---|---|---|---|
| 852#3028 | 852 Kuzhithurai (river) | 2010-12-01 to 2010-12-05 | 5 | train 1, gap 4 | Yes, 5 consecutive positive days | 4 of 5 (lowest reading 0.72 m below warning) | A real December flood is plausible. It enters only the gap, which is not used |
| **617#2207** | 617 Hathnur (`unknown`; reservoir-like) | 2015-09-20 to 2016-02-04 | 138 | **validation 73, gap 60, test 5** | Yes, 138 consecutive positive days | 41 of 42; most days are positive from hourly readings only | **[Suspected]** a held reservoir pool, not a flood: 617 sits at warning level year-round (pre-training audit, section 4) |
| 370#1002 | 370 Pulikukku (`unknown`; `datum_suspect`) | 2020-04-19 to 2021-07-23 | 461 | test 257, outside 204 | Yes | 459 of 459, **every reading 5.0 m or more above warning** | **[Suspected]** the pre-2021-08 level regime that ends with the −12.1 m step (`DATUM_SHIFT_SCREENING.md`), not a flood |
| 97#3327 | 97 Kunturla (river; possibly regulated) | 2020-06-03 to 2021-06-08 | 371 | test 212, outside 159 | Yes | 367 of 370 | **[Suspected]** the ~858 m level regime between the screened shifts of 2020-06 and 2021-08 |
| 243#104 | 243 Kadana dam (reservoir) | 2020-08-23 to 2021-01-04 | 135 | test 131, outside 4 | Yes | 134 of 135 | **[Suspected]** reservoir storage after the monsoon, not a flood |
| 617#2219 | 617 Hathnur | 2020-09-03 to 2021-02-14 | 165 | test 120, outside 45 | Yes | 159 of 163 | **[Suspected]** as 617#2207 |

At 48 h the same episodes appear, slightly longer. There is one additional 2-day case, 370#756 (2016-01-30 to 01-31, gap 1 and test 1).

**Alias check:** none of the episodes involves an alias pair (208/294, 562/636). **[Confirmed]** Grouping by `station_group` would merge alias episodes in any case (`STATION_ALIAS_REVIEW.md`).

**Near-crossings at the 2016 boundary.** These are positives at the same station on both sides within 90 days, separated by unknown days, so they are not one episode:
- 370: validation up to 2015-11-29, test from 2016-01-31;
- 617: validation up to 2015-12-01, test from 2016-01-31;
- 896: validation up to 2015-11-22, test from 2016-02-17.

There are none at the 2011 boundary.

## 3. Is the 30-day gap adequate?

**[Confirmed]** For the feature windows it is adequate:
- the longest look-back is 30 days (rainfall and `level_max_30d_m`), and the horizon is at most 2 days;
- `splits.py` asserts both;
- no labelled sample within 30 days of a boundary is assigned to a block.

**[Confirmed]** For episodes longer than the gap it is not adequate by construction:
- 617#2207 runs for 138 days, so its first 73 samples are in validation and its last 5 in test;
- those 5 test samples are the same continuous exceedance as validation samples, so a model selected on validation has already seen that state of that station.
- The effect is small: 5 of 8,397 test positives. It is concentrated on a gauge whose labels are already suspect.

**Test/outside boundary:** 4 of the 6 episodes run from test into 2021. This matters only if 2021+ data is later used to train or tune. Then a gap, or an episode rule, would also be needed at 2021-01-01.

**Physically**, 5 of the 6 crossings are **not flood episodes**. They are long exceedance runs at reservoir-like or datum-suspect gauges (617, 370, 97, 243). The boundary problem is mainly a symptom of the threshold and datum issues, not of genuine floods straddling a boundary.

## 4. Options (decision pending)

| Option | What changes | Consequence |
|---|---|---|
| A. Keep the blocks; report the 617 overlap | Nothing | 5 test samples share an exceedance with validation. Document it in every result |
| B. Episode-consistent blocks for CWC labels: each episode stays in the block of its first day, and its samples in later blocks are dropped. This is the same rule as `splits.episode_consistent_blocks`, applied to CWC-label episodes instead of INDOFLOODS events | 24 h: 5 test samples (617) dropped. 48 h: 5 test samples (617) and 1 test sample (370) dropped. The rule must be limited to train, validation and test, otherwise it would pull 412 (24 h) or 432 (48 h) 2021+ samples *into* test (`proposed_episode_blocks` shows this) | A small loss of test data and a cleaner separation. Needs approval, because it changes the evaluation population |
| C. Drop whole episodes that cross used blocks | 617#2207 removed from validation (73) and test (5) | Removes the overlap entirely, but loses validation data |
| D. Resolve the gauge questions first | Depends on decisions about 617, 370, 97 and 243 (`PRE_TRAINING_READINESS_AUDIT.md`, section 4.4) | If those gauges are evaluated separately or excluded, the crossing at 617 disappears from the primary population and A to C become almost moot |

**[Recommendation]**
1. Decide D first. If 617 stays in the primary population, apply B, restricted to the three used blocks.
2. Separately, if 2021+ data is ever used, add an equivalent rule or gap at 2021-01-01. The 30-day gap and the block years stay as defined.

**Effect on readiness:** none today. Options B and C would change the readiness sample counts only after approval and re-assessment.
