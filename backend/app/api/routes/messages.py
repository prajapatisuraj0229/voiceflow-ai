"""SMS messaging endpoints (send via durable outbox, list, and conversation thread)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.dependencies import get_caller_id, get_db_session, get_telephony_provider
from app.core.config import Settings, get_settings
from app.core.exceptions import NotFoundError
from app.integrations.telephony.base import TelephonyProvider
from app.models import Conversation, Message
from app.models.enums import MessageDeliveryStatus, MessageDirection
from app.schemas.common import PageMeta, PaginatedResponse
from app.schemas.message import MessageRead, OutboundSmsCreate, OutboundSmsResponse
from app.services.telephony_service import TelephonyService

router = APIRouter(tags=["messages"])


@router.post(
    "/messages/send",
    response_model=OutboundSmsResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Queue an authorized outbound SMS via the durable outbox",
)
def send_message(
    payload: OutboundSmsCreate,
    session: Session = Depends(get_db_session),
    provider: TelephonyProvider = Depends(get_telephony_provider),
    settings: Settings = Depends(get_settings),
    caller_id: str = Depends(get_caller_id),
) -> OutboundSmsResponse:
    service = TelephonyService(session, provider, settings)
    result = service.queue_outbound_sms(
        lead_id=payload.lead_id,
        body=payload.body,
        caller_id=caller_id,
        idempotency_key=payload.idempotency_key,
    )
    return OutboundSmsResponse(
        message=MessageRead.model_validate(result.message),
        job_id=result.job_id,
        replayed_from_idempotency=result.replayed_from_idempotency,
    )


@router.get(
    "/messages",
    response_model=PaginatedResponse[MessageRead],
    summary="List messages chronologically",
)
def list_messages(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    direction: MessageDirection | None = Query(default=None),
    delivery_status: MessageDeliveryStatus | None = Query(default=None),
    session: Session = Depends(get_db_session),
) -> PaginatedResponse[MessageRead]:
    filters = []
    if direction is not None:
        filters.append(Message.direction == direction)
    if delivery_status is not None:
        filters.append(Message.delivery_status == delivery_status)

    count_stmt = select(func.count(Message.id))
    items_stmt = select(Message).order_by(Message.created_at.asc(), Message.id.asc())
    if filters:
        count_stmt = count_stmt.where(*filters)
        items_stmt = items_stmt.where(*filters)

    total = session.execute(count_stmt).scalar_one()
    items = list(session.execute(items_stmt.limit(limit).offset(offset)).scalars().all())
    return PaginatedResponse(
        items=[MessageRead.model_validate(item) for item in items],
        meta=PageMeta(
            total=total,
            limit=limit,
            offset=offset,
            has_more=(offset + len(items)) < total,
        ),
    )


@router.get(
    "/conversations/{conversation_id}/messages",
    response_model=PaginatedResponse[MessageRead],
    summary="List messages in a conversation chronologically",
)
def list_conversation_messages(
    conversation_id: uuid.UUID,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    session: Session = Depends(get_db_session),
) -> PaginatedResponse[MessageRead]:
    if session.get(Conversation, conversation_id) is None:
        raise NotFoundError(f"Conversation {conversation_id} was not found.")

    count_stmt = select(func.count(Message.id)).where(Message.conversation_id == conversation_id)
    items_stmt = (
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.created_at.asc(), Message.id.asc())
        .limit(limit)
        .offset(offset)
    )
    total = session.execute(count_stmt).scalar_one()
    items = list(session.execute(items_stmt).scalars().all())
    return PaginatedResponse(
        items=[MessageRead.model_validate(item) for item in items],
        meta=PageMeta(
            total=total,
            limit=limit,
            offset=offset,
            has_more=(offset + len(items)) < total,
        ),
    )
