"""Provider status normalization, monotonic transitions, and event fingerprinting."""

from __future__ import annotations

import hashlib

from app.models.enums import (
    CALL_STATUS_RANK,
    MESSAGE_STATUS_RANK,
    TERMINAL_CALL_STATUSES,
    TERMINAL_MESSAGE_STATUSES,
    CallStatus,
    MessageDeliveryStatus,
)

_CALL_STATUS_MAP: dict[str, CallStatus] = {
    "requested": CallStatus.REQUESTED,
    "queued": CallStatus.QUEUED,
    "initiated": CallStatus.QUEUED,
    "ringing": CallStatus.RINGING,
    "in-progress": CallStatus.IN_PROGRESS,
    "in_progress": CallStatus.IN_PROGRESS,
    "answered": CallStatus.IN_PROGRESS,
    "completed": CallStatus.COMPLETED,
    "busy": CallStatus.BUSY,
    "no-answer": CallStatus.NO_ANSWER,
    "no_answer": CallStatus.NO_ANSWER,
    "failed": CallStatus.FAILED,
    "canceled": CallStatus.CANCELED,
    "cancelled": CallStatus.CANCELED,
    "delivery_unknown": CallStatus.DELIVERY_UNKNOWN,
}

_MESSAGE_STATUS_MAP: dict[str, MessageDeliveryStatus] = {
    "pending": MessageDeliveryStatus.PENDING,
    "accepted": MessageDeliveryStatus.QUEUED,
    "scheduled": MessageDeliveryStatus.QUEUED,
    "queued": MessageDeliveryStatus.QUEUED,
    "sending": MessageDeliveryStatus.SENDING,
    "sent": MessageDeliveryStatus.SENT,
    "delivered": MessageDeliveryStatus.DELIVERED,
    "undelivered": MessageDeliveryStatus.UNDELIVERED,
    "failed": MessageDeliveryStatus.FAILED,
    "received": MessageDeliveryStatus.RECEIVED,
    "delivery_unknown": MessageDeliveryStatus.DELIVERY_UNKNOWN,
}


def normalize_call_status(raw_status: str | None) -> CallStatus:
    if not raw_status:
        return CallStatus.DELIVERY_UNKNOWN
    return _CALL_STATUS_MAP.get(raw_status.strip().lower(), CallStatus.DELIVERY_UNKNOWN)


def normalize_message_status(raw_status: str | None) -> MessageDeliveryStatus:
    if not raw_status:
        return MessageDeliveryStatus.DELIVERY_UNKNOWN
    return _MESSAGE_STATUS_MAP.get(
        raw_status.strip().lower(),
        MessageDeliveryStatus.DELIVERY_UNKNOWN,
    )


def can_transition_call_status(
    current: CallStatus, incoming: CallStatus
) -> tuple[bool, str | None]:
    """Prevent delayed/out-of-order callbacks from regressing terminal or later states."""
    if current == incoming:
        return False, "duplicate_status"
    if current in TERMINAL_CALL_STATUSES:
        return False, "terminal_state_immutable"
    if CALL_STATUS_RANK.get(incoming, 0) < CALL_STATUS_RANK.get(current, 0):
        return False, "out_of_order_regression"
    return True, None


def can_transition_message_status(
    current: MessageDeliveryStatus,
    incoming: MessageDeliveryStatus,
) -> tuple[bool, str | None]:
    if current == incoming:
        return False, "duplicate_status"
    if current in TERMINAL_MESSAGE_STATUSES:
        return False, "terminal_state_immutable"
    if MESSAGE_STATUS_RANK.get(incoming, 0) < MESSAGE_STATUS_RANK.get(current, 0):
        return False, "out_of_order_regression"
    return True, None


def build_status_event_fingerprint(
    *,
    provider: str,
    entity_type: str,
    provider_entity_id: str,
    raw_status: str,
    timestamp: str | None = None,
    duration_seconds: int | None = None,
    error_code: str | None = None,
) -> str:
    """Create a deterministic SHA-256 fingerprint for a distinct status callback."""
    parts = [
        provider.strip().lower(),
        entity_type.strip().lower(),
        provider_entity_id.strip(),
        raw_status.strip().lower(),
        (timestamp or "").strip(),
        "" if duration_seconds is None else str(duration_seconds),
        (error_code or "").strip(),
    ]
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()
