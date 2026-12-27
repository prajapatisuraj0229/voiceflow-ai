# Phase 1 Repository Audit — IVR Calling System Prototype

> **Audit date:** 2026-12-27  
> **Baseline preserved at:** Git commit `fa056d3`, branch `archive/ts-prototype-v1`, tag `legacy-ts-prototype-v1.0.0`  
> **Scope:** Complete static inspection of all 22 files in the original Node.js / Express / TypeScript / Prisma repository before migrating to VoiceFlow AI (FastAPI + SQLAlchemy 2.x + Alembic).

---

## 1. Repository Preservation & Publication Notice

- **Git history finding:** The uploaded/extracted directory (`IVR-Calling-System-main`) did **not** contain a `.git` directory, branches, tags, or prior commit history.
- **Preservation action:** A local Git repository was initialized on `main`, and the untouched original 22 files were committed as `fa056d3` (`chore: preserve original TypeScript IVR prototype baseline`), branched to `archive/ts-prototype-v1`, and tagged `legacy-ts-prototype-v1.0.0`. No remote was configured and nothing was pushed.
- **Publication / IP uncertainty:** Because this repository originated as an internship prototype, confirm employer/internship IP ownership, licensing, and publication permissions before publishing any version (including git history containing the baseline commit) to a public repository. Also confirm no internship data or credentials are ever introduced.

---

## 2. Inventory of Original Files

| Path | Role |
| --- | --- |
| `package.json`, `package-lock.json` | Node package metadata (`ivr-backend` v1.0.0, ISC license) and npm lockfile |
| `tsconfig.json` | Strict TypeScript compiler config targeting `ES2022` / `CommonJS` |
| `.env.example` | Sample `PORT`, `NODE_ENV`, `DATABASE_URL` |
| `.gitignore` | Node, build, log, Python venv, and IDE ignores |
| `prisma/schema.prisma` | Single `Call` model mapped to table `"calls"` |
| `prisma/migrations/migration_lock.toml` | Prisma PostgreSQL lockfile |
| `prisma/migrations/20260707173033_init/migration.sql` | Initial DDL creating `"calls"` table |
| `src/app.ts` | Express app setup, middleware, routes, HTTP server startup, graceful shutdown |
| `src/config/index.ts` | `dotenv` loading and Zod env validation |
| `src/controllers/health.controller.ts` | `GET /health` controller executing DB check |
| `src/database/prisma.ts` | Singleton `PrismaClient` with query/info/warn/error event logging |
| `src/middleware/error.middleware.ts` | Global Express error handler |
| `src/middleware/logging.middleware.ts` | `pino-http` request logger with custom serializers |
| `src/routes/health.routes.ts`, `src/routes/index.ts` | Route registration (`/health` only) |
| `src/services/health.service.ts` | Runs `SELECT 1` via `prisma.$queryRaw` |
| `src/types/index.ts` | Express `Request.log` augmentation |
| `src/utils/errors.ts` | `AppError`, `NotFoundError`, `BadRequestError`, `InternalServerError` |
| `src/utils/logger.ts` | Pino logger configuration |
| `audio/.gitkeep`, `src/models/.gitkeep` | Empty placeholder directories |

---

## 3. Existing Functionality vs. Missing Functionality

### Existing (implemented in original prototype)
- Express server listening on `PORT` (default `3000`)
- Environment loading and basic Zod validation (`PORT`, `NODE_ENV`, `DATABASE_URL`)
- Pino structured JSON logging and `pino-http` request logging
- Centralized error handler for `AppError`, `ZodError`, and fallback 500 errors
- `GET /health` endpoint checking PostgreSQL connectivity with `SELECT 1`
- Prisma schema and one migration defining a basic `Call` model (`calls` table)
- `SIGTERM` / `SIGINT` shutdown hooks attempting `server.close()` and `prisma.$disconnect()`

### Missing (not present in original prototype)
- No IVR / telephony integration (Twilio or other provider)
- No SMS messaging, conversations, or webhook handling
- No AI / LLM agent logic or prompts
- No CRM integration or synchronization records
- No lead, appointment, conversation, message, webhook event, or outbox job models
- No CRUD or domain API endpoints beyond `GET /health`
- No separate liveness vs. readiness probes
- No authentication, authorization, CORS allowlist, or rate limiting
- No automated tests, test runner, linter, or formatter configuration
- No `README.md`, architecture docs, `Dockerfile`, or `docker-compose.yml`
- No frontend UI

---

## 4. Confirmed Issues vs. Potential Risks

> **Verification note:** `node_modules` was not installed in the original directory and no PostgreSQL server was reachable during initial inspection, so the original TypeScript server was **not** executed live. Findings below are classified honestly: **Confirmed (static code)** means verified directly by reading the source code; **Potential risk** means a runtime/deployment hazard that depends on environment or future usage.

