# Implementation Log — VoiceFlow AI (Phase 1)

This log records engineering decisions, real issues encountered, verification results, and remaining limitations for technical review and the job application walkthrough.

---

## 1. Key Design Decisions

| Decision | Rationale |
| --- | --- |
| **Preserve original TS prototype in Git before replacing** | Initialized a local Git repository and committed the untouched 22 files (`fa056d3`), tagged `legacy-ts-prototype-v1.0.0`, and branched `archive/ts-prototype-v1`. Removed legacy files from `main` to avoid maintaining two competing backends or database schemas. |
| **FastAPI application factory (`create_app()`)** | Eliminates the import-time `app.listen()` and `process.exit(1)` side effects found in the original prototype (`src/app.ts`, `src/config/index.ts`), enabling clean in-process testing. |
| **Separate `/health` and `/ready` probes** | `/health` checks only process liveness (returns `200` even if PostgreSQL is down). `/ready` executes `SELECT 1` and returns `503` with a structured error envelope on database outage. |
| **Strict Pydantic Settings validation** | Validates PostgreSQL URL scheme, normalizes driver to `postgresql+psycopg://`, bounds `PORT` to `1..65535`, parses CORS allowlist from CSV/JSON, and enforces `APP_API_KEY` + no wildcard CORS + no `DB_ECHO` in `staging`/`production`. External API keys remain optional in Phase 1. |
| **Structured JSON logging with recursive redaction** | Replaces raw Pino query/URL logging. Masks phone numbers (keeping last 4 digits), emails, sensitive keys (`authorization`, `api_key`, `content`, tokens), and query parameter secrets. Keeps `sqlalchemy.engine` at `WARNING` by default so query parameters are never leaked. |
| **Normalized PostgreSQL schema with DB-level invariants** | Native UUID PKs, `TIMESTAMPTZ` UTC timestamps, customer IANA timezone field, native ENUMs, `CHECK` constraints (E.164 phone format, consent/opt-out timestamps, non-negative call duration, `completed_at >= started_at`), and `UNIQUE` constraints ready for Phase 2 idempotency. |
| **No fake stub webhooks or external clients** | `messages.py` and `webhooks.py` route files are documented placeholders that are **not** mounted on the router. No endpoint pretends an unimplemented Twilio/LLM/CRM integration succeeded. |
| **Minimal stack (no Redis / microservices / agent frameworks)** | Phase 1 has no runtime requirement for Redis or distributed services; PostgreSQL handles persistence and prepares the transactional outbox schema (`outbox_jobs`). |

---

## 2. Issues Encountered & Fixes

### Issue 1: Original repository had no `.git` history
- **Observation:** `git status` returned `fatal: not a git repository`.
- **Action:** Initialized Git locally on `main`, committed the untouched original files as `fa056d3`, created branch `archive/ts-prototype-v1`, and tagged `legacy-ts-prototype-v1.0.0` before making any Phase 1 edits.
- **Note:** Flagged internship IP/publication verification in `docs/phase-1-audit.md`.

### Issue 2: Python 3.12 was not pre-installed (only Python 3.13.3)
- **Observation:** `py -3.12 --version` returned `No suitable Python runtime found`.
- **Fix:** Installed CPython `3.12.13` via `uv python install 3.12` and pinned `requires-python = ">=3.12,<3.13"` in `backend/pyproject.toml`.

### Issue 3: Docker daemon not running & no local PostgreSQL installed
- **Observation:** `docker info` failed with `npipe:////./pipe/dockerDesktopLinuxEngine: The system cannot find the file specified`. `psql` and `C:\Program Files\PostgreSQL` were not present on the machine.
- **Impact:** Live PostgreSQL container startup, Alembic `upgrade head` execution against a running database, synthetic seeding, and PostgreSQL integration tests could **not** be executed in this environment. They are reported honestly as unverified locally until Docker Desktop or PostgreSQL is started.

### Issue 4: Transient DNS resolution error for `files.pythonhosted.org`
- **Observation:** Initial `uv sync` attempts returned `dns error: No such host is known`.
- **Resolution:** Subsequent `uv sync --python 3.12 --all-groups` succeeded, resolving 41 packages, installing 39 packages into `backend/.venv`, and generating a reproducible `backend/uv.lock`.

### Issue 5: Doubled `ck_` prefix in Alembic offline SQL check
- **Observation:** Running `alembic upgrade head --sql` revealed SQLAlchemy's `NAMING_CONVENTION` (`ck_%(table_name)s_%(constraint_name)s`) prepended `ck_<table>_` onto already-prefixed constraint names (e.g., `ck_leads_ck_leads_phone_e164_format`).
- **Root Cause:** Migration `0001_initial_schema.py` passed `ck_<table>_<name>` instead of `<name>` to `sa.CheckConstraint(..., name=...)`.
- **Fix:** Removed the redundant `ck_<table>_` prefix in all 8 `CheckConstraint` definitions in `backend/alembic/versions/0001_initial_schema.py` and re-verified with `alembic upgrade head --sql`.

---

## 3. Audit Bugs Fixed in the FastAPI Rewrite

