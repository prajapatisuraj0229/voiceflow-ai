"""Domain enumerations persisted as native PostgreSQL ENUM types."""

from __future__ import annotations

from enum import StrEnum


class InsuranceCategory(StrEnum):
    AUTO = "auto"
    HOME = "home"
    LIFE = "life"
    HEALTH = "health"
    COMMERCIAL = "commercial"
    UMBRELLA = "umbrella"
    RENTERS = "renters"
    OTHER = "other"


class LeadStatus(StrEnum):
    NEW = "new"
    CONTACTED = "contacted"
    QUALIFIED = "qualified"
    APPOINTMENT_SCHEDULED = "appointment_scheduled"
    CONVERTED = "converted"
    UNQUALIFIED = "unqualified"
    ARCHIVED = "archived"


class QualificationStatus(StrEnum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    QUALIFIED = "qualified"
    DISQUALIFIED = "disqualified"


class ConversationChannel(StrEnum):
    SMS = "sms"
    VOICE = "voice"
    EMAIL = "email"
    WEB_CHAT = "web_chat"


class ConversationStatus(StrEnum):
    ACTIVE = "active"
    WAITING_CUSTOMER = "waiting_customer"
    ESCALATED = "escalated"
    CLOSED = "closed"


class MessageDirection(StrEnum):
    INBOUND = "inbound"
    OUTBOUND = "outbound"


class MessageDeliveryStatus(StrEnum):
    PENDING = "pending"
    QUEUED = "queued"
    SENDING = "sending"
    SENT = "sent"
    DELIVERED = "delivered"
    UNDELIVERED = "undelivered"
    FAILED = "failed"
    RECEIVED = "received"
    DELIVERY_UNKNOWN = "delivery_unknown"


class CallDirection(StrEnum):
    INBOUND = "inbound"
    OUTBOUND = "outbound"


class CallStatus(StrEnum):
    REQUESTED = "requested"
    QUEUED = "queued"
    RINGING = "ringing"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    BUSY = "busy"
    NO_ANSWER = "no_answer"
    FAILED = "failed"
    CANCELED = "canceled"
    DELIVERY_UNKNOWN = "delivery_unknown"


class WebhookProcessingStatus(StrEnum):
    RECEIVED = "received"
    PROCESSING = "processing"
    PROCESSED = "processed"
    FAILED = "failed"
    IGNORED = "ignored"


class OutboxJobStatus(StrEnum):
    PENDING = "pending"
    LEASED = "leased"
    COMPLETED = "completed"
    FAILED = "failed"
    DEAD_LETTER = "dead_letter"


class AppointmentStatus(StrEnum):
    REQUESTED = "requested"
    CONFIRMED = "confirmed"
    COMPLETED = "completed"
    CANCELED = "canceled"
    NO_SHOW = "no_show"


class CrmSyncStatus(StrEnum):
    PENDING = "pending"
    SYNCED = "synced"
    FAILED = "failed"
    CONFLICT = "conflict"


class CallbackRequestStatus(StrEnum):
    REQUESTED = "requested"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    CANCELED = "canceled"


class ConversationState(StrEnum):
    """Deterministic conversation lifecycle states (never changed arbitrarily by LLM)."""

    NEW = "new"
    GREETING = "greeting"
    INTENT_IDENTIFICATION = "intent_identification"
    INFORMATION_COLLECTION = "information_collection"
    QUALIFICATION = "qualification"
    CALLBACK_CONSENT = "callback_consent"
    CALLBACK_PREFERENCE_COLLECTION = "callback_preference_collection"
    HANDOFF_REQUESTED = "handoff_requested"
    COMPLETED = "completed"
    OPTED_OUT = "opted_out"
    FAILED = "failed"


class LeadQualificationDecision(StrEnum):
    """Transparent business-rule-driven operational qualification statuses."""

    UNQUALIFIED = "unqualified"
    INFORMATION_REQUIRED = "information_required"
    QUALIFIED = "qualified"
    CALLBACK_REQUESTED = "callback_requested"
    HUMAN_REVIEW_REQUIRED = "human_review_required"
    CLOSED = "closed"
    OPTED_OUT = "opted_out"


class HandoffStatus(StrEnum):
    OPEN = "open"
    IN_REVIEW = "in_review"
    RESOLVED = "resolved"
    CANCELED = "canceled"


class HandoffPriority(StrEnum):
    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
    URGENT = "urgent"


# Terminal states that delayed / out-of-order callbacks must never overwrite.
TERMINAL_CALL_STATUSES: frozenset[CallStatus] = frozenset(
    {
        CallStatus.COMPLETED,
        CallStatus.BUSY,
        CallStatus.NO_ANSWER,
        CallStatus.FAILED,
        CallStatus.CANCELED,
    }
)

TERMINAL_MESSAGE_STATUSES: frozenset[MessageDeliveryStatus] = frozenset(
    {
        MessageDeliveryStatus.DELIVERED,
        MessageDeliveryStatus.UNDELIVERED,
        MessageDeliveryStatus.FAILED,
        MessageDeliveryStatus.RECEIVED,
    }
)

CALL_STATUS_RANK: dict[CallStatus, int] = {
    CallStatus.REQUESTED: 10,
    CallStatus.QUEUED: 20,
    CallStatus.RINGING: 30,
    CallStatus.IN_PROGRESS: 40,
    CallStatus.DELIVERY_UNKNOWN: 45,
    CallStatus.COMPLETED: 100,
    CallStatus.BUSY: 100,
    CallStatus.NO_ANSWER: 100,
    CallStatus.FAILED: 100,
    CallStatus.CANCELED: 100,
}

MESSAGE_STATUS_RANK: dict[MessageDeliveryStatus, int] = {
    MessageDeliveryStatus.PENDING: 10,
    MessageDeliveryStatus.QUEUED: 20,
    MessageDeliveryStatus.SENDING: 30,
    MessageDeliveryStatus.DELIVERY_UNKNOWN: 35,
    MessageDeliveryStatus.SENT: 40,
    MessageDeliveryStatus.DELIVERED: 100,
    MessageDeliveryStatus.UNDELIVERED: 100,
    MessageDeliveryStatus.FAILED: 100,
    MessageDeliveryStatus.RECEIVED: 100,
}
