"""Message request and response schemas."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import MessageDeliveryStatus, MessageDirection


class OutboundSmsCreate(BaseModel):
    """Request payload to enqueue an authorized outbound SMS."""

    lead_id: uuid.UUID
    body: str = Field(min_length=1, max_length=1600)
    idempotency_key: str | None = Field(default=None, min_length=1, max_length=191)


class MessageRead(BaseModel):
    """Serialized message record."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    conversation_id: uuid.UUID
    direction: MessageDirection
    provider: str
    provider_message_id: str | None
    content: str
    delivery_status: MessageDeliveryStatus
    is_simulated: bool
    response_engine: str | None
    failure_code: str | None
    failure_reason: str | None
    created_at: datetime
    updated_at: datetime


class OutboundSmsResponse(BaseModel):
    message: MessageRead
    job_id: uuid.UUID | None = None
    replayed_from_idempotency: bool = False
