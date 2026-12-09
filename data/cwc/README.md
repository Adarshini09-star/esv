# CWC river-level data

| Folder | Contents |
| --- | --- |
| `templates/` | Header-only CSV templates and an empty `delivery.json`. They contain no data |
| `schema/` | Machine-readable contract (`cwc_contract.schema.json`), generated from `backend/forecast/cwc/schema.py` |
| `received/` | The CWC delivery, exactly as converted to the contract. Empty until the data arrives |
| `validated/` | Written only by `python -m backend.forecast.cwc.validate --write`. Never edit by hand |

See `docs/forecast/CWC_RECEIVING_GUIDE.md`. No river-level readings exist in this project yet.
