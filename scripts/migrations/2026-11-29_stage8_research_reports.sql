-- Stage 8 (2026-11-29): research reports. ADDITIVE ONLY: one new table and one index. No existing table, column,
-- default or row is changed. Also applied by scripts/init_db.py (idempotent). Rollback: 2026-11-29_stage8_research_reports.rollback.sql
--
-- A research report is a signed-in user's saved snapshot of a station or event page exactly as the research API
-- returned it, with the data versions it came from. No score/level columns and no defaults that invent values:
-- missing values stay null inside the snapshot.
CREATE TABLE IF NOT EXISTS research_reports (
    id SERIAL PRIMARY KEY,
    "userId" TEXT NOT NULL REFERENCES "user"(id) ON DELETE CASCADE,
    kind TEXT NOT NULL CHECK (kind IN ('station', 'event')),
    "targetId" TEXT NOT NULL,
    title TEXT NOT NULL,
    note TEXT,
    "snapshotJson" TEXT NOT NULL,
    "dataVersionsJson" TEXT NOT NULL,
    "createdAt" TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS research_reports_user_idx ON research_reports ("userId");
