# AI Safety, Prompt Injection & Tool Security — VoiceFlow AI (Phase 3)

- Customer text is always isolated under `untrusted_latest_customer_message` separate from `SYSTEM_PROMPT`.
- Strict Pydantic schemas (`extra="forbid"`, typed enums) reject malformed outputs and unexpected fields.
- Restricted tool registry (`app/services/ai/tools.py`) allows only 7 scoped internal tools (`get_lead`, `update_lead_attributes`, `get_conversation_context`, `evaluate_lead_qualification`, `request_callback`, `request_human_handoff`, `generate_conversation_summary`). No shell, SQL, HTTP, or filesystem access exists.
- The AI cannot override `opted_out`, send unauthorized messages, access other conversations, or leak secrets (`sanitize_ai_response_text()` redacts secret-like tokens).
- Every AI run/fallback is logged in `ai_runs` without full system prompts or raw customer PII.
