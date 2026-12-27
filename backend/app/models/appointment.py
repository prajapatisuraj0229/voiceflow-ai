"""Appointment model (extended with resource, end time, agency TZ, external calendar ID)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, DateTime, Enum, ForeignKey, Index, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin
from app.models.enums import AppointmentStatus

if TYPE_CHECKING:
    from app.models.lead import Lead


def _pg_enum(enum_cls: type, name: str) -> Enum:
    return Enum(
        enum_cls,
        name=name,
        values_callable=lambda members: [m.value for m in members],
        validate_strings=True,
    )


class Appointment(TimestampMixin, Base):
    """Scheduled insurance consultation stored in UTC with customer & agency timezones."""

    __tablename__ = "appointments"
    __table_args__ = (
        CheckConstraint("end_at IS NULL OR end_at > scheduled_at", name="end_after_start"),
        Index("ix_appointments_lead_scheduled", "lead_id", "scheduled_at"),
        Index("ix_appointments_resource_scheduled", "resource_id", "scheduled_at"),
        Index("ix_appointments_status", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    lead_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("leads.id", ondelete="RESTRICT"),
        nullable=False,
    )
    callback_request_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("callback_requests.id", ondelete="SET NULL"),
        nullable=True,
    )
    resource_id: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        default="default-agent",
        server_default="default-agent",
    )
    scheduled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    end_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    timezone: Mapped[str] = mapped_column(String(64), nullable=False)
    agency_timezone: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        default="America/New_York",
        server_default="America/New_York",
    )
    external_calendar_id: Mapped[str | None] = mapped_column(String(191), nullable=True)
    status: Mapped[AppointmentStatus] = mapped_column(
        _pg_enum(AppointmentStatus, "appointment_status"),
        nullable=False,
        default=AppointmentStatus.REQUESTED,
        server_default=AppointmentStatus.REQUESTED.value,
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    lead: Mapped[Lead] = relationship(back_populates="appointments")
