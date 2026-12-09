# TerraSense research documentation (integrated, Stage 7)

TerraSense is a **historical flood research and decision-support prototype**, not an operational flood-warning system. This folder documents the integrated application: the target project (`aa899d7` plus the Stage 1–5R research outputs) with the Stage 6 historical research interface merged in.

| Document | Content |
|---|---|
| `integration_report.md` | **Stage 7 deliverables A–D**: what was integrated, file changes, data integrity, tests |
| `integration_inventory.md` | Inventory of both versions, written before any change |
| `implementation_report.md` | Architecture and data flow of the integrated application |
| `decisions_record.md` | Approved decisions: classification v3.1/v4 (v4 approved 2026-11-28), station metadata v2, rainfall source, model documentation, Stage 7 integration decision |
| `station_eligibility_rules.md` | Exact display and eligibility rules (server-side) |
| `data_provenance.md` | Source and meaning of every displayed value |
| `limitations.md` | Scientific, operational and integration limits |
| `test_report.md` | Commands, results, build and type-check |
| `change_log.md` | Every file created or modified in the integration |
| `stage6_original/` | The eight Stage 6 documents, unchanged, as the audit record |

## Where things live in the repository

| Path | What |
|---|---|
| `app/research/page.tsx`, `components/research/research-view.tsx`, `lib/research-api.ts` | Research interface (primary experience) |
| `backend/research/` | Research API (`api.py`), service and rules (`service.py`), presentation config v1.1, versioned data and frozen model (`data/`) |
| `research/data_versions/` | Classification v3.1 and v4, category-11 assessment, station metadata v2, `MANIFEST.json` (lineage, hashes, approvals) |
| `research/configs/` | Presentation config v1.0 (earlier) and v1.1 (in use) |
| `research/scripts/` | `p1_record_decisions.py` and `build_research_data.py` (provenance; they read the Stage 2–5R output folders); `data_integrity_check.py` |
| `components/ts/legacy-labels.ts` | Wording for the Legacy Phase 0 Demo |
| `tests/unit/test_research_stage6.py`, `tests/unit/test_legacy_demo_labels.py`, `tests/e2e/test_research_e2e.py` | Research, legacy-demo and browser tests |

## Four kinds of value

1. **Historical observations** from INDOFLOODS (dates, levels, thresholds, published flood type), tagged *Observed* or *Station metadata*.
2. **Values derived from records**, such as the historical severe-flood rate and the national average, tagged *Derived from records*.
3. **Experimental statistical estimates** from the frozen model, only for eligible past events at river stations, tagged *Experimental model estimate*. Each carries an in-sample or held-out statement and the conditional and association notes.
4. **Simulated demo values**, only in the Legacy Phase 0 Demo, tagged *Simulated demo value*.

Missing or unavailable data is always shown as "Not available" with a reason, never as zero.

**Mandatory rainfall caveat.** The rainfall accumulation window may include rainfall after the warning-level crossing, because INDOFLOODS records the event start date, not the exact warning-crossing time. These are not confirmed rainfall-before-warning measurements.
