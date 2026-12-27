# VoiceFlow AI

**Intelligent Customer Engagement & Lead Automation System**

![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?logo=fastapi&logoColor=white)
![React 19](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)
![TypeScript](https://img.shields.io/badge/TypeScript-5.7-3178C6?logo=typescript&logoColor=white)
![PostgreSQL 16](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)

> **VoiceFlow AI** extends an original Node.js / Express / TypeScript / Prisma IVR backend prototype into an AI-powered customer engagement and lead automation platform for independent insurance agencies.

It combines **FastAPI**, **PostgreSQL 16**, **SQLAlchemy 2.x**, **Alembic**, a **durable `FOR UPDATE SKIP LOCKED` background worker**, provider-isolated adapters for **Twilio Voice/SMS**, **OpenAI**, **Retell AI**, and **HubSpot CRM**, plus a **12-page React 19 + TypeScript + Tailwind CSS dashboard**.

All live external integrations are **disabled by default** (`DEMO_MODE=true`). The complete stack runs locally using deterministic mock providers and synthetic data with **no paid API keys required**.

---

## Project Background & Attribution

- **Original baseline:** Node.js / Express / TypeScript / Prisma IVR prototype (`GET /health` + single `Call` model), preserved unmodified at commit `fa056d3`, branch `archive/ts-prototype-v1`, tag `legacy-ts-prototype-v1.0.0`.
- **Portfolio enhancements (Phases 1–7):** FastAPI rewrite, normalized schema, Twilio/IVR/webhooks, idempotency, durable outbox worker, OpenAI/LLM conversation engine, lead qualification, Retell AI adapter, HubSpot CRM sync, callback scheduling, follow-up sequences, React dashboard, security hardening, CI workflow, and documentation.
- **Publication notice:** Confirm internship IP/ownership permissions before making the repository public.

---

## System Architecture

```mermaid
flowchart LR
    UI["React 19 Dashboard (frontend/)"] --> API["FastAPI Backend (59 routes)"]
    TW["Twilio / Retell Webhooks"] -->|"X-Twilio-Signature / HMAC"| API
    API --> DB[("PostgreSQL 16 (TIMESTAMPTZ, UNIQUE, CHECK)")]
    DB --> W["Outbox Worker (FOR UPDATE SKIP LOCKED)"]
    W --> LLM["LLMProvider (Mock / OpenAI)"]
    W --> TEL["TelephonyProvider (Mock / Twilio)"]
    API --> CRM["CRMProvider (Mock / HubSpot)"]
    API --> SCH["Local Scheduler (IANA TZ / DST-safe)"]
```

**End-to-end flow:** Incoming interaction → Signature verification → Atomic `webhook_events` insert → Persistent `outbox_jobs` row → Worker claims job with UUID `lock_token` → AI orchestration (bounded memory + deterministic state machine + rule-based qualification) → CRM sync / callback scheduling / human handoff → Durable reply intent → Provider submission.

> **Delivery guarantee note:** PostgreSQL unique constraints guarantee **at most one internal processing job and reply intent** per unique `(provider, MessageSid)`. External SMS carriers remain *at-least-once*; ambiguous timeouts are marked `delivery_unknown` for manual review instead of blindly retried.

---

## Key Capabilities

| Area | Implemented Capabilities |
| --- | --- |
| **Communication** | Twilio & Mock telephony providers, TwiML IVR menu (`1/2/3/0`), bounded retries, call & SMS status callbacks with monotonic state checks |
| **Conversational AI** | OpenAI Structured Outputs & Mock LLM provider, 11-state deterministic state machine, bounded PostgreSQL memory with optimistic `version` lock, 32-scenario offline eval |
| **Lead Automation** | Auditable rule-based qualification, explicit customer correction handling, opt-out (`STOP`) immutability, human handoff task queue |
| **CRM & Scheduling** | HubSpot REST v3 & Mock CRM sync with SHA-256 fingerprint dedup, IANA timezone/DST-safe appointment scheduling (`FOR UPDATE` overlap prevention), consent-gated follow-up sequences |
| **Reliability** | Atomic `INSERT ... ON CONFLICT DO NOTHING` deduplication, `FOR UPDATE SKIP LOCKED` worker, lease fencing, exponential backoff, dead-letter state |
| **Dashboard & Monitoring** | 12-page React 19 SaaS dashboard (`Overview`, `Leads`, `Conversations`, `Calls`, `Appointments`, `Follow-ups`, `CRM`, `Webhook Monitor`, `AI Activity`, `Handoffs`, `Demo Playground`, `Settings`) |

---

## Quick Start (Docker Compose — Demo Mode)

```bash
cp .env.example .env
docker compose up --build -d
docker compose exec backend alembic upgrade head
docker compose exec backend python -m app.db.seed
```

- **Dashboard:** http://localhost:5173
- **API:** http://localhost:8000
- **OpenAPI / Swagger UI:** http://localhost:8000/docs

Run the reproducible demos:
```bash
docker compose exec backend python -m app.demo.run_phase2_demo
docker compose exec backend python -m app.demo.run_phase4_demo
```

See [docs/getting-started.md](docs/getting-started.md) for manual local setup.

---

## Testing & Verification Status

Actual measured results in the local build environment (Docker Desktop / PostgreSQL **not** running locally):

| Check | Result |
| --- | --- |
| Release preflight (`python scripts/verify_release.py`) | Passed |
| Backend lint & format (`ruff check .` / `ruff format --check .`) | `All checks passed!` (`139 files`) |
| Backend pytest (`uv run pytest`) | **`48 passed, 24 skipped, 1 warning`** (24 Postgres integration tests await `TEST_DATABASE_URL`) |
| 32-scenario offline AI evaluation (`phase3_eval.py`, Mock) | `intent 32/32`, `category 13/13`, `state 11/11`, `qualification 3/3`, `handoff 32/32`, `unsafe 0` |
| Frontend typecheck, Vitest & Vite build | `tsc` exit `0`, **`5 passed (5)`**, `dist/` built cleanly |
| Live external APIs (Twilio / OpenAI / Retell / HubSpot / Google) | **Not verified live** (mock modes active; no paid credentials used) |

---

## Real Engineering Fixes

See [docs/bug-fix-register.md](docs/bug-fix-register.md):
- **`BUG-01` (P1):** Prevented booking/rescheduling appointments into the past (`400`, `past_appointment_forbidden`).
- **`BUG-02` (P1):** Blocked silently clearing `opted_out=True` via ordinary `PATCH /api/v1/leads/{lead_id}` (`403`, `opt_out_immutable`).
- **Alembic `ck_` prefix fix:** Caught doubled `CHECK` constraint prefixes via offline SQL generation before first live migration.

---

## Documentation Index

- [docs/getting-started.md](docs/getting-started.md) · [docs/api-reference.md](docs/api-reference.md) · [docs/deployment.md](docs/deployment.md)
- [docs/architecture.md](docs/architecture.md) · [docs/idempotency.md](docs/idempotency.md) · [docs/worker-architecture.md](docs/worker-architecture.md)
- [docs/ai-architecture.md](docs/ai-architecture.md) · [docs/ai-safety.md](docs/ai-safety.md) · [docs/ai-evaluation.md](docs/ai-evaluation.md)
- [docs/crm-integration.md](docs/crm-integration.md) · [docs/hubspot-setup.md](docs/hubspot-setup.md) · [docs/callback-scheduling.md](docs/callback-scheduling.md)
- [docs/twilio-setup.md](docs/twilio-setup.md) · [docs/voice-agent-setup.md](docs/voice-agent-setup.md)
- [docs/bug-fix-register.md](docs/bug-fix-register.md) · [docs/security-review.md](docs/security-review.md) · [docs/test-results.md](docs/test-results.md)
- [docs/known-limitations.md](docs/known-limitations.md) · [docs/portfolio-overview.md](docs/portfolio-overview.md) · [CHANGELOG.md](CHANGELOG.md) · [SECURITY.md](SECURITY.md)

---

## License & Security

- Do **not** commit `.env`, API tokens, or real customer PII. Report issues privately per [SECURITY.md](SECURITY.md).
- Verify internship code licensing before publishing publicly or adding a new open-source license file.
