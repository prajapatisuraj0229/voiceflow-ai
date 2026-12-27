# Phase 2 Pre-Implementation Audit — VoiceFlow AI

> **Audit date:** 2026-12-27  
> **Scope:** Verify actual Phase 1 state before implementing Phase 2 (Twilio Voice, IVR, Two-Way SMS, Secure Webhooks, Durable Outbox Worker).

---

## 1. Phase 1 Verification Summary

| Area | Status | Notes |
| --- | --- | --- |
| FastAPI app factory & `lifespan` | Verified | `app/main.py` creates app cleanly with zero import-time side effects; separates `/health` and `/ready`. |
| Configuration & validation | Verified | `app/core/config.py` validates Postgres URLs, port range, CORS allowlist, and staging/production safeguards. |
| Structured logging & redaction | Verified | `app/core/logging.py` & `app/utils/redaction.py` mask phone numbers, emails, secrets, and query params. |
| Phase 1 ORM models & Alembic | Verified (offline) | 8 models with UUID PKs, `TIMESTAMPTZ`, ENUMs, `CHECK`/`UNIQUE` constraints; `alembic upgrade head --sql` passes cleanly. |
| Phase 1 API routes | Verified (OpenAPI) | `/health`, `/ready`, `/api/v1/leads` (`GET`, `POST`, `GET /{id}`, `PATCH /{id}`), `/api/v1/calls`, `/api/v1/conversations`. |
| Phase 1 unit tests | Verified | `15 passed, 14 skipped` (unit tests pass; 14 PostgreSQL integration tests skip because `TEST_DATABASE_URL` / live Postgres unavailable). |
| Docker Desktop / PostgreSQL | **Unavailable locally** | `dockerDesktopLinuxEngine` named pipe not found and no local `postgres` process running. Live DB migrations, worker execution, and concurrent PostgreSQL tests cannot execute until Docker Desktop or PostgreSQL 16 is started. |
| Twilio SDK | **Not installed yet** | Needs `twilio` and `python-multipart` (for `application/x-www-form-urlencoded` Twilio webhook payloads). |

---

## 2. Phase 1 Architectural Gaps Addressed in Phase 2

1. **Missing form-data parsing dependency:** FastAPI requires `python-multipart` to parse Twilio's `application/x-www-form-urlencoded` webhooks.
2. **Configuration additions needed:** `TELEPHONY_PROVIDER`, `TWILIO_MESSAGING_SERVICE_SID`, `WEBHOOK_SIGNATURE_VALIDATION`, `LIVE_OUTREACH_ENABLED`, `AUTHORIZED_TEST_NUMBERS`, `TRUSTED_PROXY_HEADERS` (and keeping `DEMO_MODE=true` by default).
3. **Database schema extensions needed (Alembic revision `0002_phase2_telephony`):**
   - `calls`: expand `call_status` enum (`requested`, `delivery_unknown`), add `purpose`, `is_simulated`, `failure_code`, `failure_reason`, `ivr_selection`, `ivr_attempts`, `metadata_json`, and nullable `client_idempotency_key` (unique where present).
   - `messages`: expand `message_delivery_status` enum (`pending`, `sending`, `undelivered`, `delivery_unknown`), add `is_simulated`, `failure_code`, `failure_reason`, `updated_at`, and `client_idempotency_key`.
   - `webhook_events`: add `duplicate_count`, `is_simulated`, `last_duplicate_at`, `signature_valid`.
   - `outbox_jobs`: add `payload` (`JSONB`), `locked_by`, `locked_at`, `lock_token` (safe lease ownership so expired workers cannot overwrite a newer owner's result), `is_simulated`.
   - New table `callback_requests`: durable, deduplicated callback requests created from IVR option `0` (`UNIQUE(source_call_id)`).
   - New table `idempotency_records`: stores scoped client idempotency keys (`scope`, `caller_id`, `idempotency_key`), `request_hash` (SHA-256) to reject mismatched payloads with `409 Conflict`, and response reference metadata.
   - New table `communication_preferences_audit`: audit log of opt-out / consent preference changes.
   - New table `provider_status_events`: append-only history of normalized call/message status callbacks with stable `event_fingerprint` uniqueness so multiple distinct status events per `CallSid`/`MessageSid` are preserved without regressing terminal states.
4. **Active `messages.py` and `webhooks.py` routes:** Previously unmounted placeholders. Now replaced with real Twilio/demo webhook routes, outbound call/SMS APIs, monitoring endpoints, and demo simulation endpoints.
5. **Background worker:** `app/workers/` was empty. Phase 2 implements a PostgreSQL-backed outbox worker using `FOR UPDATE SKIP LOCKED`, lease tokens, bounded exponential backoff, dead-letter handling, opt-out recheck right before send, and conservative handling of ambiguous external timeouts.
6. **Docker Compose:** Needs a dedicated `worker` service running the outbox worker alongside `postgres` and `backend`.

---

## 3. Planned Module Layout Additions

```text
backend/app/
  integrations/telephony/
    __init__.py
    base.py               # Abstract TelephonyProvider interface
    exceptions.py         # Provider error taxonomy (retryable vs permanent vs ambiguous)
    schemas.py            # Normalized provider request/result dataclasses
    mock_provider.py      # Deterministic simulated provider (no network calls)
    twilio_provider.py    # Official Twilio SDK adapter (used ONLY in live mode)
    factory.py            # Provider resolution based on Settings
  services/
    webhook_security.py   # Twilio RequestValidator + safe forwarded header handling
    consent_service.py    # Opt-out (STOP) detection, suppression, audit trail
    idempotency_service.py# Scoped client idempotency key + payload hash checks
    rule_engine.py        # Deterministic rule-based SMS auto-responder (labeled rule-based)
    ivr_service.py        # Inbound call, TwiML greeting, bounded DTMF menu, callback request
    telephony_service.py  # Inbound/outbound SMS & calls, status callbacks, outbox enqueue
    monitoring_service.py # Real DB-backed counts & sanitized event/job views
  workers/
    outbox_worker.py      # PostgreSQL FOR UPDATE SKIP LOCKED worker CLI
  api/routes/
    calls.py              # Extended: POST /outbound, GET /{call_id}
    messages.py           # POST /send, GET /messages, GET /conversations/{id}/messages
    webhooks.py           # POST /webhooks/twilio/{voice, voice/menu, voice/status, sms/inbound, sms/status}
    monitoring.py         # GET /webhook-events, /jobs, /telephony/health
    demo.py               # Authenticated demo simulation endpoints (disabled in production)
  demo/
    run_phase2_demo.py    # Runnable CLI demonstrating duplicate SMS prevention & IVR flow
```
