# Webhook Security — VoiceFlow AI (Phase 2)

- **Signature validation:** All `/api/v1/webhooks/twilio/*` endpoints call `enforce_webhook_signature()` using Twilio's official `RequestValidator` **before any database mutation**.
- **Canonical URL resolution (`resolve_webhook_url`):**
  1. Uses `PUBLIC_WEBHOOK_BASE_URL` when set (mandatory `https://` in live mode).
  2. Honors `X-Forwarded-Proto` / `X-Forwarded-Host` **only** when `TRUSTED_PROXY_HEADERS=true`.
  3. Otherwise uses the direct request scheme and `Host` header, ignoring spoofed client-supplied forwarded headers.
- **Auth separation:** Provider webhook routes use `X-Twilio-Signature` validation (not `X-API-Key`). Operational, lead, call, message, and demo routes use `APP_API_KEY` (`X-API-Key`).
- **Live safety lock:** In live Twilio mode, `Settings` rejects `WEBHOOK_SIGNATURE_VALIDATION=false` at startup.
- **Demo isolation:** Simulated events must go through the authenticated `/api/v1/demo/*` endpoints, which are disabled in live production mode.