### A. Confirmed Issues (Static Code Inspection)

| ID | Severity | Location | Finding |
| --- | --- | --- | --- |
| C-01 | High | `src/app.ts:17` | **Unrestricted CORS:** `app.use(cors())` enables wildcard/permissive cross-origin access with no origin allowlist. |
| C-02 | High | `src/database/prisma.ts:21-23`, `src/utils/logger.ts:5` | **Sensitive DB query parameter logging:** Prisma `query` event logs raw `e.params` at `debug` level; `logger.ts` sets `level: 'debug'` in `development`. Once PII (phone numbers, emails, message text) is queried, raw values are written to logs. |
| C-03 | High | `src/middleware/logging.middleware.ts:8-15`, `src/utils/logger.ts:6` | **Incomplete log redaction & raw query logging:** `req` serializer logs full `originalUrl`/`url` and raw `req.query`. Redaction only covers `req.headers.authorization` and `req.headers.cookie` — query parameters, phone numbers, tokens in URLs, and error metadata are not redacted. |
| C-04 | Medium | `src/app.ts:34-39`, `src/config/index.ts:17-20` | **Import-time side effects harm testability:** Importing `src/app.ts` immediately binds `app.listen(config.PORT)`, and importing `src/config/index.ts` calls `process.exit(1)` if `DATABASE_URL` is missing or invalid. Automated tests cannot import the app cleanly without spawning a subprocess. |
| C-05 | Medium | `src/controllers/health.controller.ts:16-36` | **Liveness conflated with readiness:** `GET /health` executes `SELECT 1`. On DB outage it throws `AppError(..., 503)`, causing both unnecessary container restarts and full error stack logs for an expected degraded-readiness probe. |
| C-06 | Medium | `src/config/index.ts:8-12` | **Permissive environment validation:** `DATABASE_URL` uses `z.string().url()`, accepting non-PostgreSQL schemes (e.g., `http://`, `mysql://`). `PORT` uses `z.coerce.number()` without integer or `1..65535` range checks. |
| C-07 | Medium | `src/middleware/error.middleware.ts:47-53` | **Malformed JSON bodies not mapped to 400:** `errorHandler` checks only `AppError` and `ZodError`; body-parser `SyntaxError` (from invalid JSON) falls through to HTTP 500 (and exposes stack traces when `NODE_ENV !== 'production'`). *Static finding — not runtime-reproduced.* |
| C-08 | Medium | `src/app.ts:42-69` | **Graceful shutdown gaps:** No re-entrancy guard (duplicate `SIGTERM`/`SIGINT` calls start duplicate shutdown paths/timers); 10s `setTimeout` is not cleared or `.unref()`'d; no `server.on('error', ...)` handler (e.g. `EADDRINUSE`); no `unhandledRejection`/`uncaughtException` handlers; keep-alive HTTP connections are not drained/closed explicitly (`closeAllConnections`). |
| C-09 | Low | `src/database/prisma.ts:5` | **Weak typing despite `strict: true`:** `globalForPrisma` is typed as `{ prisma: any }`, bypassing TypeScript type checking. |
| C-10 | Low | `src/middleware/error.middleware.ts:23` | **Unfiltered error logging:** Logs the full `err` object verbatim, which can carry database query metadata, request context, or secrets inside error properties. |

### B. Potential Risks & Architectural Limitations

| ID | Category | Location | Risk / Limitation |
| --- | --- | --- | --- |
| R-01 | Security | `src/middleware/error.middleware.ts:48`, `src/config/index.ts:9` | `NODE_ENV` defaults to `'development'`; deploying without setting `NODE_ENV=production` exposes stack traces and internal error messages to clients. |
| R-02 | Security | `src/app.ts` | No security headers middleware, rate limiting, request body size limits documented, or authentication middleware. |
| R-03 | Operations | `src/app.ts:34-39` | Server binds without first verifying DB connectivity, so startup logs report "started successfully" even when PostgreSQL is unavailable. |
| R-04 | Privacy | `src/database/prisma.ts`, `.env.example` | `.env.example` contains placeholder credentials `postgres:postgres`; acceptable for local dev examples only — must never be used in shared or deployed environments. |
| R-05 | Portability | `package.json` | No `engines` field specifying supported Node.js version. |
| R-06 | Compatibility | `prisma/migrations/20260707173033_init/migration.sql` | Initial migration uses Prisma-specific `TEXT` IDs and `TIMESTAMP(3)` without time zone; migration was not run against a live PostgreSQL instance during this audit. |

---

