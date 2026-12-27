"""Callback request model created from IVR option 0."""

from __future__ import annotations

import uuid

from sqlalchemy import Boolean, Enum, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin
from app.models.enums import CallbackRequestStatus


def _pg_enum(enum_cls: type, name: str) -> Enum:
    return Enum(
        enum_cls,
        name=name,
        values_callable=lambda members: [m.value for m in members],
        validate_strings=True,
    )


class CallbackRequest(TimestampMixin, Base):
    """Callback request persisted when a caller presses 0 in the IVR menu.

    One callback request per source call is enforced via UNIQUE(source_call_id)
    so webhook retries cannot create duplicate callback requests.
    """

    __tablename__ = "callback_requests"
    __table_args__ = (
        UniqueConstraint("source_call_id", name="uq_callback_requests_source_call_id"),
        Index("ix_callback_requests_lead_created", "lead_id", "created_at"),
        Index("ix_callback_requests_status", "status"),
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
    source_call_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("calls.id", ondelete="SET NULL"),
        nullable=True,
    )
    status: Mapped[CallbackRequestStatus] = mapped_column(
        _pg_enum(CallbackRequestStatus, "callback_request_status"),
        nullable=False,
        default=CallbackRequestStatus.REQUESTED,
        server_default=CallbackRequestStatus.REQUESTED.value,
    )
    reason: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
        default="ivr_callback_request",
        server_default="ivr_callback_request",
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_simulated: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default="false",
    )
