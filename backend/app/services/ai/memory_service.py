"""Bounded PostgreSQL-backed conversation memory with strict cross-customer isolation."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Conversation, Lead, Message

MAX_RECENT_MESSAGES = 12


def merge_customer_attributes(
    *,
    existing: dict[str, Any],
    extracted: dict[str, Any],
    corrections: list[tuple[str, str]],
) -> dict[str, Any]:
    """Merge validated attributes and apply explicit customer corrections cleanly."""
    merged = dict(existing or {})
    allowed_fields = {
        "insurance_category",
        "policy_requirement",
        "timeframe",
        "callback_preference",
        "callback_requested",
        "vehicle_count",
        "property_type",
    }
    for key, value in extracted.items():
        if key not in allowed_fields or value is None:
            continue
        merged[key] = value

    # Explicit corrections always override prior values.
    for field_name, new_value in corrections:
        if field_name in allowed_fields:
            merged[field_name] = new_value

    return merged


def build_bounded_context(
    session: Session,
    *,
    conversation: Conversation,
    lead: Lead,
    max_messages: int = MAX_RECENT_MESSAGES,
    max_context_chars: int = 10_000,
) -> tuple[dict[str, Any], list[dict[str, str]]]:
    """Load ONLY this conversation's bounded history and verified cross-channel lead info."""
    stmt = (
        select(Message)
        .where(Message.conversation_id == conversation.id)
        .order_by(Message.created_at.desc(), Message.id.desc())
        .limit(max_messages)
    )
    rows = list(session.execute(stmt).scalars().all())
    rows.reverse()

    # Cross-channel continuity: seed category from verified Lead if unset in this thread.
    attrs = dict(conversation.customer_attributes or {})
    if not attrs.get("insurance_category") and lead.insurance_category.value != "other":
        attrs["insurance_category"] = lead.insurance_category.value

    context_snapshot: dict[str, Any] = {
        "conversation_id": str(conversation.id),
        "state": conversation.state.value,
        "version": conversation.version,
        "channel": conversation.channel.value,
        "opted_out": lead.opted_out,
        "outreach_consent": lead.outreach_consent,
        "pending_question": conversation.pending_question,
        "attributes": attrs,
        "summary": conversation.summary_json,
    }

    recent_messages: list[dict[str, str]] = []
    total_chars = 0
    for msg in reversed(rows):
        entry = {
            "id": str(msg.id),
            "role": "customer" if msg.direction.value == "inbound" else "assistant",
            "content": msg.content[:1000],
        }
        entry_len = len(entry["content"])
        if total_chars + entry_len > max_context_chars and recent_messages:
            break
        recent_messages.append(entry)
        total_chars += entry_len
    recent_messages.reverse()
    return context_snapshot, recent_messages


def is_stale_conversation_version(
    session: Session,
    *,
    conversation_id: uuid.UUID,
    expected_version: int,
) -> bool:
    current_version = session.execute(
        select(Conversation.version).where(Conversation.id == conversation_id)
    ).scalar_one_or_none()
    return current_version is None or current_version != expected_version
