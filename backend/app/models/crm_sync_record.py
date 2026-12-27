"""CRM synchronization tracking model (extended for Phase 4 versioning & recovery)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin
from app.models.enums import CrmSyncStatus

if TYPE_CHECKING:
    from app.models.lead import Lead


def _pg_enum(enum_cls: type, name: str) -> Enum:
    return Enum(
        enum_cls,
        name=name,
        values_callable=lambda members: [m.value for m in members],
        validate_strings=True,
    )


class CrmSyncRecord(TimestampMixin, Base):
    """Links an internal lead to its external CRM record and sync state."""

    __tablename__ = "crm_sync_records"
    __table_args__ = (
        UniqueConstraint("lead_id", "provider", name="uq_crm_sync_lead_provider"),
        UniqueConstraint(
            "provider",
            "external_record_id",
            name="uq_crm_sync_provider_external_id",
        ),
        Index("ix_crm_sync_records_sync_status", "sync_status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    lead_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("leads.id", ondelete="RESTRICT"),
        nullable=False,
    )
    provider: Mapped[str] = mapped_column(String(50), nullable=False)
    external_record_id: Mapped[str | None] = mapped_column(String(191), nullable=True)
    sync_status: Mapped[CrmSyncStatus] = mapped_column(
        _pg_enum(CrmSyncStatus, "crm_sync_status"),
        nullable=False,
        default=CrmSyncStatus.PENDING,
        server_default=CrmSyncStatus.PENDING.value,
    )
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Phase 4 versioning, retry, and recovery metadata
    last_payload_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    last_synced_version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
    )
    attempt_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
    )
    next_retry_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_simulated: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default="false",
    )

    lead: Mapped[Lead] = relationship(back_populates="crm_sync_records")
