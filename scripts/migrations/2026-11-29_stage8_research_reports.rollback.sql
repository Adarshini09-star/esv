-- Rollback for 2026-11-29_stage8_research_reports.sql. Removes ONLY the Stage 8 table (and the research reports saved in it).
-- Take a backup first:  pg_dump "$DATABASE_URL" -t research_reports > research_reports_backup.sql
DROP INDEX IF EXISTS research_reports_user_idx;
DROP TABLE IF EXISTS research_reports;
