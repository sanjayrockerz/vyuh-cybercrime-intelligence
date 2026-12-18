# VYUH Phase 2 Deployment Guide

> **Authorization Notice:** Do not deploy externally without configured authorization, production IdP authentication (`VYUH_ENV=production`, `VYUH_DEV_AUTH_ENABLED=false`), and approved sovereign hosting.

## 1. Frontend (`apps/web` on Vercel)
- **Root Directory:** `apps/web`
- **Config:** [vercel.json](file:///c:/Users/motis/Downloads/TN_Polics/apps/web/vercel.json)
- **Environment Variable:** `NEXT_PUBLIC_API_URL` (public HTTPS URL of the FastAPI service)
- **Security:** Never place database URLs, worker tokens, or messaging secrets in `NEXT_PUBLIC_*` variables.

## 2. FastAPI Container (`infra/Dockerfile.api`)
- **Command:** `uvicorn app.main:app --host 0.0.0.0 --port 8000`
- **Health & Readiness Endpoints:**
  - `GET /health` — liveness probe
  - `GET /ready` — readiness probe (verifies PostgreSQL connectivity via `SELECT 1`)

## 3. Separate Worker Process (`infra/Dockerfile.worker`)
- **Startup Command:** `python -m worker.main`
- **Durability:** Uses PostgreSQL `processing_jobs`, `job_attempts`, and `worker_heartbeats` tables with `FOR UPDATE SKIP LOCKED` and expiring leases. Recovers automatically from worker crashes or Redis loss.

## 4. Managed PostgreSQL & Migrations
1. Provision managed PostgreSQL 17+ and set `DATABASE_URL` (`postgresql+psycopg://user:pass@host:5432/vyuh`).
2. Run migrations before starting API/worker pods:
   ```powershell
   cd services/api
   alembic upgrade head
   ```

## 5. Secret Environment Variables (Server-Side Only)
| Variable | Purpose | Required in Prod |
| :--- | :--- | :--- |
| `VYUH_ENV` | `production` (disables dev auth) | Yes |
| `VYUH_DEV_AUTH_ENABLED` | Must be `false` | Yes |
| `DATABASE_URL` | Managed PostgreSQL DSN | Yes |
| `CORS_ORIGINS` | Allowed frontend origin(s) | Yes |
| `WHATSAPP_CLOUD_API_ENABLED` | `false` until authorized | No |
| `WHATSAPP_ACCESS_TOKEN` | Meta Graph API token | Only if enabled |
| `TELEGRAM_BOT_API_ENABLED` | `false` until authorized | No |
| `TELEGRAM_BOT_TOKEN` | Telegram BotFather token | Only if enabled |
