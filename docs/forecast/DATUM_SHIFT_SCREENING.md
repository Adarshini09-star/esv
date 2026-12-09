# Datum-shift screening (report only)

**Date:** 3 December 2026
**Utility:** `backend/forecast/cwc/datum_screen.py`, version `datum_screen 1.0`
**Tests:** `tests/unit/test_datum_screen.py` (8 tests)
**Output files:** `docs/forecast/datum_screen/`:
- `datum_screen_shifts.csv`: 53 suspected shifts at 25 gauges
- `datum_screen_spikes.csv`: 191 isolated readings
- `datum_screen_flat_lines.csv`: 344 runs at 49 gauges
- `datum_screen_coverage.csv`: 136 gauges screened

**Nothing was corrected, deleted, reclassified or excluded.** No reading, label, threshold, eligibility rule, gauge status or readiness result changed. The utility reads the validated Manual readings and writes CSV files. It refuses to write inside `data/cwc`, and no other code reads its output.

**How to read the findings.** A statistical level shift is **not** proof of a datum change. Reservoir operation, a flood or drought year, a channel change, a moved gauge or a new rating can all shift the level distribution. Each finding below is labelled:
- **[Confirmed]**: a fact in the data or metadata.
- **[Suspected]**: a statistical signal that needs manual review.
- **[Assumption]**: a belief not yet verified.
- **[Recommendation]**: a proposed action, not applied.

## 1. Method

**Data:**
- exact-08:00 IST Manual readings of good quality, selected with `targets.exact_0800`, from the hash-checked validated delivery;
- each gauge analysed on its own;
- 136 gauges have at least 120 good readings and were all screened (`datum_screen_coverage.csv`).

| Step | What is done |
|---|---|
| Seasonal anomaly | Level minus the gauge's median level for that calendar month, over the whole record. This removes the normal monsoon cycle |
| Candidate boundaries | Every month boundary with at least 60 good readings in the 12 months before and in the 12 months after |
| Shift and score | Shift = median anomaly after minus median anomaly before. Score = abs(shift) divided by a robust spread (1.4826 × MAD of the anomalies around their window medians) |
| Report rule | abs(shift) ≥ 2.0 m and score ≥ 3. Only the strongest boundary within ±12 months is kept, so one event gives one row |
| Sustained | The same comparison over 36 months each side has the same sign and at least half the size. A shift that is *not* sustained looks like one unusual period, such as a flood or drought season, or a temporary reporting offset |
| Documented | The reading-level `datum_reference` differs between the two 12-month windows, or changes within ±60 days of the boundary. The `stations.csv` `datum_changes` text is reported alongside but does not by itself count as documentation |
| Finer date | The largest day-to-day jump within ±90 days of the boundary (`largest_daily_jump_near`) |
| Spikes | Good readings more than max(10 m, 10 × local MAD) away from the median of the surrounding ±15 days |
| Flat lines | 30 or more consecutive calendar days with exactly the same good reading |

The thresholds (2 m, score 3, 12 and 36 months, 60 readings) are screening choices, not scientific rules. They are constants at the top of the module and can be varied in a sensitivity run.

Reproduce with:
```
python -m backend.forecast.cwc.datum_screen --out-dir <folder>
```

## 2. Findings

### 2.1 The three gauges named in the audit

| Gauge | Result | Evidence |
|---|---|---|
| **372 Addoor** (river) | **[Suspected] sustained, undocumented** step of **−9.70 m** at 2005-07 (score 18.3; −9.76 m over 3 years) | Median 10.73 m (n = 269) before, 0.98 m (n = 284) after. `datum_reference` is `rl_zero=-1.0000;msl=0.0000` throughout. The warning level is 3.5 m, so every pre-2005 good reading exceeds it. 1,759 of its labelled 24 h samples are positive (1,664 in the training block) |
| **370 Pulikukku** (catalog type `unknown`; already `datum_suspect` = 1) | **[Suspected] sustained, undocumented** step of **−12.10 m** at 2021-07 (score 45.3). The largest daily jump is −10.5 m on 2021-08-10. A second step of **+5.36 m** follows at 2023-08 (score 20.6) | Median 83.71 m before, 71.73 m after, then 76.81 m from 2023-08. The warning level is 77.87 m, so before 2021-08 almost every reading exceeds it. One spike: 84.27 m on 2021-08-07 |
| **97 Kunturla** (river, Machkund) | Three **[Suspected]** shifts: **−4.57 m** at 2019-06 (not sustained), **+5.18 m** at 2020-06 (not sustained), **−5.39 m** at 2021-08 (sustained, score 42.8) | The level alternates between about 852.9 and 858.3 m. This fits either a switch between two reference points, or operation of the upstream Machkund project. **[Assumption]** it is regulated; this is not confirmed |

