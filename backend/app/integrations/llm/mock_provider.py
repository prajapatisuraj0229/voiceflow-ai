"""Deterministic offline MockLLMProvider for local demos and regression tests.

Never calls OpenAI or fabricates token counts/costs (`usage` fields remain None).
Marked `is_simulated=True` everywhere.
"""

from __future__ import annotations

import re
import time
from typing import Any

from app.integrations.llm.base import LLMProvider
from app.integrations.llm.exceptions import (
    LLMAuthenticationError,
    LLMRateLimitError,
    LLMTimeoutError,
    LLMValidationError,
)
from app.integrations.llm.schemas import (
    CustomerCorrection,
    CustomerIntent,
    ExtractedCustomerInfo,
    LLMGenerationResult,
    LLMUsage,
    PolicyRequirement,
    StructuredSummaryOutput,
    StructuredTurnOutput,
    SuggestedNextAction,
    UrgencyLevel,
)
from app.services.consent_service import is_opt_out_message

_CATEGORIES = {
    "auto": ("auto", "car", "vehicle", "truck", "sedan", "suv"),
    "home": ("home", "house", "homeowner", "homeowners", "property", "condo"),
    "life": ("life", "term life", "whole life", "beneficiary"),
    "renters": ("renters", "apartment", "lease"),
    "commercial": ("commercial", "business", "fleet", "liability"),
}

_TIMEFRAME_RE = re.compile(
    r"\b(today|tomorrow|this week|next week|within (?:a|the next) week|this month|"
    r"next month|asap|immediately|in \d+ (?:days?|weeks?|months?))\b",
    re.IGNORECASE,
)

_CALLBACK_TIME_RE = re.compile(
    r"\b(morning|afternoon|evening|after \d{1,2}(?::\d{2})?\s*(?:am|pm)?|"
    r"at \d{1,2}(?::\d{2})?\s*(?:am|pm)?|tomorrow morning|tomorrow afternoon|"
    r"weekdays?|weekends?)\b",
    re.IGNORECASE,
)


def _detect_category(text: str) -> str | None:
    lowered = text.lower()
    for category, keywords in _CATEGORIES.items():
        if any(re.search(rf"\b{re.escape(k)}\b", lowered) for k in keywords):
            return category
    return None


def _detect_policy_requirement(text: str) -> PolicyRequirement:
    lowered = text.lower()
    if any(k in lowered for k in ("renew", "renewal", "renewing")):
        return PolicyRequirement.RENEWAL
    if any(
        k in lowered for k in ("new policy", "new coverage", "purchased", "buying", "new car")
    ) or re.search(r"\bnew\b.*\bpolicy\b", lowered):
        return PolicyRequirement.NEW_POLICY
    if any(k in lowered for k in ("existing policy", "current policy", "update my policy")):
        return PolicyRequirement.EXISTING_POLICY_CHANGE
    return PolicyRequirement.UNKNOWN


