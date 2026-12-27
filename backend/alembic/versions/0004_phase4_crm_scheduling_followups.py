"""Phase 4 CRM sync versioning, appointments, follow-up engine, handoff tasks, activity log.

Revision ID: 0004_phase4_crm_followups
Revises: 0003_phase3_ai
Create Date: 2026-12-27 11:30:00+00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0004_phase4_crm_followups"
down_revision: str | None = "0003_phase3_ai"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Extend crm_sync_records
    op.add_column("crm_sync_records", sa.Column("last_payload_hash", sa.String(64), nullable=True))
    op.add_column(
        "crm_sync_records",
        sa.Column("last_synced_version", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column(
        "crm_sync_records",
        sa.Column("attempt_count", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column(
        "crm_sync_records",
        sa.Column("next_retry_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column("crm_sync_records", sa.Column("last_error", sa.Text(), nullable=True))
    op.add_column(
        "crm_sync_records",
        sa.Column("is_simulated", sa.Boolean(), server_default="false", nullable=False),
    )

    # Extend appointments
    op.add_column(
        "appointments",
        sa.Column("callback_request_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_appointments_callback_request_id_callback_requests",
        "appointments",
        "callback_requests",
        ["callback_request_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.add_column(
        "appointments",
        sa.Column("resource_id", sa.String(100), server_default="default-agent", nullable=False),
    )
    op.add_column(
        "appointments",
        sa.Column("end_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "appointments",
        sa.Column(
            "agency_timezone",
            sa.String(64),
            server_default="America/New_York",
            nullable=False,
        ),
    )
    op.add_column(
        "appointments",
        sa.Column("external_calendar_id", sa.String(191), nullable=True),
    )
    op.create_check_constraint(
        "end_after_start",
        "appointments",
        "end_at IS NULL OR end_at > scheduled_at",
    )
    op.create_index(
        "ix_appointments_resource_scheduled",
        "appointments",
        ["resource_id", "scheduled_at"],
        unique=False,
    )

    # Extend human_handoffs
    op.add_column(
        "human_handoffs",
        sa.Column(
            "task_category",
            sa.String(64),
            server_default="general_review",
            nullable=False,
        ),
    )
    op.add_column("human_handoffs", sa.Column("assigned_to", sa.String(128), nullable=True))
    op.add_column(
        "human_handoffs",
        sa.Column("acknowledged_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "human_handoffs",
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column("human_handoffs", sa.Column("resolution_notes", sa.Text(), nullable=True))

    # Create follow-up tables
    op.create_table(
        "follow_up_sequences",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("trigger_condition", sa.String(100), nullable=False),
        sa.Column("enabled", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("max_duration_days", sa.Integer(), server_default="14", nullable=False),
        sa.Column("max_steps", sa.Integer(), server_default="3", nullable=False),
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
        sa.PrimaryKeyConstraint("id", name="pk_follow_up_sequences"),
        sa.UniqueConstraint("name", name="uq_follow_up_sequences_name"),
    )

    op.create_table(
        "follow_up_sequence_steps",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("sequence_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("step_order", sa.Integer(), nullable=False),
        sa.Column("delay_minutes", sa.Integer(), server_default="1440", nullable=False),
        sa.Column("channel", sa.String(32), server_default="sms", nullable=False),
        sa.Column("message_template", sa.Text(), nullable=False),
        sa.Column("requires_consent", sa.Boolean(), server_default="true", nullable=False),
        sa.CheckConstraint("delay_minutes >= 0", name="delay_non_negative"),
        sa.ForeignKeyConstraint(
            ["sequence_id"],
            ["follow_up_sequences.id"],
            name="fk_follow_up_sequence_steps_sequence_id_follow_up_sequences",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_follow_up_sequence_steps"),
        sa.UniqueConstraint("sequence_id", "step_order", name="uq_followup_step_order"),
    )

    op.create_table(
        "follow_up_enrollments",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("lead_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("sequence_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("current_step", sa.Integer(), server_default="0", nullable=False),
        sa.Column("execution_version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("status", sa.String(32), server_default="active", nullable=False),
        sa.Column("next_execution_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancellation_reason", sa.String(200), nullable=True),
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
            name="fk_follow_up_enrollments_lead_id_leads",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["sequence_id"],
            ["follow_up_sequences.id"],
            name="fk_follow_up_enrollments_sequence_id_follow_up_sequences",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_follow_up_enrollments"),
        sa.UniqueConstraint("lead_id", "sequence_id", name="uq_followup_lead_sequence"),
    )
    op.create_index(
        "ix_followup_enrollments_status_next",
        "follow_up_enrollments",
        ["status", "next_execution_at"],
        unique=False,
    )

    op.create_table(
        "follow_up_jobs",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("enrollment_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("sequence_step_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("execution_version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("status", sa.String(32), server_default="scheduled", nullable=False),
        sa.Column("scheduled_for", sa.DateTime(timezone=True), nullable=False),
        sa.Column("outbound_message_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("skip_or_cancel_reason", sa.String(200), nullable=True),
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
            ["enrollment_id"],
            ["follow_up_enrollments.id"],
            name="fk_follow_up_jobs_enrollment_id_follow_up_enrollments",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["sequence_step_id"],
            ["follow_up_sequence_steps.id"],
            name="fk_follow_up_jobs_sequence_step_id_follow_up_sequence_steps",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_follow_up_jobs"),
        sa.UniqueConstraint(
            "enrollment_id",
            "sequence_step_id",
            "execution_version",
            name="uq_followup_job_logical_op",
        ),
    )
    op.create_index(
        "ix_followup_jobs_status_scheduled",
        "follow_up_jobs",
        ["status", "scheduled_for"],
        unique=False,
    )

    # Create lead_activity_events table
    op.create_table(
        "lead_activity_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("lead_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("event_type", sa.String(64), nullable=False),
        sa.Column("source", sa.String(64), nullable=False),
        sa.Column("operation_id", sa.String(191), nullable=True),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column(
            "sanitized_metadata",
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
        sa.ForeignKeyConstraint(
            ["lead_id"],
            ["leads.id"],
            name="fk_lead_activity_events_lead_id_leads",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_lead_activity_events"),
    )
    op.create_index(
        "ix_lead_activity_lead_created",
        "lead_activity_events",
        ["lead_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_lead_activity_event_type",
        "lead_activity_events",
        ["event_type"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_lead_activity_event_type", table_name="lead_activity_events")
    op.drop_index("ix_lead_activity_lead_created", table_name="lead_activity_events")
    op.drop_table("lead_activity_events")

    op.drop_index("ix_followup_jobs_status_scheduled", table_name="follow_up_jobs")
    op.drop_table("follow_up_jobs")

    op.drop_index("ix_followup_enrollments_status_next", table_name="follow_up_enrollments")
    op.drop_table("follow_up_enrollments")

    op.drop_table("follow_up_sequence_steps")
    op.drop_table("follow_up_sequences")

    op.drop_column("human_handoffs", "resolution_notes")
    op.drop_column("human_handoffs", "completed_at")
    op.drop_column("human_handoffs", "acknowledged_at")
    op.drop_column("human_handoffs", "assigned_to")
    op.drop_column("human_handoffs", "task_category")

    op.drop_index("ix_appointments_resource_scheduled", table_name="appointments")
    op.drop_constraint("ck_appointments_end_after_start", "appointments")
    op.drop_column("appointments", "external_calendar_id")
    op.drop_column("appointments", "agency_timezone")
    op.drop_column("appointments", "end_at")
    op.drop_column("appointments", "resource_id")
    op.drop_constraint(
        "fk_appointments_callback_request_id_callback_requests",
        "appointments",
        type_="foreignkey",
    )
    op.drop_column("appointments", "callback_request_id")

    op.drop_column("crm_sync_records", "is_simulated")
    op.drop_column("crm_sync_records", "last_error")
    op.drop_column("crm_sync_records", "next_retry_at")
    op.drop_column("crm_sync_records", "attempt_count")
    op.drop_column("crm_sync_records", "last_synced_version")
    op.drop_column("crm_sync_records", "last_payload_hash")
