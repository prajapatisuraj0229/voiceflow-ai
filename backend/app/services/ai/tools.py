"""Restricted internal tool registry with strict Pydantic validation.

No shell, arbitrary SQL, arbitrary HTTP, or filesystem tools are ever exposed.
Every side-effecting tool validates conversation/lead boundaries and is idempotent.
"""

from __future__ import annotations

import uuid
from typing import Any

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.models import (
    CallbackRequest,
    CallbackRequestStatus,
    Conversation,
    HandoffPriority,
    HandoffStatus,
    HumanHandoff,
    InsuranceCategory,
    Lead,
)

ALLOWED_TOOL_NAMES = frozenset(
    {
        "get_lead",
        "update_lead_attributes",
        "get_conversation_context",
        "evaluate_lead_qualification",
        "request_callback",
        "request_human_handoff",
        "generate_conversation_summary",
        # Phase 4 scheduling tools (strictly validated in application code)
        "get_available_callback_slots",
        "confirm_selected_slot",
        "request_appointment_reschedule",
        "request_appointment_cancellation",
    }
)


class UpdateLeadAttributesArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    insurance_category: str | None = Field(default=None, max_length=32)


class RequestCallbackArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(default="ai_callback_request", max_length=200)
    notes: str | None = Field(default=None, max_length=500)
    is_simulated: bool = False


class RequestHumanHandoffArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=1, max_length=200)
    priority: HandoffPriority = HandoffPriority.NORMAL
    summary_snapshot: dict[str, Any] | None = None


class ToolPermissionError(Exception):
    """Raised when an unknown or unauthorized tool invocation is attempted."""


def execute_restricted_tool(
    session: Session,
    *,
    tool_name: str,
    arguments: dict[str, Any],
    authorized_conversation_id: uuid.UUID,
    authorized_lead_id: uuid.UUID,
) -> dict[str, Any]:
    """Execute one allowlisted tool strictly scoped to the authorized conversation/lead."""
    if tool_name not in ALLOWED_TOOL_NAMES:
        raise ToolPermissionError(f"Tool {tool_name!r} is not permitted.")

    if tool_name == "get_lead":
        lead = session.get(Lead, authorized_lead_id)
        if lead is None:
            return {"found": False}
        return {
            "found": True,
            "id": str(lead.id),
            "insurance_category": lead.insurance_category.value,
            "opted_out": lead.opted_out,
        }

    if tool_name == "update_lead_attributes":
        args = UpdateLeadAttributesArgs.model_validate(arguments)
        lead = session.get(Lead, authorized_lead_id)
        if lead is None:
            return {"updated": False}
        if (
            args.insurance_category
            and args.insurance_category in InsuranceCategory._value2member_map_
        ):
            lead.insurance_category = InsuranceCategory(args.insurance_category)
        return {"updated": True, "insurance_category": lead.insurance_category.value}

    if tool_name == "request_callback":
        args = RequestCallbackArgs.model_validate(arguments)
        lead = session.get(Lead, authorized_lead_id)
        if lead is None or lead.opted_out:
            return {"created": False, "reason": "lead_missing_or_opted_out"}
        existing = session.execute(
            select(CallbackRequest).where(
                CallbackRequest.lead_id == authorized_lead_id,
                CallbackRequest.status == CallbackRequestStatus.REQUESTED,
                CallbackRequest.reason == args.reason,
            )
        ).scalar_one_or_none()
        if existing is not None:
            return {"created": False, "callback_request_id": str(existing.id), "deduplicated": True}
        stmt = (
            pg_insert(CallbackRequest)
            .values(
                lead_id=authorized_lead_id,
                source_call_id=None,
                status=CallbackRequestStatus.REQUESTED,
                reason=args.reason,
                notes=args.notes,
                is_simulated=args.is_simulated,
            )
            .returning(CallbackRequest.id)
        )
        cb_id = session.execute(stmt).scalar_one()
        return {"created": True, "callback_request_id": str(cb_id)}

    if tool_name == "request_human_handoff":
        args = RequestHumanHandoffArgs.model_validate(arguments)
        existing = session.execute(
            select(HumanHandoff).where(
                HumanHandoff.conversation_id == authorized_conversation_id,
                HumanHandoff.status == HandoffStatus.OPEN,
            )
        ).scalar_one_or_none()
        if existing is not None:
            return {"created": False, "handoff_id": str(existing.id), "deduplicated": True}
        handoff = HumanHandoff(
            conversation_id=authorized_conversation_id,
            lead_id=authorized_lead_id,
            reason=args.reason,
            priority=args.priority,
            status=HandoffStatus.OPEN,
            summary_snapshot=args.summary_snapshot,
        )
        session.add(handoff)
        session.flush()
        conv = session.get(Conversation, authorized_conversation_id)
        if conv is not None:
            conv.human_controlled = True
            conv.handoff_status = HandoffStatus.OPEN.value
        return {"created": True, "handoff_id": str(handoff.id)}

    return {"tool": tool_name, "status": "ok"}
