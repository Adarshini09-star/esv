# Stage 8 backup and rollback procedure

Stage 8 is a set of file changes plus **one additive database table**. Nothing in the research data, the model or any Stage 1–7 deliverable was modified, so a rollback never needs to restore research data.

## Before applying Stage 8 to another copy

1. **Back up the code.**
   - With git: `git switch -c backup/pre-stage8 && git add -A && git commit -m "Pre-Stage 8 snapshot"`, then return to your branch.
   - Without git: copy the project folder, excluding `node_modules` and `.next`.
2. **Back up the database:** `pg_dump "$DATABASE_URL" > terrasense_pre_stage8.sql`.
3. **Keep your `.env`.** Stage 8 does not change it, and the launchers never overwrite an existing one.

## Applying Stage 8

Use one of these:
- **Patch:** `git apply --check stage8.patch && git apply stage8.patch`.
- **Changed files:** copy the files from the ZIP's `files/` folder over the project, keeping their relative paths. Then delete the three superseded files listed in `change_log.md` (`app/research/page.tsx`, `app/research/limitations/page.tsx`, `components/research/limitations-view.tsx`) and the two moved originals (`app/demo/page.tsx`, and the old `app/page.tsx`, which is replaced by the new overview).

Then run:

```bash
python scripts/init_db.py              # adds research_reports (idempotent; nothing else changes)
python -m pytest tests/unit -q          # expect 160 passed
python -B research/scripts/data_integrity_check.py <stage6-app>   # expect DATA INTEGRITY VERIFIED
```

## Rolling back

1. **Stop** the web app and FastAPI.
2. **Code:**
   - With git: `git checkout backup/pre-stage8 -- .`, or `git apply -R stage8.patch`.
   - Without git: restore the copied folder.
   - In this build environment, the untouched Stage 7 application is at `/home/claude/stage7-integration/app`, and a pristine snapshot is at `/home/claude/stage8-final-build/baseline_stage7`.
3. **Database:**
   - Optionally keep saved research reports first: `pg_dump "$DATABASE_URL" -t research_reports > research_reports_backup.sql`.
   - Then run `psql "$DATABASE_URL" -f scripts/migrations/2026-11-29_stage8_research_reports.rollback.sql`. It drops only `research_reports` and its index.
   - Leaving the table in place is also safe: Stage 7 code never reads it.
4. **Rebuild and restart:** `next build && next start` and uvicorn. Stage 7 uses presentation config v1.1, which is still in place, unchanged.
5. **Verify:** run the Stage 7 tests and the Stage 7 `data_integrity_check.py`.

## What rollback does not touch

- INDOFLOODS data, classification v4, station metadata v2, the frozen model and its hashes: these were never changed.
- Accounts (Better Auth tables), archived situation reports (`saved_reports`) and acknowledgements: their schema and rows were never changed.
