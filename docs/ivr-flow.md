# IVR Flow & DTMF Menu — VoiceFlow AI (Phase 2)

```mermaid
flowchart TD
    A["POST /api/v1/webhooks/twilio/voice"] --> B["Validate X-Twilio-Signature"]
    B --> C["Persist call idempotently (provider, CallSid)"]
    C --> D["Return TwiML Gather (numDigits=1, timeout=6s)"]
    D --> E["POST /api/v1/webhooks/twilio/voice/menu?attempt=N"]
    E --> F{"Digits"}
    F -->|"1"| G["Update lead.insurance_category = auto + Hangup"]
    F -->|"2"| H["Update lead.insurance_category = home + Hangup"]
    F -->|"3"| I["Update lead.insurance_category = life + Hangup"]
    F -->|"0"| J["Create deduplicated CallbackRequest (UNIQUE source_call_id) + Hangup"]
    F -->|"Invalid / empty"| K{"attempt < MAX_IVR_ATTEMPTS (2)?"}
    K -->|"Yes"| L["Re-prompt Gather (attempt=N+1)"]
    K -->|"No"| M["Speak max-attempts message + Hangup"]
```

- Every prompt explicitly identifies the line as a **demonstration service**.
- Selecting `0` creates a `CallbackRequest` record only — it **never** claims an appointment has been confirmed.
- Retries are bounded by `MAX_IVR_ATTEMPTS = 2` to prevent infinite IVR loops.