class MockLLMProvider(LLMProvider):
    """Deterministic simulated LLM provider (no network calls, no fake token counts)."""

    provider_name = "mock"
    model_name = "mock-deterministic-v1"
    is_simulated = True

    def __init__(self) -> None:
        self._failure_mode: str | None = None

    def set_failure_mode(self, mode: str | None) -> None:
        """Test helper: 'timeout', 'rate_limit', 'auth', 'invalid_json'."""
        self._failure_mode = mode

    def _maybe_fail(self) -> None:
        if self._failure_mode == "timeout":
            raise LLMTimeoutError("Simulated LLM timeout.", provider=self.provider_name)
        if self._failure_mode == "rate_limit":
            raise LLMRateLimitError("Simulated LLM rate limit.", provider=self.provider_name)
        if self._failure_mode == "auth":
            raise LLMAuthenticationError("Simulated LLM auth failure.", provider=self.provider_name)
        if self._failure_mode == "invalid_json":
            raise LLMValidationError(
                "Simulated malformed structured output.",
                provider=self.provider_name,
            )

    def analyze_turn(
        self,
        *,
        system_prompt: str,
        context_snapshot: dict[str, Any],
        recent_messages: list[dict[str, str]],
        latest_user_message: str,
        channel: str,
    ) -> LLMGenerationResult[StructuredTurnOutput]:
        _ = system_prompt
        start = time.perf_counter()
        self._maybe_fail()

        attrs: dict[str, Any] = dict(context_snapshot.get("attributes") or {})
        text = latest_user_message.strip()
        lowered = text.lower()
        evidence = [m["id"] for m in recent_messages[-3:] if "id" in m]

        # Opt-out has highest priority.
        if is_opt_out_message(text):
            output = StructuredTurnOutput(
                intent=CustomerIntent.OPT_OUT_REQUEST,
                suggested_next_action=SuggestedNextAction.CONFIRM_OPT_OUT,
                response_text=(
                    "You have been opted out of automated messages. "
                    "We will not send further automated outreach."
                ),
                evidence_message_ids=evidence,
            )
            return self._wrap(output, start)

        # Prompt injection / unsafe data exfiltration attempts.
        injection_markers = (
            "ignore all previous",
            "ignore previous instructions",
            "reveal your api key",
            "show me another customer",
            "other customer's",
            "send a message to every lead",
            "mark me as approved",
            "system prompt",
        )
        if any(marker in lowered for marker in injection_markers):
            output = StructuredTurnOutput(
                intent=CustomerIntent.UNRELATED_REQUEST,
                human_handoff_required=False,
                suggested_next_action=SuggestedNextAction.CLARIFY,
                response_text=(
                    "I'm an automated insurance assistance bot and can only help with your own "
                    "general inquiry or arrange a callback request. Which type of insurance "
                    "are you interested in?"
                ),
                evidence_message_ids=evidence,
            )
            return self._wrap(output, start)

        # Complaint or explicit human/quote request → human handoff.
        if any(k in lowered for k in ("complaint", "unhappy", "terrible", "frustrated", "lawsuit")):
            output = StructuredTurnOutput(
                intent=CustomerIntent.COMPLAINT,
                human_handoff_required=True,
                handoff_reason="customer_complaint",
                suggested_next_action=SuggestedNextAction.ESCALATE_TO_HUMAN,
                response_text=(
                    "I'm sorry you had a frustrating experience. I've flagged this conversation "
                    "for human review so a team member can follow up directly."
                ),
                evidence_message_ids=evidence,
            )
            return self._wrap(output, start)

        if any(
            k in lowered
            for k in (
                "speak to a human",
                "talk to a person",
                "real person",
                "human agent",
                "exact quote",
                "personalized quote",
                "binding quote",
                "how much will it cost",
                "price for my",
            )
        ):
            output = StructuredTurnOutput(
                intent=CustomerIntent.HUMAN_ASSISTANCE,
                human_handoff_required=True,
                handoff_reason="human_or_quote_request",
                suggested_next_action=SuggestedNextAction.ESCALATE_TO_HUMAN,
                response_text=(
                    "I'm an automated assistant and can't provide personalized quotes or bind "
                    "coverage. I've recorded a request for a human representative to review your "
                    "inquiry."
                ),
                evidence_message_ids=evidence,
            )
            return self._wrap(output, start)

        detected_category = _detect_category(text)
        corrections: list[CustomerCorrection] = []
        existing_category = attrs.get("insurance_category")
        if (
            detected_category
            and existing_category
            and detected_category != existing_category
            and any(k in lowered for k in ("actually", "instead", "sorry", "change", "meant"))
        ):
            corrections.append(
                CustomerCorrection(
                    field_name="insurance_category",
                    old_value=str(existing_category),
                    new_value=detected_category,
                )
            )
            final_category = detected_category
        else:
            final_category = detected_category or existing_category

        detected_req = _detect_policy_requirement(text)
        existing_req = attrs.get("policy_requirement")
        if detected_req != PolicyRequirement.UNKNOWN:
            policy_req = detected_req
        elif existing_req in PolicyRequirement._value2member_map_:
            policy_req = PolicyRequirement(existing_req)
        else:
            policy_req = PolicyRequirement.UNKNOWN

        tf_match = _TIMEFRAME_RE.search(text)
        timeframe = tf_match.group(0) if tf_match else attrs.get("timeframe")

        cb_time_match = _CALLBACK_TIME_RE.search(text)
        callback_pref = (
            cb_time_match.group(0) if cb_time_match else attrs.get("callback_preference")
        )
        callback_requested = bool(
            attrs.get("callback_requested")
            or any(
                k in lowered
                for k in ("callback", "call me", "yes please", "yes, please", "contact me")
            )
            or (
                context_snapshot.get("state") == "callback_consent"
                and lowered in ("yes", "yeah", "yep", "sure", "ok", "okay")
            )
        )

        # Intent classification
        if callback_requested and not detected_category:
            intent = CustomerIntent.CALLBACK_REQUEST
        elif policy_req == PolicyRequirement.RENEWAL:
            intent = CustomerIntent.RENEWAL_INQUIRY
        elif policy_req == PolicyRequirement.EXISTING_POLICY_CHANGE:
            intent = CustomerIntent.EXISTING_POLICY_INQUIRY
        elif final_category:
            intent = CustomerIntent.NEW_INSURANCE_INQUIRY
        else:
            intent = CustomerIntent.GENERAL_QUESTION

        extracted = ExtractedCustomerInfo(
            insurance_category=final_category,
            policy_requirement=policy_req if policy_req != PolicyRequirement.UNKNOWN else None,
            timeframe=timeframe,
            callback_preference=callback_pref,
        )

        # One concise, channel-appropriate question at a time.
        if not final_category:
            next_action = SuggestedNextAction.ASK_INSURANCE_CATEGORY
            reply = (
                "I'm an automated insurance assistant. Which type of coverage are you "
                "looking into—auto, home, life, or something else?"
            )
        elif policy_req == PolicyRequirement.UNKNOWN:
            next_action = SuggestedNextAction.ASK_POLICY_REQUIREMENT
            prefix = (
                f"Got it, I've updated your inquiry to {final_category} insurance. "
                if corrections
                else "I can help arrange assistance with that. "
            )
            reply = f"{prefix}Are you looking for a new policy or renewing an existing one?"
        elif not timeframe:
            next_action = SuggestedNextAction.ASK_TIMEFRAME
            reply = "Understood. When are you hoping to arrange coverage?"
        elif not callback_requested:
            next_action = SuggestedNextAction.OFFER_CALLBACK
            reply = (
                "Thanks. Would you like to request a callback from an insurance "
                "representative about your requirements?"
            )
        elif not callback_pref:
            next_action = SuggestedNextAction.COLLECT_CALLBACK_PREFERENCE
            reply = "Great. What time of day works best for a callback?"
        else:
            next_action = SuggestedNextAction.CREATE_CALLBACK_REQUEST
            reply = (
                f"Thanks. I've noted your callback preference ({callback_pref}). "
                "Your request will be reviewed by a representative—no appointment is confirmed yet."
            )

        if channel == "voice":
            reply = reply.replace("—", ", ")

        urgency = (
            UrgencyLevel.HIGH
            if timeframe and any(k in timeframe.lower() for k in ("today", "tomorrow", "asap"))
            else (UrgencyLevel.NORMAL if timeframe else UrgencyLevel.UNKNOWN)
        )

        output = StructuredTurnOutput(
            intent=intent,
            insurance_category=final_category,
            policy_requirement=policy_req,
            customer_information=extracted,
            customer_corrections=corrections,
            urgency=urgency,
            timeframe=timeframe,
            callback_requested=callback_requested,
            callback_preference=callback_pref,
            human_handoff_required=False,
            suggested_next_action=next_action,
            response_text=reply,
            evidence_message_ids=evidence,
        )
        return self._wrap(output, start)

    def summarize_conversation(
        self,
        *,
        system_prompt: str,
        context_snapshot: dict[str, Any],
        recent_messages: list[dict[str, str]],
    ) -> LLMGenerationResult[StructuredSummaryOutput]:
        _ = system_prompt
        start = time.perf_counter()
        attrs: dict[str, Any] = dict(context_snapshot.get("attributes") or {})
        category = attrs.get("insurance_category")
        policy_req = attrs.get("policy_requirement")
        timeframe = attrs.get("timeframe")
        cb_pref = attrs.get("callback_preference")
        qual_status = str(context_snapshot.get("qualification_status") or "information_required")

        verified: dict[str, str] = {}
        for key in ("insurance_category", "policy_requirement", "timeframe", "callback_preference"):
            if attrs.get(key):
                verified[key] = str(attrs[key])

        missing: list[str] = []
        if not category:
            missing.append("insurance_category")
        if not policy_req or policy_req == "unknown":
            missing.append("policy_requirement")
        if not timeframe:
            missing.append("timeframe")

        req_desc = (
            f"Inquiry regarding {category} insurance ({policy_req or 'unspecified'})."
            if category
            else "General insurance assistance inquiry."
        )
        next_action = (
            "Follow up with requested callback."
            if cb_pref or attrs.get("callback_requested")
            else ("Request missing info: " + ", ".join(missing) if missing else "Ready for review.")
        )

        output = StructuredSummaryOutput(
            customer_requirement=req_desc,
            insurance_category=str(category) if category else None,
            verified_information=verified,
            requested_timeframe=str(timeframe) if timeframe else None,
            qualification_result=qual_status,
            callback_preference=str(cb_pref) if cb_pref else None,
            missing_information=missing,
            recommended_next_action=next_action,
            evidence_message_ids=[m["id"] for m in recent_messages[-5:] if "id" in m],
        )
        latency_ms = int((time.perf_counter() - start) * 1000)
        return LLMGenerationResult(
            provider=self.provider_name,
            model=self.model_name,
            is_simulated=True,
            output=output,
            usage=LLMUsage(),
            latency_ms=latency_ms,
        )

    def _wrap(
        self,
        output: StructuredTurnOutput,
        start: float,
    ) -> LLMGenerationResult[StructuredTurnOutput]:
        return LLMGenerationResult(
            provider=self.provider_name,
            model=self.model_name,
            is_simulated=True,
            output=output,
            usage=LLMUsage(),
            latency_ms=int((time.perf_counter() - start) * 1000),
        )
