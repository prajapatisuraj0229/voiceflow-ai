# Deployment Guide — VoiceFlow AI

> **Status:** Prepared configuration only. **No live cloud deployment exists yet.** Do not activate paid services without authorization.

## Recommended Simple Hosting Architecture

| Component | Recommended Option | Notes |
| --- | --- | --- |
| Frontend (`frontend/`) | Vercel / Netlify / static Nginx container | Served from `npm run build` (`dist/`); set `VITE_API_BASE_URL` to backend HTTPS URL. |
| Backend (`backend/`) | Render / Railway / Fly.io container service | Runs `uvicorn app.main:app --host 0.0.0.0 --port 8000`. |
| Background Worker | Dedicated **persistent** container worker | Runs `python -m app.workers.outbox_worker` — do **not** run in request-only serverless functions. |
| Database | Managed PostgreSQL 16 (e.g., Supabase Postgres) | Keep service-role / DB credentials strictly server-side; run Alembic against direct (non-transaction-pooler) connection with TLS (`?sslmode=require`). |

## Required Production Safeguards

Set in your hosting provider's secret manager (never commit to Git):

```dotenv
APP_ENV=production
DEMO_MODE=true                 # Keep true for safe public portfolio demos
DEMO_ENDPOINTS_ENABLED=false   # Enable only on isolated demo environments
LIVE_OUTREACH_ENABLED=false
APP_API_KEY=<32+ random chars>
CORS_ORIGINS=https://your-frontend.example.com
DB_ECHO=false
WEBHOOK_SIGNATURE_VALIDATION=true
DATABASE_URL=postgresql+psycopg://<user>:<password>@<host>:5432/<db>?sslmode=require
```

## Migration & Rollback

1. Run `alembic upgrade head` once as a controlled release command (not on every replica startup).
2. Verify `/health`, `/ready`, and `/api/v1/settings/status`.
3. Roll back code image first; only run `alembic downgrade -1` after taking a backup if a schema revert is required.

> **Pricing note:** Check current official pricing pages for Render, Railway, Fly.io, Supabase, Vercel, Twilio, OpenAI, Retell AI, and HubSpot before provisioning — no pricing figures are hardcoded here.
