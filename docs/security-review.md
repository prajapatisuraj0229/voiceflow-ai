# Security Review — VoiceFlow AI (Phase 6)

- **Static code scan (`backend/app`, `frontend/src`):** Zero matches for `dangerouslySetInnerHTML`, `eval(`, `exec(`, `subprocess`, `shell=True`, hardcoded OpenAI `sk-...` keys, or hardcoded Twilio `AC...` tokens.
- **Secrets management:** `.env` ignored by `.gitignore`; `.env.example` contains placeholders only; `GET /api/v1/settings/status` returns strictly non-secret configuration flags.
- **Webhook authentication:** Twilio webhooks enforce `X-Twilio-Signature` via official `RequestValidator` before any DB mutation; `X-Forwarded-*` headers ignored unless `TRUSTED_PROXY_HEADERS=true`. Retell AI verifies HMAC-SHA256 `X-Retell-Signature`.
- **Consent & opt-out invariants:** Enforced in `consent_service.py`, `outbox_worker.py` (rechecked immediately before send), `follow_up_service.py`, `scheduling_service.py`, and now `lead_service.py` (BUG-02 fix blocks clearing `opted_out` via ordinary PATCH).
- **AI & tool safety:** Untrusted customer input isolated from `SYSTEM_PROMPT`; strict Pydantic schemas (`extra="forbid"`); allowlisted tool registry (no shell/SQL/HTTP/filesystem access); secret-like token redaction in `sanitize_ai_response_text()`.
- **Auth model note (honest limitation):** Backend currently uses a single workspace `APP_API_KEY` (`X-API-Key`, mandatory in `staging`/`production`, optional in local dev). Multi-tenant RBAC and cookie/JWT sessions are deferred beyond Phase 6.
- **Frontend security:** Session API key is kept strictly in JS memory (`src/lib/api-client.ts`), never written to `localStorage`/`sessionStorage`; phone numbers are masked in tables.
