"""Deterministic rule-based SMS response engine (Phase 2 placeholder for AI engine).

Clearly tagged with `ENGINE_ID = "rule_based_v1"`. The full LLM-powered
conversation engine is deferred to Phase 3.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.services.consent_service import is_opt_out_message

ENGINE_ID = "rule_based_v1"


@dataclass(frozen=True)
class RuleResponse:
    reply_text: str
    engine: str = ENGINE_ID
    intent: str = "general"
    suppress_reply: bool = False


def generate_rule_based_reply(message_body: str) -> RuleResponse:
    """Return a deterministic insurance response based on keyword rules."""
    text = message_body.strip().lower()

    if is_opt_out_message(message_body):
        return RuleResponse(
            reply_text=(
                "You have been opted out of automated messages from this demo service. "
                "No further automated outreach will be sent."
            ),
            intent="opt_out",
            suppress_reply=True,
        )

    if any(k in text for k in ("auto", "car", "vehicle", "truck")):
        return RuleResponse(
            reply_text=(
                "Thanks for contacting us. Are you looking for a new auto insurance "
                "policy or renewing an existing policy?"
            ),
            intent="auto_insurance",
        )

    if any(k in text for k in ("home", "house", "homeowner", "property", "renters")):
        return RuleResponse(
            reply_text=(
                "Thanks for contacting us. Are you seeking homeowners coverage for a "
                "new purchase or reviewing an existing policy?"
            ),
            intent="home_insurance",
        )

    if any(k in text for k in ("life", "term", "whole life", "beneficiary")):
        return RuleResponse(
            reply_text=(
                "Thanks for contacting us. Are you interested in term life or "
                "permanent life insurance options?"
            ),
            intent="life_insurance",
        )

    if any(k in text for k in ("callback", "call me", "agent", "speak", "talk")):
        return RuleResponse(
            reply_text=(
                "Thanks for reaching out. We have noted your request for a callback "
                "from an independent insurance agent (demo mode — no live call scheduled)."
            ),
            intent="callback_request",
        )

    return RuleResponse(
        reply_text=(
            "Thanks for messaging our insurance assistance demo service. Reply with "
            "'auto', 'home', 'life', or 'callback' so we can route your inquiry. "
            "Reply STOP to opt out."
        ),
        intent="general",
    )
