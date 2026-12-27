"""Phase 2 telephony, webhooks, idempotency, callback requests, and outbox worker columns.

Revision ID: 0002_phase2_telephony
Revises: 0001_initial_schema
Create Date: 2026-12-27 10:30:00+00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0002_phase2_telephony"
down_revision: str | None = "0001_initial_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Expand enums safely (PostgreSQL allows ADD VALUE IF NOT EXISTS).
    op.execute("ALTER TYPE call_status ADD VALUE IF NOT EXISTS 'requested'")
    op.execute("ALTER TYPE call_status ADD VALUE IF NOT EXISTS 'delivery_unknown'")

    op.execute("ALTER TYPE message_delivery_status ADD VALUE IF NOT EXISTS 'pending'")
    op.execute("ALTER TYPE message_delivery_status ADD VALUE IF NOT EXISTS 'sending'")
    op.execute("ALTER TYPE message_delivery_status ADD VALUE IF NOT EXISTS 'undelivered'")
    op.execute("ALTER TYPE message_delivery_status ADD VALUE IF NOT EXISTS 'delivery_unknown'")

    callback_request_status = postgresql.ENUM(
        "requested",
        "in_progress",
        "completed",
        "canceled",
        name="callback_request_status",
    )

    # Extend calls table
    op.add_column("calls", sa.Column("purpose", sa.String(length=200), nullable=True))
    op.add_column(
        "calls",
        sa.Column("is_simulated", sa.Boolean(), server_default="false", nullable=False),
    )
    op.add_column("calls", sa.Column("ivr_selection", sa.String(length=16), nullable=True))
    op.add_column(
        "calls",
        sa.Column("ivr_attempts", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column("calls", sa.Column("failure_code", sa.String(length=64), nullable=True))
    op.add_column("calls", sa.Column("failure_reason", sa.Text(), nullable=True))
    op.add_column(
        "calls",
        sa.Column(
            "metadata_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="{}",
            nullable=False,
        ),
    )
    op.create_check_constraint("ivr_attempts_non_negative", "calls", "ivr_attempts >= 0")
    op.create_index("ix_calls_is_simulated", "calls", ["is_simulated"], unique=False)

    # Extend messages table
    op.add_column(
        "messages",
        sa.Column("is_simulated", sa.Boolean(), server_default="false", nullable=False),
    )
    op.add_column("messages", sa.Column("response_engine", sa.String(length=64), nullable=True))
    op.add_column("messages", sa.Column("failure_code", sa.String(length=64), nullable=True))
    op.add_column("messages", sa.Column("failure_reason", sa.Text(), nullable=True))
    op.add_column(
        "messages",
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.create_index("ix_messages_is_simulated", "messages", ["is_simulated"], unique=False)

    # Extend webhook_events table
    op.add_column(
        "webhook_events",
        sa.Column("duplicate_count", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column(
        "webhook_events",
        sa.Column("last_duplicate_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "webhook_events",
        sa.Column("is_simulated", sa.Boolean(), server_default="false", nullable=False),
    )
    op.add_column("webhook_events", sa.Column("signature_valid", sa.Boolean(), nullable=True))
    op.create_check_constraint(
        "duplicate_count_non_negative",
        "webhook_events",
        "duplicate_count >= 0",
    )
    op.create_index(
        "ix_webhook_events_duplicate_count",
        "webhook_events",
        ["duplicate_count"],
        unique=False,
    )

    # Extend outbox_jobs table
    op.add_column(
        "outbox_jobs",
        sa.Column(
            "payload",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="{}",
            nullable=False,
        ),
    )
    op.add_column("outbox_jobs", sa.Column("locked_by", sa.String(length=128), nullable=True))
    op.add_column(
        "outbox_jobs",
        sa.Column("locked_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "outbox_jobs",
        sa.Column("lock_token", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "outbox_jobs",
        sa.Column("is_simulated", sa.Boolean(), server_default="false", nullable=False),
    )

    # Create callback_requests table
    op.create_table(
        "callback_requests",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("lead_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("source_call_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "status",
            callback_request_status,
            server_default="requested",
            nullable=False,
        ),
        sa.Column(
            "reason",
            sa.String(length=200),
            server_default="ivr_callback_request",
            nullable=False,
        ),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("is_simulated", sa.Boolean(), server_default="false", nullable=False),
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
            name="fk_callback_requests_lead_id_leads",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["source_call_id"],
            ["calls.id"],
            name="fk_callback_requests_source_call_id_calls",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_callback_requests"),
        sa.UniqueConstraint("source_call_id", name="uq_callback_requests_source_call_id"),
    )
    op.create_index(
        "ix_callback_requests_lead_created",
        "callback_requests",
        ["lead_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_callback_requests_status",
        "callback_requests",
        ["status"],
        unique=False,
    )

    # Create idempotency_records table
    op.create_table(
        "idempotency_records",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("scope", sa.String(length=64), nullable=False),
        sa.Column("caller_id", sa.String(length=128), nullable=False),
        sa.Column("idempotency_key", sa.String(length=191), nullable=False),
        sa.Column("request_hash", sa.String(length=64), nullable=False),
        sa.Column("resource_type", sa.String(length=64), nullable=False),
        sa.Column("resource_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "response_snapshot",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="{}",
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name="pk_idempotency_records"),
        sa.UniqueConstraint(
            "scope",
            "caller_id",
            "idempotency_key",
            name="uq_idempotency_scope_caller_key",
        ),
    )
    op.create_index(
        "ix_idempotency_records_created_at",
        "idempotency_records",
        ["created_at"],
        unique=False,
    )

    # Create communication_preference_audits table
    op.create_table(
        "communication_preference_audits",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("lead_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("previous_consent", sa.Boolean(), nullable=False),
        sa.Column("new_consent", sa.Boolean(), nullable=False),
        sa.Column("previous_opted_out", sa.Boolean(), nullable=False),
        sa.Column("new_opted_out", sa.Boolean(), nullable=False),
        sa.Column("source", sa.String(length=100), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["lead_id"],
            ["leads.id"],
            name="fk_communication_preference_audits_lead_id_leads",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_communication_preference_audits"),
    )
    op.create_index(
        "ix_comm_pref_audits_lead_created",
        "communication_preference_audits",
        ["lead_id", "created_at"],
        unique=False,
    )

    # Create provider_status_events table
    op.create_table(
        "provider_status_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("provider", sa.String(length=50), nullable=False),
        sa.Column("entity_type", sa.String(length=32), nullable=False),
        sa.Column("provider_entity_id", sa.String(length=128), nullable=False),
        sa.Column("event_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("raw_status", sa.String(length=64), nullable=False),
        sa.Column("normalized_status", sa.String(length=64), nullable=False),
        sa.Column("applied", sa.Boolean(), nullable=False),
        sa.Column("ignored_reason", sa.String(length=128), nullable=True),
        sa.Column("duration_seconds", sa.Integer(), nullable=True),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("is_simulated", sa.Boolean(), server_default="false", nullable=False),
        sa.Column(
            "sanitized_metadata",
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
        sa.PrimaryKeyConstraint("id", name="pk_provider_status_events"),
        sa.UniqueConstraint(
            "provider",
            "entity_type",
            "event_fingerprint",
            name="uq_provider_status_events_fingerprint",
        ),
    )
    op.create_index(
        "ix_provider_status_events_entity",
        "provider_status_events",
        ["entity_type", "provider_entity_id", "received_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_provider_status_events_entity", table_name="provider_status_events")
    op.drop_table("provider_status_events")

    op.drop_index("ix_comm_pref_audits_lead_created", table_name="communication_preference_audits")
    op.drop_table("communication_preference_audits")

    op.drop_index("ix_idempotency_records_created_at", table_name="idempotency_records")
    op.drop_table("idempotency_records")

    op.drop_index("ix_callback_requests_status", table_name="callback_requests")
    op.drop_index("ix_callback_requests_lead_created", table_name="callback_requests")
    op.drop_table("callback_requests")

    op.drop_column("outbox_jobs", "is_simulated")
    op.drop_column("outbox_jobs", "lock_token")
    op.drop_column("outbox_jobs", "locked_at")
    op.drop_column("outbox_jobs", "locked_by")
    op.drop_column("outbox_jobs", "payload")

    op.drop_index("ix_webhook_events_duplicate_count", table_name="webhook_events")
    op.drop_constraint("ck_webhook_events_duplicate_count_non_negative", "webhook_events")
    op.drop_column("webhook_events", "signature_valid")
    op.drop_column("webhook_events", "is_simulated")
    op.drop_column("webhook_events", "last_duplicate_at")
    op.drop_column("webhook_events", "duplicate_count")

    op.drop_index("ix_messages_is_simulated", table_name="messages")
    op.drop_column("messages", "updated_at")
    op.drop_column("messages", "failure_reason")
    op.drop_column("messages", "failure_code")
    op.drop_column("messages", "response_engine")
    op.drop_column("messages", "is_simulated")

    op.drop_index("ix_calls_is_simulated", table_name="calls")
    op.drop_constraint("ck_calls_ivr_attempts_non_negative", "calls")
    op.drop_column("calls", "metadata_json")
    op.drop_column("calls", "failure_reason")
    op.drop_column("calls", "failure_code")
    op.drop_column("calls", "ivr_attempts")
    op.drop_column("calls", "ivr_selection")
    op.drop_column("calls", "is_simulated")
    op.drop_column("calls", "purpose")

    postgresql.ENUM(name="callback_request_status").drop(op.get_bind(), checkfirst=True)
