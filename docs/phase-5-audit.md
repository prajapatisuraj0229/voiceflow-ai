# Phase 5 Backend & Frontend Audit — VoiceFlow AI

> **Audit date:** 2026-12-27  
> **Scope:** Verify the existing FastAPI OpenAPI surface (`58` routes across Phases 1–4) before building the React + TypeScript + Vite + Tailwind CSS SaaS dashboard.

---

## 1. Available Backend API Surface (Verified Offline via OpenAPI)

| Dashboard Page | Backend Endpoints | Status |
| --- | --- | --- |
| Overview | `GET /health`, `GET /ready`, `GET /api/v1/workflows/status`, `GET /api/v1/telephony/health`, `GET /api/v1/ai/metrics` | Available |
| Leads | `GET /api/v1/leads`, `POST /api/v1/leads`, `GET /api/v1/leads/{id}`, `PATCH /api/v1/leads/{id}`, `GET /api/v1/leads/{id}/qualification`, `GET /api/v1/leads/{id}/activity` | Available |
| Conversations | `GET /api/v1/conversations`, `GET /api/v1/conversations/{id}`, `GET /api/v1/conversations/{id}/messages`, `GET /api/v1/conversations/{id}/summary`, `GET /api/v1/conversations/{id}/qualification`, `POST /api/v1/conversations/{id}/handoff`, `POST /api/v1/conversations/{id}/resume`, `POST /api/v1/messages/send` | Available |
| Calls | `GET /api/v1/calls`, `GET /api/v1/calls/{id}`, `POST /api/v1/calls/outbound` | Available |
| Appointments | `GET /api/v1/appointments/availability`, `POST /api/v1/appointments`, `GET /api/v1/appointments`, `GET /api/v1/appointments/{id}`, `POST /api/v1/appointments/{id}/reschedule`, `POST /api/v1/appointments/{id}/cancel` | Available |
| Follow-ups | `GET /api/v1/follow-ups/sequences`, `GET /api/v1/follow-ups/enrollments`, `GET /api/v1/follow-ups/jobs`, `POST /api/v1/follow-ups/enroll`, `POST /api/v1/follow-ups/{id}/pause`, `/resume`, `/cancel` | Available |
| CRM | `GET /api/v1/crm/contacts`, `GET /api/v1/crm/sync-records`, `GET /api/v1/crm/leads/{id}/status`, `POST /api/v1/crm/leads/{id}/sync` | Available |
| Webhook Monitor | `GET /api/v1/webhook-events`, `GET /api/v1/webhook-events/{id}`, `GET /api/v1/jobs`, `GET /api/v1/jobs/{id}`, `GET /api/v1/telephony/health`, `GET /api/v1/workflows/failures` | Available |
| AI Activity | `GET /api/v1/ai/runs`, `GET /api/v1/ai/runs/{id}`, `GET /api/v1/ai/metrics` | Available |
| Handoffs | `GET /api/v1/handoffs`, `GET /api/v1/handoffs/{id}`, `POST /api/v1/handoffs/{id}/assign`, `/acknowledge`, `/complete` | Available |
| Demo Playground | `POST /api/v1/demo/inbound-sms`, `/inbound-call`, `/call-status`, `/message-status` | Available |

## 2. Gaps & Smallest Justified Backend Addition

- **Settings visibility endpoint:** Add `GET /api/v1/settings/status` returning **read-only, non-secret** deployment metadata (`app_env`, `demo_mode`, `telephony_provider`, `llm_provider`, `voice_provider`, `voice_agent_enabled`, `crm_provider`, `calendar_provider`, `live_outreach_enabled`, `follow_up_enabled`, `default_agency_timezone`, `webhook_signature_validation`). Never returns API keys, tokens, or database URLs.
- **No fake unread counts, call recordings, or trend percentages:** Omitted from UI where backend does not store them; charts display real counts or honest empty/unavailable states when the backend is unreachable.
- **Authentication:** Optional `X-API-Key` header in local dev mode (configured via runtime session input, never persisted as a provider secret); enforced by backend `require_api_key` in staging/production.

## 3. Verification Constraints (Honest Note)

- Docker Desktop / PostgreSQL is not running locally in this environment, so live backend-to-frontend browser screenshots and live Playwright E2E runs against PostgreSQL will be documented accurately as pending Docker startup.
- Frontend TypeScript type-checking (`tsc --noEmit`), Vitest component tests, and Vite production build (`npm run build`) will be executed and verified directly.
