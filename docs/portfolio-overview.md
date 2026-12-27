# Portfolio Overview — VoiceFlow AI

## Elevator Summary
**VoiceFlow AI** extends an earlier Node.js/Express/TypeScript/Prisma internship IVR prototype (preserved at commit `fa056d3`, tag `legacy-ts-prototype-v1.0.0`) into a modular, testable **Python FastAPI + PostgreSQL + React 19** customer engagement and lead automation platform for independent insurance agencies.

## What Was Built (Portfolio Enhancements, Phases 1–7)
- **Backend (`backend/`):** 59 FastAPI OpenAPI paths, SQLAlchemy 2.x, 4 Alembic migrations (`0001`–`0004`), strict Pydantic Settings, structured JSON logging with PII/secret redaction.
- **Reliability & Telephony:** Official Twilio SDK behind `TelephonyProvider` (default `mock`), TwiML IVR menu, `X-Twilio-Signature` validation, atomic PostgreSQL inbound SMS deduplication, `FOR UPDATE SKIP LOCKED` outbox worker with UUID `lock_token` lease fencing, bounded exponential backoff, dead-letter state, and conservative `delivery_unknown` handling on ambiguous timeouts.
- **Conversational AI & Voice:** OpenAI SDK Structured Outputs behind `LLMProvider` (default `mock`), 11-state deterministic state machine, bounded conversation memory with optimistic `version` locking, auditable rule-based qualification, 7+ allowlisted internal tools, human handoff tasks, `AiRun` observability, Retell AI HMAC-SHA256 voice adapter, and a 32-scenario offline eval suite (`0` unsafe actions).
- **CRM & Lifecycle:** HubSpot REST API v3 / Mock CRM sync with SHA-256 payload fingerprinting, timezone/DST-safe local appointment scheduling (`FOR UPDATE` overlap check), consent-gated follow-up sequences, and auditable lead activity timelines.
- **Frontend (`frontend/`):** 12-page React 19 + TypeScript + Vite 6 + Tailwind CSS v4 dashboard with Demo Playground, Webhook Monitor, and honest loading/empty/error states.

## Technical Walkthrough Outline (For Job Application Video)
1. **Problem:** Prototype lacked normalized schema, idempotency, AI qualification, CRM sync, and UI; had unrestricted CORS and raw query param logging.
2. **Demo flow:** Run Duplicate SMS Webhook Prevention (`10` concurrent identical `MessageSid` deliveries → `1` message, `1` processing job, `1` reply intent, `9` duplicates observed).
3. **Architecture:** Show FastAPI → PostgreSQL atomic gatekeeper → `FOR UPDATE SKIP LOCKED` worker → isolated LLM/CRM/Telephony providers.
4. **Actual bugs caught & fixed** ([bug-fix-register.md](bug-fix-register.md)):
   - `BUG-01`: Scheduling accepted past timestamps (`400`, `past_appointment_forbidden`).
   - `BUG-02`: Ordinary lead `PATCH` allowed clearing `opted_out=True` (`403`, `opt_out_immutable`).
   - Earlier catches: doubled `ck_` constraint prefixes in Alembic offline SQL, eval assertion mismatch (`11/11` → `13/13`), frontend TS errors (`TS6133`, `TS2339`).
5. **Honest status & limitations:** Offline checks verified (`48` backend unit tests pass, `5` frontend tests pass, `vite build` passes); live PostgreSQL tests (`24` skipped) and live external API tests await Docker Desktop and authorized credentials.
