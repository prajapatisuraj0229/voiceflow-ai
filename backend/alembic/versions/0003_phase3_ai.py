"""Phase 3 AI conversation memory, qualification, handoff, observability, and voice sessions.

Revision ID: 0003_phase3_ai
Revises: 0002_phase2_telephony
Create Date: 2026-12-27 11:00:00+00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0003_phase3_ai"
down_revision: str | None = "0002_phase2_telephony"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    conversation_state = postgresql.ENUM(
        "new",
        "greeting",
        "intent_identification",
        "information_collection",
        "qualification",
        "callback_consent",
        "callback_preference_collection",
        "handoff_requested",
        "completed",
        "opted_out",
        "failed",
        name="conversation_state",
    )
    lead_qualification_decision = postgresql.ENUM(
        "unqualified",
        "information_required",
        "qualified",
        "callback_requested",
        "human_review_required",
        "closed",
        "opted_out",
        name="lead_qualification_decision",
    )
    handoff_priority = postgresql.ENUM(
        "low",
        "normal",
        "high",
        "urgent",
        name="handoff_priority",
    )
    handoff_status = postgresql.ENUM(
        "open",
        "in_review",
        "resolved",
        "canceled",
        name="handoff_status",
    )

    conversation_state.create(op.get_bind(), checkfirst=True)

    # Extend conversations with state machine and persistent bounded memory columns.
    op.add_column(
        "conversations",
        sa.Column("state", conversation_state, server_default="new", nullable=False),
    )
    op.add_column(
        "conversations",
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
    )
    op.add_column(
        "conversations",
        sa.Column("last_processed_message_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "conversations",
        sa.Column(
            "customer_attributes",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="{}",
            nullable=False,
        ),
    )
    op.add_column("conversations", sa.Column("pending_question", sa.Text(), nullable=True))
    op.add_column(
        "conversations",
        sa.Column("summary_json", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column(
        "conversations",
        sa.Column("human_controlled", sa.Boolean(), server_default="false", nullable=False),
    )
    op.add_column("conversations", sa.Column("handoff_status", sa.String(length=32), nullable=True))
    op.add_column(
        "conversations",
        sa.Column(
            "consecutive_validation_failures",
            sa.Integer(),
            server_default="0",
            nullable=False,
        ),
    )
    op.create_check_constraint("version_positive", "conversations", "version >= 1")
    op.create_index("ix_conversations_state", "conversations", ["state"], unique=False)

    # Create lead_qualifications table
    op.create_table(
        "lead_qualifications",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("lead_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("conversation_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("status", lead_qualification_decision, nullable=False),
        sa.Column("priority_score", sa.Integer(), server_default="0", nullable=False),
        sa.Column(
            "reasons",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="[]",
            nullable=False,
        ),
        sa.Column(
            "evaluated_attributes",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="{}",
            nullable=False,
        ),
        sa.Column(
            "evaluated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["conversations.id"],
            name="fk_lead_qualifications_conversation_id_conversations",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["lead_id"],
            ["leads.id"],
            name="fk_lead_qualifications_lead_id_leads",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_lead_qualifications"),
    )
    op.create_index(
        "ix_lead_qualifications_lead_evaluated",
        "lead_qualifications",
        ["lead_id", "evaluated_at"],
        unique=False,
    )
    op.create_index(
        "ix_lead_qualifications_status",
        "lead_qualifications",
        ["status"],
        unique=False,
    )

    # Create human_handoffs table
    op.create_table(
        "human_handoffs",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("conversation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("lead_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("reason", sa.String(length=200), nullable=False),
        sa.Column("priority", handoff_priority, server_default="normal", nullable=False),
        sa.Column("status", handoff_status, server_default="open", nullable=False),
        sa.Column("summary_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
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
            ["conversation_id"],
            ["conversations.id"],
            name="fk_human_handoffs_conversation_id_conversations",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["lead_id"],
            ["leads.id"],
            name="fk_human_handoffs_lead_id_leads",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_human_handoffs"),
    )
    op.create_index(
        "ix_human_handoffs_conversation_status",
        "human_handoffs",
        ["conversation_id", "status"],
        unique=False,
    )
    op.create_index(
        "ix_human_handoffs_lead_created",
        "human_handoffs",
        ["lead_id", "created_at"],
        unique=False,
    )

    # Create ai_runs observability table
    op.create_table(
        "ai_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("conversation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("source_message_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("request_id", sa.String(length=64), nullable=True),
        sa.Column("provider", sa.String(length=50), nullable=False),
        sa.Column("model", sa.String(length=100), nullable=False),
        sa.Column("operation", sa.String(length=64), server_default="analyze_turn", nullable=False),
        sa.Column("outcome", sa.String(length=64), nullable=False),
        sa.Column("is_simulated", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("latency_ms", sa.Integer(), server_default="0", nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=True),
        sa.Column("output_tokens", sa.Integer(), nullable=True),
        sa.Column("estimated_cost_usd", sa.Float(), nullable=True),
        sa.Column("retry_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("validation_failed", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("fallback_used", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("handoff_triggered", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("error_summary", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["conversations.id"],
            name="fk_ai_runs_conversation_id_conversations",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["source_message_id"],
            ["messages.id"],
            name="fk_ai_runs_source_message_id_messages",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_ai_runs"),
    )
    op.create_index(
        "ix_ai_runs_conversation_created",
        "ai_runs",
        ["conversation_id", "created_at"],
        unique=False,
    )
    op.create_index("ix_ai_runs_outcome", "ai_runs", ["outcome"], unique=False)
    op.create_index("ix_ai_runs_is_simulated", "ai_runs", ["is_simulated"], unique=False)

    # Create voice_agent_sessions table
    op.create_table(
        "voice_agent_sessions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("lead_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("conversation_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("provider", sa.String(length=50), nullable=False),
        sa.Column("external_session_id", sa.String(length=191), nullable=False),
        sa.Column("status", sa.String(length=64), server_default="started", nullable=False),
        sa.Column("assistant_disclosed", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("recording_enabled", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("duration_seconds", sa.Integer(), nullable=True),
        sa.Column("disconnection_reason", sa.String(length=128), nullable=True),
        sa.Column("transcript_summary", sa.Text(), nullable=True),
        sa.Column(
            "extracted_attributes",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="{}",
            nullable=False,
        ),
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
            ["conversation_id"],
            ["conversations.id"],
            name="fk_voice_agent_sessions_conversation_id_conversations",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["lead_id"],
            ["leads.id"],
            name="fk_voice_agent_sessions_lead_id_leads",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_voice_agent_sessions"),
        sa.UniqueConstraint(
            "provider",
            "external_session_id",
            name="uq_voice_sessions_provider_external_id",
        ),
    )
    op.create_index(
        "ix_voice_sessions_lead_created",
        "voice_agent_sessions",
        ["lead_id", "created_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_voice_sessions_lead_created", table_name="voice_agent_sessions")
    op.drop_table("voice_agent_sessions")

    op.drop_index("ix_ai_runs_is_simulated", table_name="ai_runs")
    op.drop_index("ix_ai_runs_outcome", table_name="ai_runs")
    op.drop_index("ix_ai_runs_conversation_created", table_name="ai_runs")
    op.drop_table("ai_runs")

    op.drop_index("ix_human_handoffs_lead_created", table_name="human_handoffs")
    op.drop_index("ix_human_handoffs_conversation_status", table_name="human_handoffs")
    op.drop_table("human_handoffs")

    op.drop_index("ix_lead_qualifications_status", table_name="lead_qualifications")
    op.drop_index("ix_lead_qualifications_lead_evaluated", table_name="lead_qualifications")
    op.drop_table("lead_qualifications")

    op.drop_index("ix_conversations_state", table_name="conversations")
    op.drop_constraint("ck_conversations_version_positive", "conversations")
    op.drop_column("conversations", "consecutive_validation_failures")
    op.drop_column("conversations", "handoff_status")
    op.drop_column("conversations", "human_controlled")
    op.drop_column("conversations", "summary_json")
    op.drop_column("conversations", "pending_question")
    op.drop_column("conversations", "customer_attributes")
    op.drop_column("conversations", "last_processed_message_id")
    op.drop_column("conversations", "version")
    op.drop_column("conversations", "state")

    bind = op.get_bind()
    for enum_name in (
        "handoff_status",
        "handoff_priority",
        "lead_qualification_decision",
        "conversation_state",
    ):
        postgresql.ENUM(name=enum_name).drop(bind, checkfirst=True)