### 2.2 All suspected shifts (53 rows, 25 gauges)

Shift in metres; score is the robust z. "Sustained" is the 3-year check. Periods are the 12-month comparison windows.

| Gauge | Station | Type | Month | Shift (m) | Score | Sustained | Largest daily jump near (m) | Before | After | Metadata |
|---|---|---|---|---|---|---|---|---|---|---|
| 162 | Silvassa | unknown | 2016-07 | +2.46 | 27.7 | yes | 2016-08-02 (3.35) | 2015-07-01..2016-06-30 (n=153, median 23.2) | 2016-07-01..2017-06-28 (n=282, median 25.57) | suspected |
| 175 | Panam dam | reservoir | 2015-08 | -4.25 | 4.4 | no | 2015-07-28 (0.45) | 2014-08-01..2015-07-31 (n=363, median 124.95) | 2015-08-01..2016-07-31 (n=364, median 121.025) | suspected |
| 175 | Panam dam | reservoir | 2016-09 | +3.30 | 5.6 | no | 2016-08-03 (1.2) | 2015-09-01..2016-08-31 (n=364, median 120.925) | 2016-09-01..2017-08-31 (n=363, median 124.8) | suspected |
| 175 | Panam dam | reservoir | 2020-11 | -2.00 | 3.9 | yes | 2020-08-24 (0.8) | 2019-11-01..2020-10-31 (n=329, median 125.2) | 2020-11-01..2021-10-31 (n=365, median 122.25) | suspected |
| 175 | Panam dam | reservoir | 2023-08 | +4.40 | 7.4 | yes | 2023-09-18 (4.11) | 2022-08-01..2023-07-31 (n=365, median 120.75) | 2023-08-01..2024-07-31 (n=366, median 124.825) | suspected |
| 243 | Kadana dam | reservoir | 2015-07 | -5.11 | 3.7 | no | 2015-07-27 (1.42) | 2014-07-01..2015-06-30 (n=364, median 125.27) | 2015-07-01..2016-06-30 (n=363, median 121.67) | suspected |
| 243 | Kadana dam | reservoir | 2016-07 | +4.73 | 5.5 | no | 2016-04-22 (-3.05) | 2015-07-01..2016-06-30 (n=363, median 121.67) | 2016-07-01..2017-06-30 (n=364, median 125.045) | suspected |
| 324 | Shimoga | river | 2010-10 | +3.77 | 12.1 | yes | 2010-07-15 (-1.28) | 2009-10-02..2010-09-30 (n=288, median 558.465) | 2010-10-05..2011-09-30 (n=275, median 562.04) | suspected |
| 324 | Shimoga | river | 2012-07 | -2.90 | 4.7 | no | 2012-07-30 (-2.05) | 2011-07-01..2012-06-30 (n=289, median 561.62) | 2012-07-08..2013-05-25 (n=143, median 562.55) | suspected |
| 324 | Shimoga | river | 2013-11 | -2.63 | 3.6 | no | – (–) | 2012-11-04..2013-05-25 (n=66, median 561.53) | 2014-06-01..2014-10-31 (n=153, median 563.03) | suspected |
| 324 | Shimoga | river | 2014-11 | +3.04 | 5.1 | no | 2014-08-23 (2.1) | 2014-06-01..2014-10-31 (n=153, median 563.03) | 2014-11-01..2015-10-31 (n=363, median 562.13) | suspected |
| 324 | Shimoga | river | 2020-02 | -3.20 | 4.3 | yes | 2019-11-25 (-0.7) | 2019-02-01..2020-01-31 (n=273, median 562.7) | 2020-03-01..2020-11-02 (n=133, median 563.07) | suspected |
| 324 | Shimoga | river | 2021-04 | +3.31 | 4.2 | no | 2021-06-27 (1.47) | 2020-06-09..2020-11-02 (n=132, median 563.07) | 2021-05-14..2022-03-31 (n=322, median 562.66) | suspected |
| 370 | Pulikukku | unknown | 2021-07 | -12.10 | 45.3 | yes | 2021-08-10 (-10.5) | 2020-07-01..2021-06-30 (n=365, median 83.71) | 2021-07-01..2022-06-30 (n=341, median 71.73) | suspected |
| 370 | Pulikukku | unknown | 2023-08 | +5.36 | 20.6 | yes | 2023-10-09 (-6.0) | 2022-08-01..2023-07-31 (n=365, median 71.41) | 2023-08-01..2024-07-31 (n=366, median 76.805) | suspected |
| 372 | Addoor | river | 2005-07 | -9.70 | 18.3 | yes | 2005-07-21 (-2.08) | 2004-07-01..2005-06-30 (n=269, median 10.73) | 2005-07-01..2006-06-30 (n=284, median 0.98) | suspected |
| 421 | Palakadavu | unknown | 2022-06 | -4.14 | 9.8 | yes | 2022-06-01 (-4.19) | 2021-06-01..2022-05-31 (n=363, median 5.93) | 2022-06-01..2023-05-31 (n=364, median 1.82) | suspected |
| 485 | Indirasagar dam | reservoir | 2018-08 | +7.29 | 7.6 | yes | 2018-07-04 (-36.01) | 2017-08-01..2018-07-31 (n=112, median 251.425) | 2018-08-01..2019-07-31 (n=285, median 254.74) | suspected |
| 485 | Indirasagar dam | reservoir | 2021-05 | -2.62 | 3.4 | no | 2021-05-17 (-9.43) | 2020-05-20..2021-04-30 (n=345, median 256.15) | 2021-05-01..2022-04-30 (n=361, median 253.89) | suspected |
| 485 | Indirasagar dam | reservoir | 2022-07 | +3.04 | 3.8 | no | 2022-07-14 (1.92) | 2021-07-01..2022-06-30 (n=365, median 253.75) | 2022-07-01..2023-06-30 (n=365, median 258.5) | suspected |
| 562 | Purna at gopalkheda | river | 2022-09 | -2.88 | 3.9 | no | 2022-07-19 (11.07) | 2021-09-01..2022-08-31 (n=350, median 239.31) | 2022-09-01..2023-08-31 (n=362, median 236.46) | suspected |
| 562 | Purna at gopalkheda | river | 2023-12 | +3.48 | 4.5 | no | 2024-02-21 (27.01) | 2022-12-01..2023-11-30 (n=360, median 236.43) | 2023-12-01..2024-11-02 (n=334, median 239.8) | suspected |
| 626 | Ujani dam | reservoir | 2023-07 | -4.52 | 6.4 | no | 2023-05-07 (-3.06) | 2022-07-01..2023-06-30 (n=362, median 495.97) | 2023-07-01..2024-06-30 (n=364, median 490.623) | suspected |
| 626 | Ujani dam | reservoir | 2024-07 | +4.35 | 4.9 | no | 2024-07-25 (10.602) | 2023-07-01..2024-06-30 (n=364, median 490.623) | 2024-07-01..2025-06-30 (n=358, median 495.58) | suspected |
| 636 | Gopalkheda | river | 2022-09 | -2.88 | 3.9 | no | 2022-07-19 (11.07) | 2021-09-01..2022-08-31 (n=350, median 239.31) | 2022-09-01..2023-08-31 (n=362, median 236.46) | suspected |
| 636 | Gopalkheda | river | 2023-12 | +3.48 | 4.5 | no | 2024-02-21 (27.01) | 2022-12-01..2023-11-30 (n=360, median 236.43) | 2023-12-01..2024-11-02 (n=334, median 239.8) | suspected |
| 648 | Pen | river | 2017-07 | +6.93 | 42.5 | yes | 2017-09-01 (-7.59) | 2016-07-01..2017-06-30 (n=184, median 2.84) | 2017-07-01..2018-06-30 (n=183, median 9.73) | suspected |
| 650 | Yerli | river | 2024-11 | +2.30 | 3.4 | yes | 2024-09-03 (4.55) | 2023-11-01..2024-10-31 (n=361, median 214.6) | 2024-11-01..2025-10-31 (n=246, median 216.8) | suspected |
| 656 | Nandre | river | 2020-12 | +6.87 | 21.3 | yes | 2020-12-01 (5.98) | 2019-12-02..2020-11-30 (n=304, median 528.015) | 2020-12-01..2021-11-30 (n=365, median 534.81) | suspected |
| 668 | Badlapur | river | 2016-07 | +8.94 | 25.7 | yes | 2016-07-13 (-9.387) | 2015-07-01..2016-06-30 (n=182, median 1.53) | 2016-07-01..2017-06-30 (n=184, median 10.397) | suspected |
| 668 | Badlapur | river | 2018-05 | +5.87 | 6.3 | yes | 2018-07-17 (-2.87) | 2017-06-01..2017-11-30 (n=183, median 5.2) | 2018-06-01..2019-04-30 (n=269, median 10.367) | suspected |
| 836 | Murappanadu | river | 2016-08 | -14.28 | 38.9 | no | 2016-10-10 (-14.075) | 2015-08-01..2016-07-31 (n=363, median 15.205) | 2016-08-01..2017-07-31 (n=295, median 0.84) | suspected |
| 836 | Murappanadu | river | 2017-08 | +14.20 | 52.5 | no | 2017-07-20 (14.025) | 2016-08-01..2017-07-31 (n=295, median 0.84) | 2017-08-01..2018-07-31 (n=363, median 15.135) | suspected |
| 852 | Kuzhithurai | river | 2016-10 | +5.44 | 15.3 | yes | 2016-07-26 (12.0) | 2015-10-01..2016-09-30 (n=335, median 0.59) | 2016-10-04..2017-09-30 (n=342, median 6.19) | suspected |
| 852 | Kuzhithurai | river | 2018-09 | -5.79 | 15.6 | yes | 2018-08-15 (4.14) | 2017-09-01..2018-08-31 (n=359, median 6.62) | 2018-09-01..2019-08-31 (n=332, median 0.85) | suspected |
| 877 | Mettur dam | reservoir | 2023-07 | -16.80 | 4.2 | no | 2023-07-09 (-0.61) | 2022-07-01..2023-06-30 (n=364, median 237.913) | 2023-07-01..2024-06-30 (n=364, median 221.993) | suspected |
| 877 | Mettur dam | reservoir | 2024-07 | +15.88 | 5.2 | no | 2024-09-15 (-5.501) | 2023-07-01..2024-06-30 (n=364, median 221.993) | 2024-07-01..2025-06-30 (n=346, median 237.718) | suspected |
| 879 | Avarankuppam | river | 2025-11 | -2.21 | 21.2 | yes | 2026-01-25 (2.285) | 2024-11-01..2025-10-31 (n=307, median 365.205) | 2025-11-01..2026-10-31 (n=365, median 363.0) | documented |
| 913 | Srisailam dam | reservoir | 2014-08 | -8.63 | 3.6 | yes | 2014-08-05 (3.0) | 2014-05-27..2014-07-31 (n=62, median 254.325) | 2014-08-01..2015-07-31 (n=365, median 256.6) | suspected |
| 916 | Singur dam | reservoir | 2016-10 | +12.31 | 18.7 | no | 2016-12-01 (-14.846) | 2016-06-01..2016-09-30 (n=83, median 508.55) | 2016-10-01..2017-09-20 (n=97, median 521.24) | suspected |
| 916 | Singur dam | reservoir | 2017-10 | -3.50 | 6.6 | yes | 2017-09-02 (1.217) | 2016-10-01..2017-09-20 (n=97, median 521.24) | 2017-10-04..2018-09-30 (n=125, median 517.26) | suspected |
| 916 | Singur dam | reservoir | 2018-10 | -8.21 | 10.7 | yes | 2018-11-10 (2.826) | 2017-10-04..2018-09-30 (n=125, median 517.26) | 2018-10-01..2019-09-30 (n=148, median 509.16) | suspected |
| 916 | Singur dam | reservoir | 2020-08 | +11.15 | 8.1 | yes | 2020-08-24 (4.93) | 2019-08-01..2020-07-31 (n=157, median 509.36) | 2020-08-01..2021-07-31 (n=192, median 520.734) | suspected |
| 925 | Bhadrachalam | river | 2017-02 | -2.90 | 10.7 | no | 2016-12-08 (-34.57) | 2016-02-03..2017-01-31 (n=182, median 34.18) | 2017-03-08..2017-08-31 (n=81, median 35.048) | suspected |
| 939 | Nizam sagar(stat govt. site) | reservoir | 2015-10 | -4.34 | 3.7 | no | 2015-07-10 (-0.36) | 2014-10-01..2015-09-30 (n=307, median 420.112) | 2015-10-01..2016-09-30 (n=183, median 418.186) | suspected |
| 939 | Nizam sagar(stat govt. site) | reservoir | 2016-10 | +9.55 | 11.1 | no | 2016-09-25 (5.334) | 2015-10-01..2016-09-30 (n=183, median 418.186) | 2016-10-01..2017-09-30 (n=263, median 426.184) | suspected |
| 939 | Nizam sagar(stat govt. site) | reservoir | 2018-09 | -6.68 | 6.9 | no | 2018-10-10 (-0.195) | 2017-09-01..2018-08-31 (n=302, median 424.868) | 2018-09-01..2019-08-31 (n=292, median 419.734) | suspected |
| 939 | Nizam sagar(stat govt. site) | reservoir | 2019-09 | +2.88 | 3.8 | yes | 2019-06-30 (30.529) | 2018-09-01..2019-08-31 (n=292, median 419.734) | 2019-09-01..2020-08-31 (n=329, median 421.002) | suspected |
| 939 | Nizam sagar(stat govt. site) | reservoir | 2020-09 | +4.77 | 6.2 | yes | 2020-10-15 (1.13) | 2019-09-01..2020-08-31 (n=329, median 421.002) | 2020-09-01..2021-08-31 (n=273, median 426.062) | suspected |
| 943 | Eturunagaram | unknown | 2014-06 | -2.66 | 3.4 | yes | 2014-04-22 (23.45) | 2013-06-17..2014-04-26 (n=129, median 70.26) | 2014-06-01..2015-05-28 (n=352, median 65.41) | documented |
| 97 | Kunturla | river | 2019-06 | -4.57 | 22.0 | no | 2019-06-26 (5.3) | 2018-06-01..2019-05-10 (n=269, median 857.68) | 2019-06-06..2020-05-31 (n=308, median 852.9) | suspected |
| 97 | Kunturla | river | 2020-06 | +5.18 | 26.9 | no | 2020-06-01 (5.46) | 2019-06-06..2020-05-31 (n=308, median 852.9) | 2020-06-01..2021-05-31 (n=363, median 858.31) | suspected |
| 97 | Kunturla | river | 2021-08 | -5.39 | 42.8 | yes | 2021-09-13 (5.9) | 2020-08-01..2021-07-31 (n=364, median 858.23) | 2021-08-01..2022-07-31 (n=336, median 852.825) | suspected |

