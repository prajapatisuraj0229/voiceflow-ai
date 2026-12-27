"""Lead model."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, CheckConstraint, DateTime, Enum, Index, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin
from app.models.enums import InsuranceCategory, LeadStatus, QualificationStatus

if TYPE_CHECKING:
    from app.models.appointment import Appointment
    from app.models.call import Call
    from app.models.conversation import Conversation
    from app.models.crm_sync_record import CrmSyncRecord


def _pg_enum(enum_cls: type, name: str) -> Enum:
    return Enum(
        enum_cls,
        name=name,
        values_callable=lambda members: [m.value for m in members],
        validate_strings=True,
    )


class Lead(TimestampMixin, Base):
    """Prospective insurance customer lead."""

    __tablename__ = "leads"
    __table_args__ = (
        UniqueConstraint("phone_number", name="uq_leads_phone_number"),
        CheckConstraint(
            r"phone_number ~ '^\+[1-9][0-9]{6,14}$'",
            name="phone_e164_format",
        ),
        CheckConstraint(
            "outreach_consent = false OR consent_recorded_at IS NOT NULL",
            name="consent_timestamp_required",
        ),
        CheckConstraint(
            "opted_out = false OR opted_out_at IS NOT NULL",
            name="opt_out_timestamp_required",
        ),
        Index("ix_leads_lead_status", "lead_status"),
        Index("ix_leads_insurance_category", "insurance_category"),
        Index("ix_leads_created_at", "created_at"),
        Index("ix_leads_email", "email"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    phone_number: Mapped[str] = mapped_column(String(20), nullable=False)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)

    insurance_category: Mapped[InsuranceCategory] = mapped_column(
        _pg_enum(InsuranceCategory, "insurance_category"),
        nullable=False,
    )
    lead_status: Mapped[LeadStatus] = mapped_column(
        _pg_enum(LeadStatus, "lead_status"),
        nullable=False,
        default=LeadStatus.NEW,
        server_default=LeadStatus.NEW.value,
    )
    qualification_status: Mapped[QualificationStatus] = mapped_column(
        _pg_enum(QualificationStatus, "qualification_status"),
        nullable=False,
        default=QualificationStatus.PENDING,
        server_default=QualificationStatus.PENDING.value,
    )

    outreach_consent: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default="false",
    )
    opted_out: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default="false",
    )
    consent_source: Mapped[str | None] = mapped_column(String(100), nullable=True)
    consent_recorded_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    opted_out_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    timezone: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        default="UTC",
        server_default="UTC",
    )

    conversations: Mapped[list[Conversation]] = relationship(
        back_populates="lead",
        passive_deletes=True,
    )
    calls: Mapped[list[Call]] = relationship(
        back_populates="lead",
        passive_deletes=True,
    )
    appointments: Mapped[list[Appointment]] = relationship(
        back_populates="lead",
        passive_deletes=True,
    )
    crm_sync_records: Mapped[list[CrmSyncRecord]] = relationship(
        back_populates="lead",
        passive_deletes=True,
    )

    @property
    def can_receive_outreach(self) -> bool:
        """True only when explicit consent is recorded and lead has not opted out."""
        return self.outreach_consent and not self.opted_out
