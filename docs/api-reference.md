# API Reference Summary — VoiceFlow AI

Interactive OpenAPI / Swagger UI is served at `http://localhost:8000/docs` (`59` routes).

| Group | Key Endpoints | Auth |
| --- | --- | --- |
| Health | `GET /health` (liveness), `GET /ready` (PostgreSQL readiness) | Public |
| Settings | `GET /api/v1/settings/status` (non-secret flags only) | `X-API-Key`* |
| Leads | `GET/POST /api/v1/leads`, `GET/PATCH /api/v1/leads/{id}`, `GET /api/v1/leads/{id}/qualification`, `GET /api/v1/leads/{id}/activity` | `X-API-Key`* |
| Conversations | `GET /api/v1/conversations`, `GET /api/v1/conversations/{id}`, `/messages`, `/summary`, `/qualification`, `POST /handoff`, `POST /resume` | `X-API-Key`* |
| Messages | `POST /api/v1/messages/send`, `GET /api/v1/messages` | `X-API-Key`* |
| Calls | `GET /api/v1/calls`, `GET /api/v1/calls/{id}`, `POST /api/v1/calls/outbound` | `X-API-Key`* |
| Twilio Webhooks | `POST /api/v1/webhooks/twilio/{voice, voice/menu, voice/status, sms/inbound, sms/status}` | `X-Twilio-Signature` |
| Appointments | `GET /api/v1/appointments/availability`, `GET/POST /api/v1/appointments`, `GET /api/v1/appointments/{id}`, `POST /reschedule`, `POST /cancel` | `X-API-Key`* |
| CRM | `GET /api/v1/crm/contacts`, `GET /api/v1/crm/sync-records`, `GET /api/v1/crm/leads/{id}/status`, `POST /api/v1/crm/leads/{id}/sync` | `X-API-Key`* |
| Follow-ups | `GET /api/v1/follow-ups/{sequences, enrollments, jobs}`, `POST /enroll`, `POST /{id}/{pause, resume, cancel}` | `X-API-Key`* |
| Handoffs | `GET /api/v1/handoffs`, `GET /api/v1/handoffs/{id}`, `POST /{id}/{assign, acknowledge, complete}` | `X-API-Key`* |
| Monitoring | `GET /api/v1/webhook-events`, `GET /api/v1/jobs`, `GET /api/v1/telephony/health`, `GET /api/v1/workflows/{status, failures}` | `X-API-Key`* |
| AI Observability | `GET /api/v1/ai/runs`, `GET /api/v1/ai/runs/{id}`, `GET /api/v1/ai/metrics` | `X-API-Key`* |
| Demo Simulation | `POST /api/v1/demo/{inbound-sms, inbound-call, call-status, message-status}` (disabled in live prod) | `X-API-Key`* |

*\*`APP_API_KEY` (`X-API-Key`) is optional in local `development`/`test` mode and strictly required (min 16 chars) in `staging`/`production`.*
