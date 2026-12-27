# Changelog

All notable changes to **VoiceFlow AI** are documented in this file.

## [0.6.0] - 2026-12-27 (Portfolio Release Candidate)

### Phase 7 — Release Preparation
- Added GitHub Actions CI workflow (`.github/workflows/ci.yml`) covering backend Ruff/Alembic/Pytest with PostgreSQL 16 service and frontend typecheck/Vitest/production build.
- Added `scripts/verify_release.py`, `SECURITY.md`, root `.dockerignore`, and release documentation (`docs/phase-7-release-audit.md`, `docs/getting-started.md`, `docs/api-reference.md`, `docs/deployment.md`, `docs/portfolio-overview.md`).
- Polished `README.md` with accurate Mermaid architecture diagram, honest verification status, and exact startup commands.

### Phase 6 — Audit, Security Hardening & Bug Fixes
- **Fixed `BUG-01` (P1):** Reject past timestamps in `SchedulingService.book_appointment()` and `reschedule_appointment()` (`400`, `past_appointment_forbidden`).
- **Fixed `BUG-02` (P1):** Prevent clearing `opted_out=True` via ordinary `PATCH /api/v1/leads/{lead_id}` (`403`, `opt_out_immutable`).
- Added offline regression tests (`backend/tests/test_phase6_security_regression.py`), static secret/unsafe-pattern scan, and documentation (`phase-6-audit.md`, `bug-fix-register.md`, `security-review.md`, `test-results.md`, `known-limitations.md`).

### Phase 5 — React Operations Dashboard
- Added 12-page React 19 + TypeScript + Vite 6 + Tailwind CSS v4 frontend (`Overview`, `Leads`, `Conversations`, `Calls`, `Appointments`, `Follow-ups`, `CRM`, `Webhook Monitor`, `AI Activity`, `Handoffs`, `Demo Playground`, `Settings`).
- Added read-only `GET /api/v1/settings/status` backend endpoint and `frontend` Docker Compose service.

### Phase 4 — CRM Sync, Scheduling & Follow-Up Automation
- Added `HubSpotCRMProvider` and `MockCRMProvider` behind `CRMProvider` with fingerprint dedup and conservative ambiguous-create conflict handling.
- Added local PostgreSQL timezone/DST-safe `SchedulingService`, consent-gated `FollowUpService`, `LeadActivityEvent` timeline, human handoff task workflow, and Alembic revision `0004_phase4_crm_scheduling_followups`.

### Phase 3 — LLM Conversation Engine & Voice Agent Adapter
- Added `OpenAIProvider` (Structured Outputs) and deterministic `MockLLMProvider`, 11-state conversation machine, bounded PostgreSQL memory with optimistic `version` locking, auditable qualification rules, 7+ allowlisted internal tools, `AiRun` observability, Retell AI voice-agent adapter, 32-scenario offline AI evaluation suite, and Alembic revision `0003_phase3_ai`.

### Phase 2 — Telephony, IVR, Secure Webhooks & Durable Worker
- Integrated official Twilio Python SDK behind `TelephonyProvider` with `MockTelephonyProvider` default.
- Added TwiML IVR flow, `X-Twilio-Signature` validation, atomic PostgreSQL inbound SMS deduplication, rule-based SMS fallback, STOP opt-out auditing, `FOR UPDATE SKIP LOCKED` outbox worker with lease fencing, monitoring/demo APIs, and Alembic revision `0002_phase2_telephony`.

### Phase 1 — FastAPI Backend Foundation
- Preserved original Express/TypeScript/Prisma prototype at commit `fa056d3` (`archive/ts-prototype-v1`, tag `legacy-ts-prototype-v1.0.0`).
- Migrated backend to Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.x, Alembic (`0001_initial_schema`), PostgreSQL 16, structured JSON logging with PII redaction, and Docker Compose.