### 2.3 Documented against suspected

- **[Confirmed] 2 shifts are documented** in the reading metadata:
  - 879 at 2025-11: `rl_zero` 365.275 → 363.0, −2.2 m;
  - 943 at 2014-06: `rl_zero` 0 → 58.5, −2.7 m.

  Both gauges are already handled by the label rules, because their datum-change days are unresolved in the eligibility table.
- **[Suspected] 51 shifts are not documented** anywhere in the delivery.

**Sustained and undocumented** suspected shifts occur at 16 gauges:

| Type | Gauges |
|---|---|
| River | 97, 324, 372, 648, 650, 656, 668, 852 |
| Unknown type | 162, 370, 421 |
| Reservoir | 175, 485, 913, 916, 939 |

These gauges carry 3,574 labelled 24 h training samples, 1,904 in validation and 10,704 in test.

**Large, non-sustained offset pairs** (a level moves by more than 10 m and comes back about a year later) look like temporary reporting offsets, not hydrology. **[Suspected]**
- **836** (Murappanadu): −14.28 m at 2016-08, then +14.20 m at 2017-08. The daily jumps are −14.08 m on 2016-10-10 and +14.03 m on 2017-07-20.
- **877** (Mettur dam): −16.8 m at 2023-07, then +15.9 m at 2024-07. This could also be reservoir drawdown.

