"""SQLAlchemy ORM model registry — import all models so Alembic discovers metadata."""

from app.models.ai_run import AiRun
from app.models.appointment import Appointment
from app.models.call import Call
from app.models.callback_request import CallbackRequest
from app.models.communication_preference_audit import CommunicationPreferenceAudit
from app.models.conversation import Conversation
from app.models.crm_sync_record import CrmSyncRecord
from app.models.enums import (
    AppointmentStatus,
    CallbackRequestStatus,
    CallDirection,
    CallStatus,
    ConversationChannel,
    ConversationState,
    ConversationStatus,
    CrmSyncStatus,
    HandoffPriority,
    HandoffStatus,
    InsuranceCategory,
    LeadQualificationDecision,
    LeadStatus,
    MessageDeliveryStatus,
    MessageDirection,
    OutboxJobStatus,
    QualificationStatus,
    WebhookProcessingStatus,
)
from app.models.follow_up import (
    FollowUpEnrollment,
    FollowUpJob,
    FollowUpSequence,
    FollowUpSequenceStep,
)
from app.models.human_handoff import HumanHandoff
from app.models.idempotency_record import IdempotencyRecord
from app.models.lead import Lead
from app.models.lead_activity_event import LeadActivityEvent
from app.models.lead_qualification import LeadQualification
from app.models.message import Message
from app.models.outbox_job import OutboxJob
from app.models.provider_status_event import ProviderStatusEvent
from app.models.voice_agent_session import VoiceAgentSession
from app.models.webhook_event import WebhookEvent

__all__ = [
    "AiRun",
    "Appointment",
    "AppointmentStatus",
    "Call",
    "CallDirection",
    "CallStatus",
    "CallbackRequest",
    "CallbackRequestStatus",
    "CommunicationPreferenceAudit",
    "Conversation",
    "ConversationChannel",
    "ConversationState",
    "ConversationStatus",
    "CrmSyncRecord",
    "CrmSyncStatus",
    "FollowUpEnrollment",
    "FollowUpJob",
    "FollowUpSequence",
    "FollowUpSequenceStep",
    "HandoffPriority",
    "HandoffStatus",
    "HumanHandoff",
    "IdempotencyRecord",
    "InsuranceCategory",
    "Lead",
    "LeadActivityEvent",
    "LeadQualification",
    "LeadQualificationDecision",
    "LeadStatus",
    "Message",
    "MessageDeliveryStatus",
    "MessageDirection",
    "OutboxJob",
    "OutboxJobStatus",
    "ProviderStatusEvent",
    "QualificationStatus",
    "VoiceAgentSession",
    "WebhookEvent",
    "WebhookProcessingStatus",
]
