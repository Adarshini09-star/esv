# Deploying TerraSense

**Status: prepared, not deployed.** The production build and both servers run on Windows. The container files have been checked for syntax but **never built**: Docker was not running on the machine, and no hosting account is linked.

## What has to run

| Part | Needs | Notes |
|---|---|---|
| API (Python 3.12) | About 100 MB of data and about 1 GB of memory | Must stay running. Not suited to serverless functions |
| Web app (Node 20+) | `DATABASE_URL`, `BETTER_AUTH_SECRET`, `BETTER_AUTH_URL`, `FASTAPI_URL` | Includes the tutorial videos in `public/tutorial/`: version 2 (33 MB, played on the About page) and the original (52 MB, kept but not linked) |
| PostgreSQL 14+ | Persistent storage | Accounts and saved reports only |

The data and the trained model are files inside the API image. Nothing else needs a volume, and both load again after a restart.

## With Docker (recommended)

1. Copy the settings file:
   ```powershell
   Copy-Item .env.example .env
   ```
2. Fill in `POSTGRES_PASSWORD`, `BETTER_AUTH_SECRET` and `BETTER_AUTH_URL`. `GROQ_API_KEY` is optional. Skip step 1 if `.env` already exists, and add `POSTGRES_PASSWORD` to it.
3. Build and start:
   ```powershell
   docker compose up --build -d
   ```
4. Open `http://localhost:3000`.

On a host that runs containers (Render, Railway, Fly.io, or a virtual machine), deploy `Dockerfile.api` and `Dockerfile.web` as two services, add a managed PostgreSQL, and run `python scripts/init_db.py` once in the API image.

## Settings

| Name | Where | Value |
|---|---|---|
| `FASTAPI_URL` | Web | The API's private address |
| `BETTER_AUTH_URL` | Web | The public web address, with `https://` |
| `BETTER_AUTH_SECRET` | Web | 32 or more random characters |
| `DATABASE_URL` | Web, and `init_db.py` | PostgreSQL address |
| `ALLOWED_ORIGINS` | API | The public web address |
| `GROQ_API_KEY`, `GROQ_MODEL` | API | AI assistant only. Never give these to the web service |
| `NEXT_PUBLIC_TUTORIAL_VIDEO_URL` | Web, at build time | Optional: serve the video from other storage |

## Checks

- **API up:** `GET /health`.
- **Data and model loaded:** `GET /ready` returns 200, or 503 with the reason. Use this as the health check.
- **After deploying:** open the replay page, then make a prediction on the forecast page for Anandapur on 6 August 2019. It should show 33.55 m.

## Limits to know

- **Keep `data/`, `backend/forecast/models/` and `docs/forecast/datum_screen/`** in whatever you deploy. They are part of the app.
- **Vercel:** `vercel.json` came with the project and is unverified. Its `/api` route clashes with the app's own. Host only the web app there, with the API elsewhere.
- **File sizes:** the largest files are the video (52 MB) and the hourly readings (42 MB). Both are under GitHub's 100 MB limit.
