"""Conversation thread, summary, qualification, and handoff endpoints."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import get_db_session
from app.core.exceptions import NotFoundError
from app.models import (
    Conversation,
    ConversationState,
    HandoffStatus,
    HumanHandoff,
    LeadQualification,
)
from app.models.enums import ConversationChannel, ConversationStatus
from app.schemas.common import PageMeta, PaginatedResponse
from app.schemas.conversation import ConversationRead, HandoffRequestCreate
from app.services.ai.tools import execute_restricted_tool
from app.services.conversation_service import ConversationService

router = APIRouter(prefix="/conversations", tags=["conversations"])


@router.get(
    "",
    response_model=PaginatedResponse[ConversationRead],
    summary="List conversations",
)
def list_conversations(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    lead_id: uuid.UUID | None = Query(default=None),
    channel: ConversationChannel | None = Query(default=None),
    status_filter: ConversationStatus | None = Query(default=None, alias="status"),
    session: Session = Depends(get_db_session),
) -> PaginatedResponse[ConversationRead]:
    items, total = ConversationService(session).list_conversations(
        limit=limit,
        offset=offset,
        lead_id=lead_id,
        channel=channel,
        status=status_filter,
    )
    return PaginatedResponse(
        items=[ConversationRead.model_validate(item) for item in items],
        meta=PageMeta(
            total=total,
            limit=limit,
            offset=offset,
            has_more=(offset + len(items)) < total,
        ),
    )


@router.get(
    "/{conversation_id}",
    response_model=ConversationRead,
    summary="Get a conversation with state and bounded memory",
)
def get_conversation(
    conversation_id: uuid.UUID,
    session: Session = Depends(get_db_session),
) -> ConversationRead:
    conv = session.get(Conversation, conversation_id)
    if conv is None:
        raise NotFoundError(f"Conversation {conversation_id} was not found.")
    return ConversationRead.model_validate(conv)


@router.get(
    "/{conversation_id}/summary",
    summary="Get the persisted structured conversation summary",
)
def get_conversation_summary(
    conversation_id: uuid.UUID,
    session: Session = Depends(get_db_session),
) -> dict[str, Any]:
    conv = session.get(Conversation, conversation_id)
    if conv is None:
        raise NotFoundError(f"Conversation {conversation_id} was not found.")
    return {
        "conversation_id": str(conv.id),
        "state": conv.state.value,
        "summary": conv.summary_json,
    }


@router.get(
    "/{conversation_id}/qualification",
    summary="Get the latest deterministic qualification record for a conversation",
)
def get_conversation_qualification(
    conversation_id: uuid.UUID,
    session: Session = Depends(get_db_session),
) -> dict[str, Any]:
    conv = session.get(Conversation, conversation_id)
    if conv is None:
        raise NotFoundError(f"Conversation {conversation_id} was not found.")
    latest = session.execute(
        select(LeadQualification)
        .where(LeadQualification.conversation_id == conversation_id)
        .order_by(LeadQualification.evaluated_at.desc())
        .limit(1)
    ).scalar_one_or_none()
    if latest is None:
        return {"conversation_id": str(conv.id), "qualification": None}
    return {
        "conversation_id": str(conv.id),
        "qualification": {
            "id": str(latest.id),
            "status": latest.status.value,
            "priority_score": latest.priority_score,
            "reasons": latest.reasons,
            "evaluated_attributes": latest.evaluated_attributes,
            "evaluated_at": latest.evaluated_at.isoformat(),
        },
    }


@router.post(
    "/{conversation_id}/handoff",
    status_code=status.HTTP_201_CREATED,
    summary="Escalate a conversation to human control and pause automated replies",
)
def request_handoff(
    conversation_id: uuid.UUID,
    payload: HandoffRequestCreate,
    session: Session = Depends(get_db_session),
) -> dict[str, Any]:
    conv = session.get(Conversation, conversation_id)
    if conv is None:
        raise NotFoundError(f"Conversation {conversation_id} was not found.")

    result = execute_restricted_tool(
        session,
        tool_name="request_human_handoff",
        arguments={
            "reason": payload.reason,
            "priority": payload.priority.value,
            "summary_snapshot": conv.summary_json,
        },
        authorized_conversation_id=conv.id,
        authorized_lead_id=conv.lead_id,
    )
    conv.state = ConversationState.HANDOFF_REQUESTED
    conv.version += 1
    session.commit()
    return {
        "conversation_id": str(conv.id),
        "human_controlled": True,
        "state": conv.state.value,
        **result,
    }


@router.post(
    "/{conversation_id}/resume",
    summary="Resume automated handling on a human-controlled conversation",
)
def resume_conversation(
    conversation_id: uuid.UUID,
    session: Session = Depends(get_db_session),
) -> dict[str, Any]:
    conv = session.get(Conversation, conversation_id)
    if conv is None:
        raise NotFoundError(f"Conversation {conversation_id} was not found.")

    conv.human_controlled = False
    conv.handoff_status = HandoffStatus.RESOLVED.value
    conv.state = ConversationState.INFORMATION_COLLECTION
    conv.version += 1

    open_handoffs = session.execute(
        select(HumanHandoff).where(
            HumanHandoff.conversation_id == conv.id,
            HumanHandoff.status == HandoffStatus.OPEN,
        )
    ).scalars()
    for handoff in open_handoffs:
        handoff.status = HandoffStatus.RESOLVED

    session.commit()
    return {
        "conversation_id": str(conv.id),
        "human_controlled": False,
        "state": conv.state.value,
    }
