# Getting Started — VoiceFlow AI

No paid Twilio, OpenAI, Retell AI, HubSpot, or Google Calendar credentials are required. All providers default to deterministic mock/local modes.

## Option A — Docker Compose (Recommended)

```bash
cp .env.example .env
docker compose up --build -d
docker compose exec backend alembic upgrade head
docker compose exec backend python -m app.db.seed
```

URLs:
- **Dashboard:** http://localhost:5173
- **API:** http://localhost:8000
- **Swagger / OpenAPI:** http://localhost:8000/docs

Run the reproducible demo scripts:
```bash
docker compose exec backend python -m app.demo.run_phase2_demo
docker compose exec backend python -m app.demo.run_phase4_demo
```

Stop the stack:
```bash
docker compose down
```

## Option B — Manual Local Development

**Prerequisites:** Python 3.12 (`uv`), Node.js 22+, PostgreSQL 16.

```bash
# Backend
cd backend
uv sync --frozen --python 3.12 --all-groups
uv run alembic upgrade head
uv run python -m app.db.seed
uv run uvicorn app.main:app --reload --port 8000

# Outbox worker (separate terminal)
cd backend
uv run python -m app.workers.outbox_worker

# Frontend (separate terminal)
cd frontend
npm ci
npm run dev
```

## Running Tests & Release Checks

```bash
# Release preflight (non-destructive)
python scripts/verify_release.py

# Backend lint, AI eval, and tests
cd backend
uv run ruff check .
uv run ruff format --check .
uv run python -m app.evals.phase3_eval
TEST_DATABASE_URL="postgresql+psycopg://postgres:postgres@localhost:5432/voiceflow_ai_test" uv run pytest

# Frontend typecheck, unit tests, and production build
cd frontend
npm run typecheck
npm test
npm run build
```
