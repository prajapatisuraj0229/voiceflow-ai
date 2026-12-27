"""Call request and response schemas."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import CallDirection, CallStatus


class OutboundCallCreate(BaseModel):
    """Request payload to initiate an authorized outbound call."""

    lead_id: uuid.UUID
    purpose: str = Field(min_length=1, max_length=200)
    idempotency_key: str | None = Field(default=None, min_length=1, max_length=191)


class CallRead(BaseModel):
    """Serialized voice call record."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    lead_id: uuid.UUID
    provider: str
    provider_call_id: str | None
    direction: CallDirection
    status: CallStatus
    purpose: str | None
    is_simulated: bool
    duration_seconds: int | None
    started_at: datetime | None
    completed_at: datetime | None
    ivr_selection: str | None
    ivr_attempts: int
    failure_code: str | None
    failure_reason: str | None
    created_at: datetime
    updated_at: datetime


class OutboundCallResponse(BaseModel):
    call: CallRead
    replayed_from_idempotency: bool = False