- **C-01 (Unrestricted CORS):** Replaced `cors()` wildcard with explicit allowlist via `CORS_ORIGINS` (wildcard forbidden in staging/production).
- **C-02 (Sensitive DB query param logging):** Disabled query param logging (`db_echo=False`, `sqlalchemy.engine` set to `WARNING`, forbidden in staging/production).
- **C-03 (Incomplete log redaction & raw query logging):** `RequestContextMiddleware` logs `path` + `has_query` boolean (not raw query string), and `StructuredJsonFormatter` recursively redacts PII/secrets.
- **C-04 (Import-time side effects):** Replaced top-level `app.listen()` and `process.exit(1)` with `create_app()` and FastAPI `lifespan`.
- **C-05 (Conflated liveness/readiness):** Split into `GET /health` (liveness) and `GET /ready` (DB readiness).
- **C-06 (Permissive env validation):** Added strict PostgreSQL scheme check, port range validation, and webhook URL scheme validation.
- **C-07 (Malformed JSON → 500):** FastAPI/Pydantic returns consistent `422` / `400` JSON envelopes without leaking stack traces.
- **C-08 (Graceful shutdown):** Handled via FastAPI `lifespan` disposing the SQLAlchemy engine cleanly on shutdown.
- **C-10 (Unfiltered error logging):** Exception handlers emit structured, redacted JSON error details and correlation IDs.

---

## 4. Remaining Limitations (End of Phase 1)

- No real Twilio voice/SMS calls, OpenAI/LLM calls, or CRM API calls (explicitly out of scope for Phase 1).
- No mounted webhook ingestion routes (`POST /webhooks/*`), message routes, or outbox worker loop yet.
- No frontend UI.
- `APP_API_KEY` is optional in local `development`/`test` mode for convenience; must be configured before any shared or external deployment.
- Live PostgreSQL execution (Alembic migrations, seed script, and DB-backed pytest integration tests) requires starting Docker Desktop or a local PostgreSQL 16 instance.

---

## 5. Phase 2 Summary (Telephony, IVR, Two-Way SMS, Secure Webhooks, Outbox Worker)

- Added official `twilio==9.14.1` SDK and `python-multipart==0.0.37` via `uv sync`.
- Implemented provider abstraction (`app/integrations/telephony/`) separating `MockTelephonyProvider` (default `DEMO_MODE=true`) and `TwilioTelephonyProvider` (live mode only, no silent fallback).
- Added Alembic revision `0002_phase2_telephony` extending `calls`, `messages`, `webhook_events`, `outbox_jobs`, and adding `callback_requests`, `idempotency_records`, `communication_preference_audits`, and `provider_status_events`.
- Implemented secure Twilio webhook validation (`X-Twilio-Signature` via `RequestValidator`) with safe proxy header handling (`TRUSTED_PROXY_HEADERS=false` by default).
- Implemented atomic inbound SMS deduplication using PostgreSQL `INSERT ... ON CONFLICT DO NOTHING RETURNING id` and durable `OutboxJob` creation in one transaction.
- Implemented deterministic rule-based SMS engine (`rule_based_v1`), opt-out (`STOP`) detection with immutable audit records, and `AUTHORIZED_TEST_NUMBERS` enforcement in live mode.
- Implemented durable PostgreSQL outbox worker (`FOR UPDATE SKIP LOCKED`, UUID `lock_token` lease fencing, bounded exponential backoff, dead-letter state, opt-out recheck, and conservative `delivery_unknown` handling on ambiguous timeouts).
- Added monitoring endpoints (`/api/v1/webhook-events`, `/api/v1/jobs`, `/api/v1/telephony/health`), authenticated demo simulation endpoints (`/api/v1/demo/*`), runnable demo CLI (`app.demo.run_phase2_demo`), and a `worker` service in `docker-compose.yml`.
- **Verification limitation (honest report):** Docker Desktop daemon and local PostgreSQL were not running in this environment, and no live Twilio credentials were provided. Unit/TwiML/security/config tests ran and passed locally; PostgreSQL integration/concurrency tests and live Twilio tests remain ready to run once PostgreSQL / authorized credentials are available.

---

## 6. Phase 3 Summary (LLM Engine, Persistent Memory, Qualification, Tools, Handoff & Retell Voice)

