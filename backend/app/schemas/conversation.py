"""Conversation response and handoff schemas."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import (
    ConversationChannel,
    ConversationState,
    ConversationStatus,
    HandoffPriority,
)


class ConversationRead(BaseModel):
    """Serialized conversation thread summary."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    lead_id: uuid.UUID
    channel: ConversationChannel
    status: ConversationStatus
    state: ConversationState
    version: int
    human_controlled: bool
    handoff_status: str | None
    pending_question: str | None
    customer_attributes: dict[str, Any]
    summary_json: dict[str, Any] | None
    created_at: datetime
    updated_at: datetime


class HandoffRequestCreate(BaseModel):
    reason: str = Field(min_length=1, max_length=200)
    priority: HandoffPriority = HandoffPriority.NORMAL
    notes: str | None = Field(default=None, max_length=1000)
