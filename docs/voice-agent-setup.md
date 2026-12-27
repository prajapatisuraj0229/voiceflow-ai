# Real-Time Voice Agent Setup (Retell AI) — VoiceFlow AI (Phase 3)

- **Selected provider:** **Retell AI** (chosen over LiveKit for direct Twilio/webhook integration and lower operational complexity).
- **Fallback:** Existing Twilio DTMF IVR (`/api/v1/webhooks/twilio/voice`) remains active as the deterministic fallback.
- **Defaults:** `VOICE_PROVIDER=mock`, `VOICE_AGENT_ENABLED=false` (no live calls made).
- **Live configuration (when authorized):**
  - `VOICE_PROVIDER=retell`
  - `VOICE_AGENT_ENABLED=true`
  - `RETELL_API_KEY=<server-side secret>`
  - `RETELL_AGENT_ID=<configured Retell agent ID>`
- Configure the Retell agent prompt to disclose automated assistant identity, disable unnecessary call recording, and sign webhook requests with `X-Retell-Signature` (verified via HMAC-SHA256 in `RetellVoiceAgentProvider`).
