# AI Architecture — VoiceFlow AI (Phase 3)

```mermaid
flowchart TD
    A["OutboxWorker claims sms.process_inbound"] --> B["Phase A: Load bounded memory & eligibility (short DB txn)"]
    B --> C{"human_controlled or opted_out?"}
    C -->|"Yes"| D["Skip automated reply"]
    C -->|"No"| E["Phase B: LLMProvider.analyze_turn (NO DB txn held)"]
    E --> F{"Valid StructuredTurnOutput?"}
    F -->|"No / Timeout"| G["Bounded retry → SAFE_FALLBACK_MESSAGE + AiRun(fallback=true)"]
    F -->|"Yes"| H["Phase C: Optimistic version check (WHERE version = expected)"]
    H --> I["Deterministic state machine + qualification rules"]
    I --> J["Restricted idempotent tools (callback / handoff / lead category)"]
    J --> K["Persist AiRun, LeadQualification, summary & ONE reply OutboxJob"]
```

- **LLM provider:** `openai` SDK (`OpenAIProvider`) using Structured Outputs (`response_format=StructuredTurnOutput`), isolated behind `LLMProvider`. Default is `LLM_PROVIDER=mock` (`MockLLMProvider`).
- **Voice agent provider:** Selected **Retell AI** (`VOICE_PROVIDER=mock`, `VOICE_AGENT_ENABLED=false` by default) over LiveKit because it connects cleanly to Twilio/webhooks without operating a WebRTC media server cluster. Existing Twilio IVR remains intact as the deterministic fallback.
- **No silent fallback:** Live mode never pretends a mock result came from OpenAI or Retell AI.
