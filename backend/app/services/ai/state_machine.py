"""Deterministic conversation state machine (LLM cannot arbitrarily set states)."""

from __future__ import annotations

from app.integrations.llm.schemas import CustomerIntent, StructuredTurnOutput
from app.models.enums import ConversationState

ALLOWED_TRANSITIONS: dict[ConversationState, frozenset[ConversationState]] = {
    ConversationState.NEW: frozenset(
        {
            ConversationState.GREETING,
            ConversationState.INTENT_IDENTIFICATION,
            ConversationState.INFORMATION_COLLECTION,
            ConversationState.QUALIFICATION,
            ConversationState.CALLBACK_CONSENT,
            ConversationState.CALLBACK_PREFERENCE_COLLECTION,
            ConversationState.HANDOFF_REQUESTED,
            ConversationState.OPTED_OUT,
            ConversationState.FAILED,
        }
    ),
    ConversationState.GREETING: frozenset(
        {
            ConversationState.INTENT_IDENTIFICATION,
            ConversationState.INFORMATION_COLLECTION,
            ConversationState.HANDOFF_REQUESTED,
            ConversationState.OPTED_OUT,
            ConversationState.FAILED,
        }
    ),
    ConversationState.INTENT_IDENTIFICATION: frozenset(
        {
            ConversationState.INFORMATION_COLLECTION,
            ConversationState.QUALIFICATION,
            ConversationState.CALLBACK_CONSENT,
            ConversationState.CALLBACK_PREFERENCE_COLLECTION,
            ConversationState.HANDOFF_REQUESTED,
            ConversationState.OPTED_OUT,
            ConversationState.FAILED,
        }
    ),
    ConversationState.INFORMATION_COLLECTION: frozenset(
        {
            ConversationState.INFORMATION_COLLECTION,
            ConversationState.QUALIFICATION,
            ConversationState.CALLBACK_CONSENT,
            ConversationState.CALLBACK_PREFERENCE_COLLECTION,
            ConversationState.HANDOFF_REQUESTED,
            ConversationState.OPTED_OUT,
            ConversationState.FAILED,
        }
    ),
    ConversationState.QUALIFICATION: frozenset(
        {
            ConversationState.INFORMATION_COLLECTION,
            ConversationState.CALLBACK_CONSENT,
            ConversationState.CALLBACK_PREFERENCE_COLLECTION,
            ConversationState.HANDOFF_REQUESTED,
            ConversationState.COMPLETED,
            ConversationState.OPTED_OUT,
            ConversationState.FAILED,
        }
    ),
    ConversationState.CALLBACK_CONSENT: frozenset(
        {
            ConversationState.INFORMATION_COLLECTION,
            ConversationState.CALLBACK_PREFERENCE_COLLECTION,
            ConversationState.COMPLETED,
            ConversationState.HANDOFF_REQUESTED,
            ConversationState.OPTED_OUT,
            ConversationState.FAILED,
        }
    ),
    ConversationState.CALLBACK_PREFERENCE_COLLECTION: frozenset(
        {
            ConversationState.COMPLETED,
            ConversationState.HANDOFF_REQUESTED,
            ConversationState.OPTED_OUT,
            ConversationState.FAILED,
        }
    ),
    ConversationState.HANDOFF_REQUESTED: frozenset(
        {
            ConversationState.HANDOFF_REQUESTED,
            ConversationState.OPTED_OUT,
            ConversationState.COMPLETED,
            # Resuming from human handoff requires explicit authorized API call.
            ConversationState.INFORMATION_COLLECTION,
        }
    ),
    ConversationState.COMPLETED: frozenset(
        {
            ConversationState.INTENT_IDENTIFICATION,
            ConversationState.INFORMATION_COLLECTION,
            ConversationState.HANDOFF_REQUESTED,
            ConversationState.OPTED_OUT,
        }
    ),
    ConversationState.OPTED_OUT: frozenset({ConversationState.OPTED_OUT}),
    ConversationState.FAILED: frozenset(
        {
            ConversationState.INFORMATION_COLLECTION,
            ConversationState.HANDOFF_REQUESTED,
            ConversationState.OPTED_OUT,
        }
    ),
}


def can_transition(current: ConversationState, target: ConversationState) -> bool:
    return target in ALLOWED_TRANSITIONS.get(current, frozenset())


def compute_next_state(
    *,
    current_state: ConversationState,
    turn_output: StructuredTurnOutput,
    merged_attributes: dict[str, object],
    opted_out: bool,
) -> ConversationState:
    """Resolve the next valid conversation state deterministically."""
    if opted_out or turn_output.intent == CustomerIntent.OPT_OUT_REQUEST:
        return ConversationState.OPTED_OUT

    if current_state == ConversationState.OPTED_OUT:
        return ConversationState.OPTED_OUT

    if turn_output.human_handoff_required or turn_output.intent in (
        CustomerIntent.HUMAN_ASSISTANCE,
        CustomerIntent.COMPLAINT,
    ):
        target = ConversationState.HANDOFF_REQUESTED
    elif merged_attributes.get("callback_requested") and merged_attributes.get(
        "callback_preference"
    ):
        target = ConversationState.COMPLETED
    elif merged_attributes.get("callback_requested"):
        target = ConversationState.CALLBACK_PREFERENCE_COLLECTION
    elif (
        merged_attributes.get("insurance_category")
        and merged_attributes.get("policy_requirement") not in (None, "unknown")
        and merged_attributes.get("timeframe")
    ):
        target = ConversationState.CALLBACK_CONSENT
    elif merged_attributes.get("insurance_category"):
        target = ConversationState.INFORMATION_COLLECTION
    else:
        target = ConversationState.INTENT_IDENTIFICATION

    if can_transition(current_state, target):
        return target
    return current_state
