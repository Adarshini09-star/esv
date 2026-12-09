#!/usr/bin/env bash
# TerraSense - Historical Flood Intelligence and Decision-Support Platform: local launcher (macOS / Linux).
#   ./start.sh          development servers (hot reload)
#   ./start.sh --prod   production build + next start (what the tests and screenshots use)
# Needs: Python 3.10+, Node.js 20+ (pnpm via corepack, or npm), PostgreSQL 14+ for accounts and saved reports.
set -euo pipefail
cd "$(dirname "$0")"
MODE="${1:-dev}"

echo "========================================================================"
echo "   TerraSense - Historical Flood Intelligence and Decision-Support Platform"
echo "========================================================================"

# 1. Environment file (never overwritten)
if [ ! -f .env ]; then
  cp .env.example .env
  echo "[INFO] Created .env from .env.example. Set DATABASE_URL and BETTER_AUTH_SECRET (openssl rand -hex 32) before production use."
fi
set -a; . ./.env; set +a

# 2. Python dependencies (fail loudly)
echo "[1/4] Python dependencies"
python3 -m pip install -r requirements.txt --quiet || { echo "[ERROR] pip install failed. Install Python 3.10+ and retry."; exit 1; }

# 3. Node dependencies (lockfile is pnpm-lock.yaml)
echo "[2/4] Node.js dependencies"
if [ ! -d node_modules ]; then
  if command -v corepack >/dev/null 2>&1; then corepack pnpm install --frozen-lockfile; else npm install; fi
fi

# 4. Database tables (additive, idempotent). Browsing works without a database; accounts and reports need it.
echo "[3/4] Database schema (scripts/init_db.py)"
if ! python3 scripts/init_db.py; then
  echo "[WARNING] Database not reachable. The platform will run, but sign-in and saved reports will not work until DATABASE_URL points to PostgreSQL."
fi

# 5. Servers
echo "[4/4] Starting FastAPI (http://127.0.0.1:8000) and the web app (http://localhost:${PORT:-3000})"
python3 -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 &
API_PID=$!
trap 'kill $API_PID 2>/dev/null' EXIT
for i in $(seq 1 30); do curl -sf http://127.0.0.1:8000/health >/dev/null 2>&1 && break; sleep 1; done
if [ "$MODE" = "--prod" ]; then
  ./node_modules/.bin/next build
  ./node_modules/.bin/next start -p "${PORT:-3000}"
else
  ./node_modules/.bin/next dev -p "${PORT:-3000}"
fi