**Reservoir pairs** (175, 243, 626, 877, 916, 939, 485, 913). Alternating shifts of 3–12 m in successive years are typical of storage operation. **[Assumption]** These are operational, not datum, changes. They still matter: "level at or above warning" means little at a regulated pool (see the pre-training audit, section 4).

**Gauge 324 (Shimoga)** supplies 37 % of training negatives. It shows a sustained **+3.77 m** shift at 2010-10 (score 12.1). Its levels stay 7–8 m below the warning level, so its labels are unlikely to change. Its level *features* (for example `level_minus_warning_m` and 30-day maxima across 2010) would be affected. **[Suspected]**

**Gauges 562 and 636** produce identical rows, because they are one CWC series (`STATION_ALIAS_REVIEW.md`).

### 2.4 Isolated implausible readings (191)

| Gauge | Date | Reading | Local median | Deviation |
|---|---|---|---|---|
| 243 | 2016-01-23 | 185.75 m | 121.27 m | **+64.5 m** |
| 885 | several dates in 2015-12 and 2016-06 | about 0.9–1.25 m | about 47 m | about **−46 m** (a missing leading digit or a gauge-zero reading) |
| 877 | 2020-08-23, 2020-11-23 | 275.6 m | about 233–234 m | about **+42 m** |
| 319 | 2021-05-16 | 562.34 m | 604.66 m | −42.3 m |
| 922 | 2017-11 to 2018-08 (30 rows) | 3–52 m | 8–44 m | about ±40 m (the gauge alternates between two levels) |
| 617 | 2020-11-26, 2021-12-12 | 241.05 m, 231.97 m | about 214 m | +27.0 m and +18.0 m |
| 370 | 2021-08-07 | 84.27 m | 73.55 m | +10.7 m (at the 2021 step) |

