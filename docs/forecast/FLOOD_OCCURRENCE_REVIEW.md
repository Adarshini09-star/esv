# Flood-occurrence model: decision not to train

**Date:** 4 December 2026. **Decision:** the flood-occurrence models (24 h and 48 h) stay untrained. **Status:** BLOCKED BY DATA OR SCIENTIFIC LIMITATIONS.

## Why

A day counts as "no flood" only if every hour of it was read. Before about 2011, stations were read hourly mainly when a flood was expected. So the labelled days are not a fair sample of ordinary days, and the mix changes completely between periods:

| Labelled 24 h days | Flood | No flood | Flood share |
|---|---:|---:|---:|
| Training, 1991–2010 | 5,791 | 4,662 | 55% |
| Validation, 2011–2015 | 1,595 | 23,058 | 6.5% |
| Test, 2016–2020 | 8,397 | 86,855 | 8.8% |

- Training "no flood" days come from **8 stations**; flood days come from 28.
- Earlier checks (`TECHNICAL_PRE_TRAINING_STATUS.md`) found no "no flood" training days at all in December–May, and that a missing 08:00 reading almost always means a flood day.

A classifier would learn **which days were being watched**, not when rivers flood. Good scores would be misleading. Counts are from `data/cwc/validated/VALIDATION_REPORT.json`.

## Have the known concerns been resolved?

| Concern | State |
|---|---|
| Incomplete observation coverage | Handled by the labels ("unknown", never "no flood"), which is what causes the bias above |
| Missing-value leakage | Not resolved |
| Station bias and unequal contributions | Not resolved |
| Reference-level inconsistencies | Detected, not explained by CWC |
| Reservoirs and barrages | Flagged; several station types unconfirmed |

## What would unblock it

1. Hourly Manual readings before 2011 for ordinary days, or CWC's reading schedule.
2. Or a team decision to train only on years with regular hourly readings (about 2014 onwards). That needs new train, validation and test periods, which changes the approved split.
3. Dated warning levels, and CWC's answer on the reference-level steps.

The label rules were **not** loosened to get more samples.