## 5. Database Design Limitations (Original `calls` Table)

```sql
CREATE TABLE "calls" (
    "id" TEXT NOT NULL,
    "from" TEXT NOT NULL,
    "to" TEXT NOT NULL,
    "status" TEXT NOT NULL,
    "duration" INTEGER,
    "createdAt" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updatedAt" TIMESTAMP(3) NOT NULL,
    CONSTRAINT "calls_pkey" PRIMARY KEY ("id")
);
```

- Uses `TEXT` for `id` instead of native PostgreSQL `UUID`.
- Column names `"from"` and `"to"` are SQL reserved keywords requiring quoting in queries.
- No foreign key to a `leads` table; no normalization for leads, conversations, messages, webhook events, outbox jobs, appointments, or CRM sync records.
- `status` is an unconstrained `TEXT` column (no enum or `CHECK` constraint, no default).
- Missing `provider_call_id` (and unique constraint) needed for idempotent telephony callbacks.
- Missing `direction`, `started_at`, `completed_at`.
- Missing `CHECK (duration IS NULL OR duration >= 0)`.
- `TIMESTAMP(3)` lacks time zone (`TIMESTAMPTZ` is required for unambiguous UTC storage).
- No secondary indexes for common lookups (`lead_id`, `status`, `created_at`).

---

## 6. Dependency Review (`package.json`)

| Dependency | Version | Note |
| --- | --- | --- |
| `express` | `^4.19.2` | Mature, but lacks built-in async error propagation (requires explicit `try/catch/next`). Replaced by FastAPI. |
| `@prisma/client` / `prisma` | `^5.16.1` | Older 5.x pin; replaced by SQLAlchemy 2.x + Alembic. |
| `cors` | `^2.8.5` | Used with no origin restrictions. Replaced by FastAPI `CORSMiddleware` with explicit allowlist. |
| `pino` / `pino-http` | `^9.2.0` / `^10.1.0` | Solid JS loggers, though under-configured for PII redaction. Replaced by Python structured JSON logging with redaction. |
| `zod` | `^3.23.8` | Solid TS validator. Replaced by Pydantic v2 + Pydantic Settings. |
| `dotenv` | `^16.4.5` | Replaced by `pydantic-settings` env loading. |
| `ts-node-dev` | `^2.0.0` | Unmaintained; `--transpile-only` skips type checks during development. |
| `typescript` | `^5.5.2` | Strict compiler settings were good practice. |
| `rimraf` | `^5.0.7` | Build cleanup helper. |

No `npm audit` was run because `node_modules` is absent and the Node backend is being retired in favor of Python/FastAPI.

---

## 7. Phase 1 Migration Plan

1. **Preserve baseline:** Commit untouched original TS/Express/Prisma files as `fa056d3`, tag `legacy-ts-prototype-v1.0.0`, branch `archive/ts-prototype-v1`.
2. **Avoid dual active backends:** Remove `src/`, `prisma/`, `audio/`, `package.json`, `package-lock.json`, and `tsconfig.json` from `main` after baseline preservation so only one active backend and schema (`backend/` + Alembic) exists.
3. **Scaffold Python 3.12 backend:** Create `backend/` with `pyproject.toml`, `uv.lock`, FastAPI application factory (`create_app()`), Pydantic Settings config, structured JSON logging with PII redaction, correlation IDs, restricted CORS, and safe exception handlers.
4. **Normalized PostgreSQL schema & Alembic:** Model `leads`, `conversations`, `messages`, `calls`, `webhook_events`, `outbox_jobs`, `appointments`, and `crm_sync_records` with native UUID PKs, `TIMESTAMPTZ` UTC timestamps, enums, `CHECK` constraints, unique constraints, FKs, and indexes. Document safe migration strategy from the legacy `calls` table without destructive resets.
5. **API foundation:** Implement `GET /health` (liveness), `GET /ready` (DB readiness), `/api/v1/leads` (`GET`, `POST`, `GET /{id}`, `PATCH /{id}`), `GET /api/v1/calls`, and `GET /api/v1/conversations`. Do **not** stub fake successful webhook/Twilio/LLM/CRM endpoints.
6. **Local DX & synthetic seed:** Provide `Dockerfile`, `docker-compose.yml` (FastAPI + Postgres with healthchecks and volume), `.env.example`, and an idempotent synthetic seed script using fictional data only.
7. **Automated verification & docs:** Write pytest tests covering endpoints, validation, env validation, DB constraints, relationships, pagination, error shapes, and PII log redaction. Run `ruff`, Alembic migrations on a clean database, and `pytest`. Record everything accurately in `README.md`, `docs/architecture.md`, `docs/development.md`, and `docs/implementation-log.md`.