- Added official `openai==1.109.1` SDK isolated behind `app/integrations/llm/` (`MockLLMProvider` default; `OpenAIProvider` live mode only using Structured Outputs).
- Selected **Retell AI** under `app/integrations/voice/` (`VOICE_PROVIDER=mock`, `VOICE_AGENT_ENABLED=false` by default) while preserving Twilio IVR as the deterministic fallback.
- Added Alembic revision `0003_phase3_ai` extending `conversations` with state machine, optimistic `version`, `customer_attributes`, `pending_question`, `summary_json`, `human_controlled`, `handoff_status`, and `consecutive_validation_failures`, plus new tables `lead_qualifications`, `human_handoffs`, `ai_runs`, and `voice_agent_sessions`.
- Implemented `app/services/ai/`: `safety_service.py`, `state_machine.py`, `qualification_service.py`, `memory_service.py`, `tools.py` (7 allowlisted internal tools, zero shell/SQL/HTTP/filesystem), and `orchestration.py` (wired into `OutboxWorker`, zero DB transactions held during LLM calls, optimistic version check).
- Added AI/conversation APIs (34 total OpenAPI paths): `/api/v1/conversations/{id}`, `/summary`, `/qualification`, `/handoff`, `/resume`, `/leads/{id}/qualification`, `/ai/runs`, `/ai/runs/{id}`, `/ai/metrics`.
- Added 32-scenario offline deterministic evaluation suite (`app/evals/phase3_eval.py`): `32/32` intent, `13/13` category extraction, `11/11` state transitions, `3/3` qualification rules, `32/32` handoff, `0` unsafe actions.
- **Honest regression catch:** Initial unit test asserted `11/11` category checks; running the eval suite showed `13/13` cases had `expected_category` set. Fixed the assertion in `tests/test_phase3_unit.py`.
- **Verification limitations:** Live PostgreSQL tests (21 skipped), live OpenAI API calls, and live Retell AI voice calls were not executed in this environment because Docker Desktop/PostgreSQL and paid API credentials are not active.

---

## 7. Phase 4 Summary (CRM Sync, Callback Scheduling, Follow-Ups, Handoff Tasks & Activity Timeline)

- Implemented `app/integrations/crm/` (`MockCRMProvider` default, `HubSpotCRMProvider` live mode only via `httpx` with zero silent fallback, `/crm/v3/properties/contacts` check before writing custom properties).
- Added Alembic revision `0004_phase4_crm_scheduling_followups` extending `crm_sync_records`, `appointments`, `human_handoffs`, and adding `follow_up_sequences`, `follow_up_sequence_steps`, `follow_up_enrollments`, `follow_up_jobs` (unique `enrollment_id + step_id + execution_version`), and `lead_activity_events`.
- Implemented `CrmSynchronizationService` (SHA-256 payload fingerprint skip-unchanged, conservative `conflict` state on ambiguous create timeouts), `SchedulingService` (IANA timezone & DST-safe slots, `FOR UPDATE` overlap prevention), `FollowUpService` (consent/handoff/opt-out gating, quiet-hours check, disabled by default), and `record_lead_activity`.
- Added API routes for CRM (`/api/v1/crm/*`), appointments (`/api/v1/appointments/*`), handoff tasks (`/api/v1/handoffs/*`), lead activity timeline (`/api/v1/leads/{id}/activity`), workflow monitoring (`/api/v1/workflows/*`), and follow-ups (`/api/v1/follow-ups/*`).
- Added E2E demo CLI (`app/demo/run_phase4_demo.py`) and unit/PostgreSQL integration tests (`tests/test_phase4_unit.py`, `tests/test_phase4_postgres.py`).
- **Verification limitations:** Docker Desktop / PostgreSQL and live HubSpot / Google Calendar credentials were not active in this environment; all offline unit tests, Ruff checks, OpenAPI checks, and Alembic offline SQL checks passed.

---

## 8. Phase 5 Summary (React + TypeScript + Vite + Tailwind SaaS Dashboard)

- Added read-only, non-secret `GET /api/v1/settings/status` endpoint to `backend/app/api/routes/monitoring.py` (`59` total OpenAPI paths).
- Created `frontend/` with React 19, TypeScript, Vite 6, Tailwind CSS v4, React Router v7, TanStack Query v5, Recharts, Lucide React, Zod, and Vitest.
- Implemented all 12 dashboard routes: Overview, Leads, Conversations, Calls, Appointments, Follow-ups, CRM, Webhook Monitor, AI Activity, Handoffs, Demo Playground, and Settings.
- Added responsive collapsible desktop sidebar, mobile navigation drawer, semantic design tokens (`#4F46E5`, `#101828`, `#F5F7FB`, `#E4E7EC`), accessible focus styles, phone masking, and honest loading/empty/error states (no fabricated metrics).
- Added `frontend` service to `docker-compose.yml` and Vitest unit/component tests (`src/tests/dashboard.test.tsx`).
- **Verification limitations:** Live Docker/PostgreSQL browser screenshots and Playwright E2E tests against the running stack require starting Docker Desktop / PostgreSQL first.

---

## 9. Phase 6 Summary (Audit, Bug Fixes, Security Hardening & Verification)

- **BUG-01 (P1 — Fixed):** `SchedulingService.book_appointment()` and `reschedule_appointment()` now reject past timestamps (`start_utc <= utc_now()`) with HTTP `400` (`past_appointment_forbidden`).
- **BUG-02 (P1 — Fixed):** `LeadService.update_lead()` now rejects clearing `opted_out=True` back to `False` via ordinary `PATCH` with HTTP `403` (`opt_out_immutable`).
- Added 3 offline regression tests in `backend/tests/test_phase6_security_regression.py`.
- Completed static secret/unsafe-pattern scan across `backend/app` and `frontend/src` (`0` matches).
- Documented findings honestly in `docs/phase-6-audit.md`, `docs/bug-fix-register.md`, `docs/security-review.md`, `docs/test-results.md`, and `docs/known-limitations.md`.
