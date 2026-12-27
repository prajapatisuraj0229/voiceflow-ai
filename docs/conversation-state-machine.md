# Conversation State Machine & Memory — VoiceFlow AI (Phase 3)

States persisted in PostgreSQL (`conversations.state` enum):
`new`, `greeting`, `intent_identification`, `information_collection`, `qualification`, `callback_consent`, `callback_preference_collection`, `handoff_requested`, `completed`, `opted_out`, `failed`.

- Transitions are governed exclusively by `app/services/ai/state_machine.py` (`ALLOWED_TRANSITIONS`). The LLM cannot arbitrarily change conversation state.
- `OPTED_OUT` is terminal and cannot be exited by an AI turn.
- `HANDOFF_REQUESTED` pauses automated replies until explicitly resumed via `POST /api/v1/conversations/{id}/resume`.
- **Bounded memory (`memory_service.py`):** Loads at most the last 12 messages (within character budget) strictly filtered by `conversation_id`, preserving verified attributes, recent corrections, consent/opt-out state, and structured summary.
- **Concurrency:** Optimistic locking (`UPDATE conversations ... WHERE id = :id AND version = :expected_version`) prevents stale workers from overwriting newer state.
