"""Conversation model extended with persistent state-machine & memory columns."""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING, Any

from sqlalchemy import Boolean, CheckConstraint, Enum, ForeignKey, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin
from app.models.enums import ConversationChannel, ConversationState, ConversationStatus

if TYPE_CHECKING:
    from app.models.lead import Lead
    from app.models.message import Message


def _pg_enum(enum_cls: type, name: str) -> Enum:
    return Enum(
        enum_cls,
        name=name,
        values_callable=lambda members: [m.value for m in members],
        validate_strings=True,
    )


class Conversation(TimestampMixin, Base):
    """Multi-turn customer engagement thread bound to a lead and channel."""

    __tablename__ = "conversations"
    __table_args__ = (
        CheckConstraint("version >= 1", name="version_positive"),
        Index("ix_conversations_lead_created", "lead_id", "created_at"),
        Index("ix_conversations_status", "status"),
        Index("ix_conversations_state", "state"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    lead_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("leads.id", ondelete="RESTRICT"),
        nullable=False,
    )
    channel: Mapped[ConversationChannel] = mapped_column(
        _pg_enum(ConversationChannel, "conversation_channel"),
        nullable=False,
    )
    status: Mapped[ConversationStatus] = mapped_column(
        _pg_enum(ConversationStatus, "conversation_status"),
        nullable=False,
        default=ConversationStatus.ACTIVE,
        server_default=ConversationStatus.ACTIVE.value,
    )
    # Phase 3 persistent state & bounded memory columns
    state: Mapped[ConversationState] = mapped_column(
        _pg_enum(ConversationState, "conversation_state"),
        nullable=False,
        default=ConversationState.NEW,
        server_default=ConversationState.NEW.value,
    )
    version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default="1",
    )
    last_processed_message_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        nullable=True,
    )
    customer_attributes: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default="{}",
    )
    pending_question: Mapped[str | None] = mapped_column(Text, nullable=True)
    summary_json: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    human_controlled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default="false",
    )
    handoff_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    consecutive_validation_failures: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
    )

    lead: Mapped[Lead] = relationship(back_populates="conversations")
    messages: Mapped[list[Message]] = relationship(
        back_populates="conversation",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