All of these are marked `good` in the delivery.
- Spikes fall inside 132 labelled 24 h windows: 2 in train, 38 in validation, 46 in test, and 46 in gaps or outside the blocks.
- Some of these labels may be spurious positives.

### 2.5 Flat lines (344 runs, 49 gauges, 25,022 gauge-days)

**Longest runs:**

| Gauge | Value | Period | Days |
|---|---|---|---|
| 345 | 452.000 m | 2022-12-15 to 2024-09-26 | 652 |
| 844 | 126.000 m | 2016-08 to 2017-07 | 361 |
| 665 | 251.000 m | 2017-09 to 2018-08 | 345 |
| 861 | 36.000 m | 2016-04 to 2017-01 | 276 |
| 890 | 0.290 m | 1996-04 to 1996-12 | 275 |

- Exact whole-metre values held for months suggest placeholder or default entries, not readings. **[Suspected]**
- 8,006 labelled 24 h samples have their issue day inside a flat-line run. Most are negatives: 989 in validation, 4,772 in test and 1,520 in gaps or outside the blocks, against 725 positives in total.
- A value repeated below warning becomes a "negative" if hourly coverage is complete.

## 3. Limitations

- **Screening sensitivity:**
  - Steps under 2 m, and steps within the first or last 12 months of a record, are not tested.
  - A shift that happens gradually, or during a long gap, is dated only to the month boundary.
