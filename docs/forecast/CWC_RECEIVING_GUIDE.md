# Receiving and validating the CWC delivery

These steps are for the day the CWC data arrives. Until then, `data/cwc/received/` stays empty, and the application reports river levels as "not received".

## 1. Put the files in place, unchanged

```powershell
cd C:\Users\Adarshini\terrasense\terrasense-stage8-work
New-Item -ItemType Directory -Force data\cwc\received | Out-Null
# copy CWC's files here exactly as received; keep the originals elsewhere too
```

## 2. Convert to the contract's format, if needed

CWC will probably deliver in its own layout (Excel sheets or one file per station). Write a small conversion script **outside** `data/cwc/received/`, and have it produce the files listed below in that folder. The columns are in [CWC_DATA_CONTRACT.md](CWC_DATA_CONTRACT.md), and the header-only templates are in `data/cwc/templates/`.

| File | Contents |
| --- | --- |
| `delivery.json` | Copy `data/cwc/templates/delivery.json` and fill in the source, the licence exactly as CWC stated it, the delivery date, the period, a contact or reference number, and notes |
| `stations.csv` | One row per gauge: CWC station code and datum |
| `observations.csv` | Every reading |
| `availability.csv` | One row per gauge and day |
| `thresholds.csv` | Warning and danger levels, with their effective dates |
| `hourly_observations.csv` | Only if hourly monsoon readings were provided |

Keep the conversion script in the project (for example under `scripts/cwc/`), so the conversion can be repeated and reviewed. When converting:
- **Never** fill a missing reading. Write the row with an empty `level_m` and `quality = missing`.
- Give every time an offset: CWC times are IST, so write them as `2005-08-10T08:00:00+05:30`.
- Map CWC's quality codes onto good, estimated, suspect and missing. Keep the original code in `quality_source`.

## 3. Validate

```powershell
.venv\Scripts\activate
python -m backend.forecast.cwc.validate
```

The report lists errors (which block publication), warnings and statistics. Fix errors in the **conversion script**, never by hand-editing values, and run it again.

## 4. Publish

```powershell
python -m backend.forecast.cwc.validate --write
```

This writes `data/cwc/validated/`. It includes:
- `gauge_day_eligibility.csv`, saying which gauge-days can support labels and why the others cannot;
- `VALIDATION_REPORT.json`, with file hashes, `observation_availability` and, separately, `training_readiness` for each task and horizon (occurrence classification and river-level regression, 24 h and 48 h), with class counts, coverage and the requirements met or not. `training_approved` is always false.

Passing validation means the observations are available. It does not mean any model can be trained. Read each task's readiness entry and the eligibility summary before any training (see [TRAINING_READINESS.md](TRAINING_READINESS.md)). Restart the backend afterwards. Then:
- `/forecast/meta` reports the observations as validated;
- `/forecast/stations/{id}/observations` serves readings;
- the river-level features (`backend/forecast/pipeline/levels.py`) can be computed.

The models are still not trained at this point. Training is the next phase (see [README](README.md), "Blocked by CWC data").

## 5. Re-check the datum-suspect gauges

Compare the received levels at the 11 datum-suspect gauges (`datum_suspect = 1` in `backend/forecast/artifacts/station_catalog.csv`) with their warning levels and the INDOFLOODS peaks. Then decide whether to correct or exclude each one, and record the decision before any training.
