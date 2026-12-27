# Phase 3 Pre-Implementation Audit — VoiceFlow AI

> **Audit date:** 2026-12-27  
> **Scope:** Verify actual Phase 1 + Phase 2 implementation before adding the LLM conversation engine, persistent memory, rule-based qualification, tool registry, human handoff, summarization, AI observability, and Retell AI voice-agent integration.

---

## 1. Confirmed Existing State

| Component | Status | Notes |
| --- | --- | --- |
| FastAPI app factory & lifespan | Verified | `app/main.py` — 25 OpenAPI paths, zero import-time side effects. |
| Config & validation | Verified | `app/core/config.py` — strict live/demo guards, no external keys required in demo mode. |
| Twilio & Mock telephony | Verified (offline) | `app/integrations/telephony/` — official `twilio==9.14.1` SDK behind `TelephonyProvider`. |
| Inbound/outbound SMS & IVR | Verified (offline) | Atomic `INSERT ... ON CONFLICT DO NOTHING RETURNING id` deduplication, bounded DTMF IVR, `CallbackRequest` deduplication. |
| Durable outbox worker | Verified (offline) | `app/workers/outbox_worker.py` — `FOR UPDATE SKIP LOCKED`, UUID `lock_token` fencing, exponential backoff, dead-letter, opt-out recheck, `delivery_unknown` on ambiguous sends. |
| Rule-based SMS responder | Verified | `app/services/rule_engine.py` (`rule_based_v1`) — ready to be replaced as primary path by AI orchestration while staying available as fallback. |
| Database migrations | Verified (offline SQL) | `0001_initial_schema` & `0002_phase2_telephony` generate clean PostgreSQL DDL. |
| Automated tests | Verified | `31 passed, 19 skipped` (offline unit tests pass; PostgreSQL integration tests skip without `TEST_DATABASE_URL`). |

## 2. Unresolved Environment Limitations

- Docker Desktop daemon and local PostgreSQL are not running in this environment, so live migrations and PostgreSQL integration tests could not execute locally.
- No live OpenAI, Retell AI, or Twilio credentials are configured. Live LLM/voice verification is explicitly deferred until user-provided credentials and authorization are available.

## 3. Gaps & Requirements for Phase 3

1. **Missing LLM SDK & abstraction:** Add `openai` SDK under `app/integrations/llm/` with `MockLLMProvider` (default) and `OpenAIProvider` (live mode only), strict Pydantic output schemas, timeouts, retries, usage tracking, and token budgeting.
2. **Conversation persistence gaps:** `conversations` table lacks state machine stage, optimistic `version` counter, `last_processed_message_id`, validated customer attributes (`JSONB`), `pending_question`, `handoff_status`, `human_controlled`, and `summary`.
3. **Missing AI/qualification/handoff/observability tables (Alembic `0003_phase3_ai`):**
   - Extend `conversations` with state, memory attributes, version, pending question, summary, and handoff metadata.
   - `lead_qualifications`: auditable qualification status, operational prioritization score, structured reasons, and evaluated timestamp.
   - `human_handoffs`: durable escalation record (reason, priority, summary, status) stopping automated replies when active.
   - `ai_runs`: per-processing-attempt observability (provider, model, outcome, latency_ms, input/output tokens, retries, validation failures, fallback used, handoff triggered, simulated flag).
   - `voice_agent_sessions`: Retell AI session metadata, call reference, consent flag, disclosure flag, outcome, and optional transcript metadata.
4. **Prompt-injection & tool security:** Need a strict internal tool registry (`app/services/ai/tools.py`) with Pydantic argument validation, no shell/SQL/HTTP/filesystem access, opt-out immutability, and cross-conversation isolation.
5. **Voice-agent provider selection:** Selected **Retell AI** (`VOICE_PROVIDER=mock` default, `VOICE_AGENT_ENABLED=false`) over LiveKit because Retell integrates directly with Twilio telephony/webhooks and custom LLM/tool callbacks without operating a separate WebRTC media cluster. Existing Twilio IVR remains intact as the deterministic fallback.
6. **Worker integration:** Replace direct `rule_engine` call in `OutboxWorker._handle_process_inbound_sms` with `AiOrchestrationService` using optimistic version checks (`WHERE version = :expected`), keeping no DB transactions open during LLM calls, and preserving Phase 2 idempotency and single reply intent guarantees.