- **Effect of the period:**
  - The seasonal median uses the whole record, so a large step inflates the spread for both periods. Scores are conservative for gauges with big steps.
  - Short records (under about 2 years of good readings each side) cannot be tested for sustained shifts.
- **What the screen cannot do:**
  - It cannot tell datum changes from operation (reservoirs), real channel change, or a relocated gauge.
  - It does not use Telemetry. Manual–Telemetry offsets seen in the audit (243: +4.7 m; 175: +3.3 m; 394: −1.9 m) are a separate question.
  - Only the 08:00 Manual series is screened. Hourly data could show the exact hour of a step, but was not needed for screening.

## 4. Recommended manual verification

None of these steps has been carried out.

**1. Ask the data owner (CWC through the project guide), for each gauge:**
- re-zeroing, relocation or datum-reference history for **372** (around July 2005), **370** (around August 2021 and October 2023), **97** (2019–2021), **836** (2016-10 to 2017-07), **324** (around 2010), **648**, **656**, **668**, **852**, **162** and **421**;
- confirmation or correction of the spikes at **243**, **885**, **877**, **319**, **922** and **617**;
- whether the flat-line values at **345**, **844**, **665**, **861** and **890** are real readings or placeholders.

**2. Reservoir gauges** (175, 243, 485, 626, 877, 913, 916, 939): ask whether the gauge reads the reservoir pool or the river. The pre-training audit proposes evaluating them separately.

**3. Decision options per gauge, for the team** (pending):

| Option | Consequence |
|---|---|
| a. Keep as is | No data is lost. Labels and level features may be wrong for the affected periods (for example 1,664 training positives at 372) |
| b. Exclude only the affected period from labels and features until it is verified | Removes the suspect samples. This needs an approved, documented period list and changes the training population and readiness counts |
| c. Exclude the gauge until it is verified | Simplest. Loses all of the gauge's samples, including periods that are probably good |
| d. Apply an offset correction once CWC confirms the datum | Recovers the data. Only acceptable with documentary evidence; never from the statistics alone |

**4. After decisions are approved**, re-run this screen and the readiness assessment, and record the counts before and after.
