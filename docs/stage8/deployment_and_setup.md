# Setup and deployment (Stage 8)

## Local setup (verified on Linux; Windows script written, not executed)

| Platform | Command | Status |
|---|---|---|
| macOS / Linux | `./start.sh` (dev) or `./start.sh --prod` | **Verified** on Linux from a clean copy (frozen-lockfile install, 7 tables, production build, pages served) |
| Windows | `start.bat` or `start.bat --prod` | Written to mirror `start.sh` step for step, with CRLF endings; **not executed (no Windows host available)** |

What the launchers do, in order:
1. If there is no `.env`, copy it from `.env.example`. An existing `.env` is never overwritten.
2. Install the Python dependencies. If this fails, the launcher stops with an error.
3. Install the Node dependencies from `pnpm-lock.yaml` (corepack pnpm, falling back to npm).
4. Run `python scripts/init_db.py` (additive). If PostgreSQL is not reachable, the launcher warns and continues: browsing works, but sign-in and reports do not.
5. Start FastAPI on `127.0.0.1:8000`, then the web app on `localhost:${PORT:-3000}`.

Windows notes:
- `python` must be on PATH. `start.bat` loads `.env` into its own window so that both servers see the variables.
- PostgreSQL for Windows: install from postgresql.org, create a database, and set `DATABASE_URL=postgres://user:password@localhost:5432/terrasense` in `.env`.
- `BETTER_AUTH_SECRET` must be at least 32 characters. Generate it with `python -c "import secrets; print(secrets.token_hex(32))"`.

## Deployment: NOT tested

No hosted deployment was performed in Stage 8: the Docker daemon is unavailable in the build environment and no hosting account is linked. **Deployment readiness is not claimed.**

Known facts (gap report F-12):
- `vercel.json` mounts FastAPI as a Vercel "service" under `/api`. The Next.js app already owns `/api/auth`, `/api/research-reports`, `/api/reports`, `/api/acknowledgements` and `/api/py`. `vercel.json` is unchanged and unverified.
- The web app reaches FastAPI only through `FASTAPI_URL` (default `http://127.0.0.1:8000`), both for the `/api/py` proxy and for saving research reports.
- The FastAPI service needs pandas, scikit-learn 1.5.2, the 4,548-row CSV and the joblib model, which is large for serverless functions.

Recommended topology, to be verified before any public demo:
1. Run **one long-running host or container** with Node 20+ and Python 3.10+: run `start.sh --prod`, or start uvicorn and `next start` under a process manager. Set `FASTAPI_URL=http://127.0.0.1:8000`.
2. Use a **managed PostgreSQL** instance. Set `DATABASE_URL`, `BETTER_AUTH_SECRET` and `BETTER_AUTH_URL` (the public URL), and run `python scripts/init_db.py` once.
3. **Smoke-test the deployed URL:** `TERRASENSE_BASE_URL=https://… python -m pytest tests/e2e tests/integration/test_research_reports_security.py`. Run them from a machine with Chrome; the axe test needs axe-core.
4. Only after step 3 passes should the deployment be described as ready.
