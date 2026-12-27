# Local Development Guide — VoiceFlow AI (Phase 1)

## Prerequisites

- **Python 3.12** (managed automatically by `uv` if installed)
- **[uv](https://docs.astral.sh/uv/)** for lockfile-reproducible dependency management
- **Docker & Docker Compose** (recommended for running PostgreSQL 16 and/or the full stack)

No Twilio, OpenAI, or CRM credentials are required in Phase 1.

## Quick Start with Docker Compose

1. Copy the example environment file:
   ```bash
   cp .env.example .env
   ```
2. Start PostgreSQL and the FastAPI backend:
   ```bash
   docker compose up --build -d
   ```
3. Run Alembic migrations:
   ```bash
   docker compose exec backend alembic upgrade head
   ```
4. Seed fictional synthetic demo data (idempotent):
   ```bash
   docker compose exec backend python -m app.db.seed
   ```
5. Verify endpoints:
   - Liveness: `http://localhost:8000/health`
   - Readiness: `http://localhost:8000/ready`
   - OpenAPI Docs: `http://localhost:8000/docs`

## Running Locally with `uv` (and PostgreSQL in Docker)

1. Start only PostgreSQL:
   ```bash
   docker compose up -d postgres
   ```
2. Install dependencies from `backend/uv.lock`:
   ```bash
   cd backend
   uv sync --frozen --python 3.12 --all-groups
   ```
3. Apply migrations and seed synthetic data:
   ```bash
   uv run alembic upgrade head
   uv run python -m app.db.seed
   ```
4. Start the API server with reload:
   ```bash
   uv run uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
   ```

## Linting, Formatting, and Tests

From `backend/`:

```bash
uv run ruff check .
uv run ruff format --check .
```

Unit tests (run without PostgreSQL):
```bash
uv run pytest
```

Full test suite including isolated PostgreSQL integration tests:
```bash
# Ensure voiceflow_ai_test database exists first, then:
TEST_DATABASE_URL="postgresql+psycopg://postgres:postgres@localhost:5432/voiceflow_ai_test" uv run pytest
```

In PowerShell:
```powershell
$env:TEST_DATABASE_URL="postgresql+psycopg://postgres:postgres@localhost:5432/voiceflow_ai_test"
uv run pytest
```

## Database Migrations

Create a new migration after model changes:
```bash
cd backend
uv run alembic revision --autogenerate -m "describe change"
```

Apply latest migrations:
```bash
uv run alembic upgrade head
```

Rollback one revision (only on disposable local/dev databases):
```bash
uv run alembic downgrade -1
```

## Accessing the Preserved TypeScript Prototype

The original Express/TypeScript/Prisma prototype is preserved without modification at:
- Branch: `archive/ts-prototype-v1`
- Tag: `legacy-ts-prototype-v1.0.0`
- Commit: `fa056d3`

To inspect it without changing your current branch:
```bash
git show legacy-ts-prototype-v1.0.0:src/app.ts
git log --oneline --decorate
```
