"""Auditable, business-rule-driven lead qualification service.

The LLM extracts candidate attributes; application code determines qualification.
`priority_score` is strictly an operational prioritization score — never used
for insurance eligibility, pricing, underwriting, or coverage decisions.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.models.enums import LeadQualificationDecision


@dataclass(frozen=True)
class QualificationOutcome:
    decision: LeadQualificationDecision
    priority_score: int
    reasons: list[str]
    evaluated_attributes: dict[str, Any]


def evaluate_lead_qualification(
    *,
    attributes: dict[str, Any],
    opted_out: bool,
    human_handoff_required: bool,
    outreach_consent: bool,
) -> QualificationOutcome:
    """Evaluate qualification status deterministically from verified attributes."""
    reasons: list[str] = []
    score = 0

    if opted_out:
        return QualificationOutcome(
            decision=LeadQualificationDecision.OPTED_OUT,
            priority_score=0,
            reasons=["Lead has opted out of automated communications."],
            evaluated_attributes=dict(attributes),
        )

    if human_handoff_required:
        return QualificationOutcome(
            decision=LeadQualificationDecision.HUMAN_REVIEW_REQUIRED,
            priority_score=70,
            reasons=["Customer requested human assistance, personalized quote, or review."],
            evaluated_attributes=dict(attributes),
        )

    category = attributes.get("insurance_category")
    policy_req = attributes.get("policy_requirement")
    timeframe = attributes.get("timeframe")
    callback_requested = bool(attributes.get("callback_requested"))

    if category and category != "other":
        score += 25
        reasons.append(f"Insurance category identified ({category}).")
    if policy_req and policy_req != "unknown":
        score += 20
        reasons.append(f"Policy requirement identified ({policy_req}).")
    if timeframe:
        score += 25
        reasons.append(f"Requested coverage timeframe provided ({timeframe}).")
    if callback_requested:
        score += 20
        reasons.append("Customer requested a callback from a representative.")
    if outreach_consent:
        score += 10
        reasons.append("Communication consent recorded.")

    if callback_requested and category:
        decision = LeadQualificationDecision.CALLBACK_REQUESTED
    elif category and category != "other" and policy_req not in (None, "unknown") and timeframe:
        decision = LeadQualificationDecision.QUALIFIED
    elif category or policy_req or timeframe:
        decision = LeadQualificationDecision.INFORMATION_REQUIRED
    else:
        decision = LeadQualificationDecision.INFORMATION_REQUIRED
        reasons.append("Insufficient information to qualify lead yet.")

    return QualificationOutcome(
        decision=decision,
        priority_score=min(score, 100),
        reasons=reasons,
        evaluated_attributes={
            "insurance_category": category,
            "policy_requirement": policy_req,
            "timeframe": timeframe,
            "callback_requested": callback_requested,
            "outreach_consent": outreach_consent,
        },
    )
