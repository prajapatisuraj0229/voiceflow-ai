# VoiceFlow AI — Architecture Overview (Phase 1)

## 1. High-Level Design

VoiceFlow AI is structured as a modular monolith in Python 3.12 using FastAPI, Pydantic v2, SQLAlchemy 2.x, Alembic, and PostgreSQL. Redis, message brokers, microservices, and agent orchestration frameworks are intentionally omitted until a demonstrated Phase 2+ requirement exists.

```
HTTP Client
  │
  ▼
RequestContextMiddleware (X-Request-ID, security headers, redacted access log)
  │
  ▼
CORSMiddleware (explicit allowlist from CORS_ORIGINS)
  │
  ▼
FastAPI Router
  ├── /health            (liveness probe — no external dependencies)
  ├── /ready             (readiness probe — executes SELECT 1 on PostgreSQL)
  └── /api/v1/*          (optional/required X-API-Key guard via APP_API_KEY)
        ├── /leads
        ├── /calls
        └── /conversations
  │
  ▼
Service Layer (LeadService, CallService, ConversationService)
  │
  ▼
Repository Layer (LeadRepository, CallRepository, ConversationRepository)
  │
  ▼
SQLAlchemy 2.x Engine & Session ──► PostgreSQL 16 (TIMESTAMPTZ, UUID, ENUM, CHECK, UNIQUE)
```

## 2. Layer Responsibilities

| Package | Responsibility |
| --- | --- |
| `app/main.py` | Application factory (`create_app()`) with FastAPI `lifespan` hook. Zero import-time port binding or `sys.exit`. |
| `app/core/` | Typed Pydantic Settings config, structured JSON logging with redaction, centralized exception handlers, API key auth, request context middleware. |
| `app/db/` | SQLAlchemy `Base` with deterministic constraint naming convention, engine/session builders, idempotent synthetic seed script. |
| `app/models/` | Normalized ORM entities and native PostgreSQL ENUMs. |
| `app/schemas/` | Pydantic v2 request/response schemas and pagination envelopes. |
| `app/repositories/` | Focused SQLAlchemy query/persistence encapsulation. |
| `app/services/` | Domain invariants (consent/opt-out timestamps, UTC normalization, conflict mapping). |
| `app/api/` | Versioned FastAPI routers and dependency injection. |
| `app/integrations/` | Reserved directories for `telephony/`, `llm/`, and `crm/` (no active external calls in Phase 1). |
| `app/workers/` | Reserved package for future transactional outbox consumer. |
| `app/utils/` | UTC/IANA timezone helpers, E.164 phone normalization/masking, recursive PII/secret redaction. |

## 3. Database Schema (Revision `0001_initial_schema`)

All timestamps use PostgreSQL `TIMESTAMPTZ` stored in UTC. Customer time zone metadata is stored separately as validated IANA timezone strings (e.g., `America/Chicago`).

| Table | Key Constraints & Indexes |
| --- | --- |
| `leads` | UUID PK; `UNIQUE(phone_number)`; `CHECK` E.164 phone format; `CHECK` consent/opt-out timestamps required when boolean flags are true; indexed by status, category, email, created_at. |
| `conversations` | UUID PK; FK `lead_id -> leads.id (RESTRICT)`; `channel` and `status` ENUMs; indexed by `(lead_id, created_at)` and `status`. |
| `messages` | UUID PK; FK `conversation_id -> conversations.id (CASCADE)`; `UNIQUE(provider, provider_message_id)`; direction and delivery status ENUMs. |
| `calls` | UUID PK; FK `lead_id -> leads.id (RESTRICT)`; `UNIQUE(provider, provider_call_id)`; `CHECK(duration_seconds >= 0)`; `CHECK(completed_at >= started_at)`. |
| `webhook_events` | UUID PK; `UNIQUE(provider, external_event_id)` for DB-backed idempotency; `CHECK(attempt_count >= 0)`; `JSONB` `sanitized_payload`. |
| `outbox_jobs` | UUID PK; optional FK `source_event_id -> webhook_events.id (SET NULL)`; `UNIQUE(deduplication_key)`; `CHECK(attempt_count >= 0)`; `CHECK(max_attempts >= 1)`; lease & retry metadata. |
| `appointments` | UUID PK; FK `lead_id -> leads.id (RESTRICT)`; `scheduled_at` (`TIMESTAMPTZ`) + `timezone` (IANA string). |
| `crm_sync_records` | UUID PK; FK `lead_id -> leads.id (RESTRICT)`; `UNIQUE(lead_id, provider)`; `UNIQUE(provider, external_record_id)`. |

## 4. Non-Destructive Migration from Legacy Prisma `calls` Table

The original prototype created a single table:

```sql
CREATE TABLE "calls" (
    "id" TEXT NOT NULL,
    "from" TEXT NOT NULL,
    "to" TEXT NOT NULL,
    "status" TEXT NOT NULL,
    "duration" INTEGER,
    "createdAt" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updatedAt" TIMESTAMP(3) NOT NULL
);
```

Because `0001_initial_schema` targets a **clean** database and introduces foreign keys (`calls.lead_id`), native `UUID` primary keys, `TIMESTAMPTZ`, and strict enums, it must **never** be executed destructively against an existing production/internship database containing legacy rows.

If legacy rows ever need to be preserved:
1. Take a full `pg_dump` backup and verify restoration on a staging database.
2. Rename the legacy table (e.g., `ALTER TABLE calls RENAME TO legacy_prisma_calls;`).
3. Apply `alembic upgrade head` to create the new normalized schema.
4. Run a reviewed one-off ETL script that creates/maps `leads` from normalized phone numbers, parses/casts IDs and UTC timestamps, maps legacy status strings to `call_status`, and inserts into the new `calls` table.
5. Reconcile row counts before archiving or dropping `legacy_prisma_calls` with explicit approval.

## 5. Idempotency Readiness (Without False Claims)

Phase 1 prepares the **schema-level foundation** for future idempotent webhook and background job processing:
- `webhook_events`: `UNIQUE(provider, external_event_id)`
- `outbox_jobs`: `UNIQUE(deduplication_key)` plus `lease_expires_at`, `next_attempt_at`, and `attempt_count`
- `calls`: `UNIQUE(provider, provider_call_id)`
- `messages`: `UNIQUE(provider, provider_message_id)`
- `crm_sync_records`: `UNIQUE(lead_id, provider)` and `UNIQUE(provider, external_record_id)`

No webhook endpoints or outbox workers are active in Phase 1; therefore Phase 1 does not claim active runtime webhook deduplication.
