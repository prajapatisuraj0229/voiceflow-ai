"""Initial normalized VoiceFlow AI schema.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-27 10:00:00+00:00

Note on legacy Prisma migration (`20260707173033_init`):
This migration assumes a clean VoiceFlow AI PostgreSQL database. Do NOT run
destructively against an existing database containing the legacy Prisma `calls`
table; follow the non-destructive migration guidance in docs/architecture.md.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0001_initial_schema"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    insurance_category = postgresql.ENUM(
        "auto",
        "home",
        "life",
        "health",
        "commercial",
        "umbrella",
        "renters",
        "other",
        name="insurance_category",
    )
    lead_status = postgresql.ENUM(
        "new",
        "contacted",
        "qualified",
        "appointment_scheduled",
        "converted",
        "unqualified",
        "archived",
        name="lead_status",
    )
    qualification_status = postgresql.ENUM(
        "pending",
        "in_progress",
        "qualified",
        "disqualified",
        name="qualification_status",
    )
    conversation_channel = postgresql.ENUM(
        "sms",
        "voice",
        "email",
        "web_chat",
        name="conversation_channel",
    )
    conversation_status = postgresql.ENUM(
        "active",
        "waiting_customer",
        "escalated",
        "closed",
        name="conversation_status",
    )
    message_direction = postgresql.ENUM(
        "inbound",
        "outbound",
        name="message_direction",
    )
    message_delivery_status = postgresql.ENUM(
        "queued",
        "sent",
        "delivered",
        "failed",
        "received",
        name="message_delivery_status",
    )
    call_direction = postgresql.ENUM(
        "inbound",
        "outbound",
        name="call_direction",
    )
    call_status = postgresql.ENUM(
        "queued",
        "ringing",
        "in_progress",
        "completed",
        "busy",
        "no_answer",
        "failed",
        "canceled",
        name="call_status",
    )
    webhook_processing_status = postgresql.ENUM(
        "received",
        "processing",
        "processed",
        "failed",
        "ignored",
        name="webhook_processing_status",
    )
    outbox_job_status = postgresql.ENUM(
        "pending",
        "leased",
        "completed",
        "failed",
        "dead_letter",
        name="outbox_job_status",
    )
    appointment_status = postgresql.ENUM(
        "requested",
        "confirmed",
        "completed",
        "canceled",
        "no_show",
        name="appointment_status",
    )
    crm_sync_status = postgresql.ENUM(
        "pending",
        "synced",
        "failed",
        "conflict",
        name="crm_sync_status",
    )

    op.create_table(
        "leads",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("full_name", sa.String(length=200), nullable=False),
        sa.Column("phone_number", sa.String(length=20), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=True),
        sa.Column("insurance_category", insurance_category, nullable=False),
        sa.Column("lead_status", lead_status, server_default="new", nullable=False),
        sa.Column(
            "qualification_status",
            qualification_status,
            server_default="pending",
            nullable=False,
        ),
        sa.Column("outreach_consent", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("opted_out", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("consent_source", sa.String(length=100), nullable=True),
        sa.Column("consent_recorded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("opted_out_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("timezone", sa.String(length=64), server_default="UTC", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            r"phone_number ~ '^\+[1-9][0-9]{6,14}$'",
            name="phone_e164_format",
        ),
        sa.CheckConstraint(
            "outreach_consent = false OR consent_recorded_at IS NOT NULL",
            name="consent_timestamp_required",
        ),
        sa.CheckConstraint(
            "opted_out = false OR opted_out_at IS NOT NULL",
            name="opt_out_timestamp_required",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_leads"),
        sa.UniqueConstraint("phone_number", name="uq_leads_phone_number"),
    )
    op.create_index("ix_leads_created_at", "leads", ["created_at"], unique=False)
    op.create_index("ix_leads_email", "leads", ["email"], unique=False)
    op.create_index("ix_leads_insurance_category", "leads", ["insurance_category"], unique=False)
    op.create_index("ix_leads_lead_status", "leads", ["lead_status"], unique=False)

    op.create_table(
        "webhook_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("provider", sa.String(length=50), nullable=False),
        sa.Column("event_type", sa.String(length=100), nullable=False),
        sa.Column("external_event_id", sa.String(length=191), nullable=False),
        sa.Column(
            "processing_status",
            webhook_processing_status,
            server_default="received",
            nullable=False,
        ),
        sa.Column("attempt_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column(
            "sanitized_payload",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="{}",
            nullable=False,
        ),
        sa.Column(
            "received_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "attempt_count >= 0",
            name="attempt_count_non_negative",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_webhook_events"),
        sa.UniqueConstraint(
            "provider",
            "external_event_id",
            name="uq_webhook_events_provider_event_id",
        ),
    )
    op.create_index("ix_webhook_events_event_type", "webhook_events", ["event_type"], unique=False)
    op.create_index(
        "ix_webhook_events_status_received",
        "webhook_events",
        ["processing_status", "received_at"],
        unique=False,
    )

    op.create_table(
        "appointments",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("lead_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("scheduled_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("timezone", sa.String(length=64), nullable=False),
        sa.Column("status", appointment_status, server_default="requested", nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["lead_id"], ["leads.id"], name="fk_appointments_lead_id_leads", ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_appointments"),
    )
    op.create_index(
        "ix_appointments_lead_scheduled",
        "appointments",
        ["lead_id", "scheduled_at"],
        unique=False,
    )
    op.create_index("ix_appointments_status", "appointments", ["status"], unique=False)

    op.create_table(
        "calls",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("lead_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("provider", sa.String(length=50), server_default="twilio", nullable=False),
        sa.Column("provider_call_id", sa.String(length=128), nullable=True),
        sa.Column("direction", call_direction, nullable=False),
        sa.Column("status", call_status, server_default="queued", nullable=False),
        sa.Column("duration_seconds", sa.Integer(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "duration_seconds IS NULL OR duration_seconds >= 0",
            name="duration_non_negative",
        ),
        sa.CheckConstraint(
            "completed_at IS NULL OR started_at IS NULL OR completed_at >= started_at",
            name="completed_after_started",
        ),
        sa.ForeignKeyConstraint(
            ["lead_id"], ["leads.id"], name="fk_calls_lead_id_leads", ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_calls"),
        sa.UniqueConstraint("provider", "provider_call_id", name="uq_calls_provider_call_id"),
    )
    op.create_index("ix_calls_lead_created", "calls", ["lead_id", "created_at"], unique=False)
    op.create_index("ix_calls_status", "calls", ["status"], unique=False)

    op.create_table(
        "conversations",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("lead_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("channel", conversation_channel, nullable=False),
        sa.Column("status", conversation_status, server_default="active", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["lead_id"],
            ["leads.id"],
            name="fk_conversations_lead_id_leads",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_conversations"),
    )
    op.create_index(
        "ix_conversations_lead_created",
        "conversations",
        ["lead_id", "created_at"],
        unique=False,
    )
    op.create_index("ix_conversations_status", "conversations", ["status"], unique=False)

    op.create_table(
        "crm_sync_records",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("lead_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("provider", sa.String(length=50), nullable=False),
        sa.Column("external_record_id", sa.String(length=191), nullable=True),
        sa.Column("sync_status", crm_sync_status, server_default="pending", nullable=False),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["lead_id"],
            ["leads.id"],
            name="fk_crm_sync_records_lead_id_leads",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_crm_sync_records"),
        sa.UniqueConstraint("lead_id", "provider", name="uq_crm_sync_lead_provider"),
        sa.UniqueConstraint(
            "provider",
            "external_record_id",
            name="uq_crm_sync_provider_external_id",
        ),
    )
    op.create_index(
        "ix_crm_sync_records_sync_status", "crm_sync_records", ["sync_status"], unique=False
    )

    op.create_table(
        "outbox_jobs",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("source_event_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("job_type", sa.String(length=100), nullable=False),
        sa.Column("deduplication_key", sa.String(length=255), nullable=False),
        sa.Column("status", outbox_job_status, server_default="pending", nullable=False),
        sa.Column("attempt_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("max_attempts", sa.Integer(), server_default="5", nullable=False),
        sa.Column(
            "next_attempt_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("attempt_count >= 0", name="attempt_count_non_negative"),
        sa.CheckConstraint("max_attempts >= 1", name="max_attempts_positive"),
        sa.ForeignKeyConstraint(
            ["source_event_id"],
            ["webhook_events.id"],
            name="fk_outbox_jobs_source_event_id_webhook_events",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_outbox_jobs"),
        sa.UniqueConstraint("deduplication_key", name="uq_outbox_jobs_deduplication_key"),
    )
    op.create_index(
        "ix_outbox_jobs_lease_expires_at", "outbox_jobs", ["lease_expires_at"], unique=False
    )
    op.create_index(
        "ix_outbox_jobs_source_event_id", "outbox_jobs", ["source_event_id"], unique=False
    )
    op.create_index(
        "ix_outbox_jobs_status_next_attempt",
        "outbox_jobs",
        ["status", "next_attempt_at"],
        unique=False,
    )

    op.create_table(
        "messages",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("conversation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("direction", message_direction, nullable=False),
        sa.Column("provider", sa.String(length=50), nullable=False),
        sa.Column("provider_message_id", sa.String(length=128), nullable=True),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column(
            "delivery_status",
            message_delivery_status,
            server_default="queued",
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["conversations.id"],
            name="fk_messages_conversation_id_conversations",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_messages"),
        sa.UniqueConstraint(
            "provider",
            "provider_message_id",
            name="uq_messages_provider_message_id",
        ),
    )
    op.create_index(
        "ix_messages_conversation_created",
        "messages",
        ["conversation_id", "created_at"],
        unique=False,
    )
    op.create_index("ix_messages_delivery_status", "messages", ["delivery_status"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_messages_delivery_status", table_name="messages")
    op.drop_index("ix_messages_conversation_created", table_name="messages")
    op.drop_table("messages")

    op.drop_index("ix_outbox_jobs_status_next_attempt", table_name="outbox_jobs")
    op.drop_index("ix_outbox_jobs_source_event_id", table_name="outbox_jobs")
    op.drop_index("ix_outbox_jobs_lease_expires_at", table_name="outbox_jobs")
    op.drop_table("outbox_jobs")

    op.drop_index("ix_crm_sync_records_sync_status", table_name="crm_sync_records")
    op.drop_table("crm_sync_records")

    op.drop_index("ix_conversations_status", table_name="conversations")
    op.drop_index("ix_conversations_lead_created", table_name="conversations")
    op.drop_table("conversations")

    op.drop_index("ix_calls_status", table_name="calls")
    op.drop_index("ix_calls_lead_created", table_name="calls")
    op.drop_table("calls")

    op.drop_index("ix_appointments_status", table_name="appointments")
    op.drop_index("ix_appointments_lead_scheduled", table_name="appointments")
    op.drop_table("appointments")

    op.drop_index("ix_webhook_events_status_received", table_name="webhook_events")
    op.drop_index("ix_webhook_events_event_type", table_name="webhook_events")
    op.drop_table("webhook_events")

    op.drop_index("ix_leads_lead_status", table_name="leads")
    op.drop_index("ix_leads_insurance_category", table_name="leads")
    op.drop_index("ix_leads_email", table_name="leads")
    op.drop_index("ix_leads_created_at", table_name="leads")
    op.drop_table("leads")

    bind = op.get_bind()
    for enum_name in (
        "crm_sync_status",
        "appointment_status",
        "outbox_job_status",
        "webhook_processing_status",
        "call_status",
        "call_direction",
        "message_delivery_status",
        "message_direction",
        "conversation_status",
        "conversation_channel",
        "qualification_status",
        "lead_status",
        "insurance_category",
    ):
        postgresql.ENUM(name=enum_name).drop(bind, checkfirst=True)
