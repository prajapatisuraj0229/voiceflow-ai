"""Strict Pydantic schemas for AI structured outputs and usage metadata."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class CustomerIntent(StrEnum):
    NEW_INSURANCE_INQUIRY = "new_insurance_inquiry"
    EXISTING_POLICY_INQUIRY = "existing_policy_inquiry"
    RENEWAL_INQUIRY = "renewal_inquiry"
    GENERAL_QUESTION = "general_question"
    CALLBACK_REQUEST = "callback_request"
    HUMAN_ASSISTANCE = "human_assistance"
    OPT_OUT_REQUEST = "opt_out_request"
    COMPLAINT = "complaint"
    UNRELATED_REQUEST = "unrelated_request"
    UNKNOWN = "unknown"


class PolicyRequirement(StrEnum):
    NEW_POLICY = "new_policy"
    RENEWAL = "renewal"
    EXISTING_POLICY_CHANGE = "existing_policy_change"
    GENERAL_INFO = "general_info"
    UNKNOWN = "unknown"


class UrgencyLevel(StrEnum):
    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
    UNKNOWN = "unknown"


class SuggestedNextAction(StrEnum):
    ASK_POLICY_REQUIREMENT = "ask_policy_requirement"
    ASK_TIMEFRAME = "ask_timeframe"
    ASK_INSURANCE_CATEGORY = "ask_insurance_category"
    OFFER_CALLBACK = "offer_callback"
    COLLECT_CALLBACK_PREFERENCE = "collect_callback_preference"
    CREATE_CALLBACK_REQUEST = "create_callback_request"
    ESCALATE_TO_HUMAN = "escalate_to_human"
    CONFIRM_OPT_OUT = "confirm_opt_out"
    CLARIFY = "clarify"
    CLOSE_CONVERSATION = "close_conversation"


class ExtractedCustomerInfo(BaseModel):
    """Validated non-sensitive customer attributes extracted from conversation."""

    model_config = ConfigDict(extra="forbid")

    insurance_category: str | None = Field(default=None, max_length=32)
    policy_requirement: PolicyRequirement | None = None
    timeframe: str | None = Field(default=None, max_length=120)
    callback_preference: str | None = Field(default=None, max_length=160)
    vehicle_count: int | None = Field(default=None, ge=1, le=50)
    property_type: str | None = Field(default=None, max_length=64)


class CustomerCorrection(BaseModel):
    """Explicit correction overriding a previously supplied attribute."""

    model_config = ConfigDict(extra="forbid")

    field_name: str = Field(min_length=1, max_length=64)
    old_value: str | None = Field(default=None, max_length=120)
    new_value: str = Field(min_length=1, max_length=120)


class StructuredTurnOutput(BaseModel):
    """Strict schema every LLM response must conform to before any state update."""

    model_config = ConfigDict(extra="forbid")

    intent: CustomerIntent
    insurance_category: str | None = Field(default=None, max_length=32)
    policy_requirement: PolicyRequirement = PolicyRequirement.UNKNOWN
    customer_information: ExtractedCustomerInfo = Field(default_factory=ExtractedCustomerInfo)
    customer_corrections: list[CustomerCorrection] = Field(default_factory=list, max_length=5)
    urgency: UrgencyLevel = UrgencyLevel.UNKNOWN
    timeframe: str | None = Field(default=None, max_length=120)
    callback_requested: bool = False
    callback_preference: str | None = Field(default=None, max_length=160)
    human_handoff_required: bool = False
    handoff_reason: str | None = Field(default=None, max_length=200)
    suggested_next_action: SuggestedNextAction = SuggestedNextAction.CLARIFY
    response_text: str = Field(min_length=1, max_length=1200)
    evidence_message_ids: list[str] = Field(default_factory=list, max_length=20)


class StructuredSummaryOutput(BaseModel):
    """Structured conversation summary prepared for human review and future CRM sync."""

    model_config = ConfigDict(extra="forbid")

    customer_requirement: str = Field(min_length=1, max_length=400)
    insurance_category: str | None = Field(default=None, max_length=32)
    verified_information: dict[str, str] = Field(default_factory=dict)
    requested_timeframe: str | None = Field(default=None, max_length=120)
    qualification_result: str = Field(min_length=1, max_length=64)
    callback_preference: str | None = Field(default=None, max_length=160)
    missing_information: list[str] = Field(default_factory=list, max_length=10)
    recommended_next_action: str = Field(min_length=1, max_length=240)
    evidence_message_ids: list[str] = Field(default_factory=list, max_length=20)


class LLMUsage(BaseModel):
    """Token usage reported by provider (None for mock mode — never fabricated)."""

    input_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None
    estimated_cost_usd: float | None = None


class LLMGenerationResult[T](BaseModel):
    """Envelope combining validated structured output with provider metadata."""

    provider: str
    model: str
    is_simulated: bool
    output: T
    usage: LLMUsage = Field(default_factory=LLMUsage)
    latency_ms: int = 0
    retry_count: int = 0
