"""Reusable IVR voice workflow and DTMF menu service."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.integrations.telephony.base import TelephonyProvider
from app.integrations.telephony.schemas import ParsedVoiceEvent
from app.models import (
    Call,
    CallbackRequest,
    CallbackRequestStatus,
    CallDirection,
    Conversation,
    ConversationChannel,
    ConversationStatus,
    InsuranceCategory,
    Lead,
    LeadStatus,
)
from app.services.status_normalization import (
    can_transition_call_status,
    normalize_call_status,
)
from app.utils.datetime_utils import utc_now
from app.utils.phone import normalize_phone_number

IVR_GREETING_PROMPT = (
    "Thank you for contacting our insurance assistance service. "
    "This is a demonstration service. "
    "Press 1 for auto insurance, press 2 for home insurance, "
    "press 3 for life insurance, or press 0 to request a callback."
)

IVR_NO_INPUT_MESSAGE = (
    "We did not receive a selection. Please call back when you are ready. Goodbye."
)

MAX_IVR_ATTEMPTS = 2

_MENU_CATEGORY_MAP: dict[str, tuple[InsuranceCategory, str]] = {
    "1": (
        InsuranceCategory.AUTO,
        "Thank you. We have routed your inquiry for auto insurance in this demonstration "
        "service. An agent can follow up once authorized. Goodbye.",
    ),
    "2": (
        InsuranceCategory.HOME,
        "Thank you. We have routed your inquiry for home insurance in this demonstration "
        "service. An agent can follow up once authorized. Goodbye.",
    ),
    "3": (
        InsuranceCategory.LIFE,
        "Thank you. We have routed your inquiry for life insurance in this demonstration "
        "service. An agent can follow up once authorized. Goodbye.",
    ),
}


@dataclass(frozen=True)
class IvrOutcome:
    call: Call
    lead: Lead
    twiml_xml: str
    is_duplicate_call: bool = False
    callback_request: CallbackRequest | None = None
    selected_action: str = "greeting"


class IvrService:
    """Encapsulates inbound call persistence, TwiML greeting, and bounded DTMF menu."""

    def __init__(self, session: Session, provider: TelephonyProvider) -> None:
        self.session = session
        self.provider = provider

    def _get_or_create_lead(self, raw_phone: str) -> Lead:
        phone = normalize_phone_number(raw_phone)
        stmt = (
            pg_insert(Lead)
            .values(
                full_name="Inbound Caller",
                phone_number=phone,
                insurance_category=InsuranceCategory.OTHER,
                lead_status=LeadStatus.NEW,
                outreach_consent=False,
                opted_out=False,
                timezone="UTC",
            )
            .on_conflict_do_nothing(index_elements=["phone_number"])
        )
        self.session.execute(stmt)
        return self.session.execute(select(Lead).where(Lead.phone_number == phone)).scalar_one()

    def _ensure_voice_conversation(self, lead: Lead) -> Conversation:
        existing = self.session.execute(
            select(Conversation).where(
                Conversation.lead_id == lead.id,
                Conversation.channel == ConversationChannel.VOICE,
                Conversation.status == ConversationStatus.ACTIVE,
            )
        ).scalar_one_or_none()
        if existing is not None:
            return existing
        conv = Conversation(
            lead_id=lead.id,
            channel=ConversationChannel.VOICE,
            status=ConversationStatus.ACTIVE,
        )
        self.session.add(conv)
        self.session.flush()
        return conv

    def handle_inbound_call(
        self,
        event: ParsedVoiceEvent,
        *,
        menu_action_url: str,
        is_simulated: bool,
    ) -> IvrOutcome:
        """Persist an inbound call idempotently and return the IVR greeting TwiML."""
        lead = self._get_or_create_lead(event.from_number)
        self._ensure_voice_conversation(lead)
        normalized_status = normalize_call_status(event.raw_status or "ringing")
        now = utc_now()

        # Atomic insert keyed on (provider, provider_call_id) to prevent duplicates.
        insert_stmt = (
            pg_insert(Call)
            .values(
                lead_id=lead.id,
                provider=event.provider,
                provider_call_id=event.call_sid,
                direction=CallDirection.INBOUND,
                status=normalized_status,
                purpose="inbound_ivr",
                is_simulated=is_simulated,
                started_at=now,
                metadata_json={"simulated": is_simulated},
            )
            .on_conflict_do_nothing(constraint="uq_calls_provider_call_id")
            .returning(Call.id)
        )
        inserted_id = self.session.execute(insert_stmt).scalar_one_or_none()
        is_duplicate = inserted_id is None

        call = self.session.execute(
            select(Call).where(
                Call.provider == event.provider,
                Call.provider_call_id == event.call_sid,
            )
        ).scalar_one()

        if is_duplicate:
            can_move, _ = can_transition_call_status(call.status, normalized_status)
            if can_move:
                call.status = normalized_status

        twiml = self.provider.build_ivr_greeting_xml(
            action_url=menu_action_url,
            prompt_text=IVR_GREETING_PROMPT,
            no_input_message=IVR_NO_INPUT_MESSAGE,
            attempt=1,
        )
        self.session.commit()
        self.session.refresh(call)
        return IvrOutcome(
            call=call,
            lead=lead,
            twiml_xml=twiml,
            is_duplicate_call=is_duplicate,
            selected_action="greeting",
        )

    def handle_menu_selection(
        self,
        event: ParsedVoiceEvent,
        *,
        menu_action_url: str,
        attempt: int,
        is_simulated: bool,
    ) -> IvrOutcome:
        """Process DTMF digits (1/2/3/0) with bounded retries and deduplicated callbacks."""
        call = self.session.execute(
            select(Call).where(
                Call.provider == event.provider,
                Call.provider_call_id == event.call_sid,
            )
        ).scalar_one_or_none()

        if call is None:
            lead = self._get_or_create_lead(event.from_number)
            call = Call(
                lead_id=lead.id,
                provider=event.provider,
                provider_call_id=event.call_sid,
                direction=CallDirection.INBOUND,
                status=normalize_call_status(event.raw_status or "in-progress"),
                purpose="inbound_ivr",
                is_simulated=is_simulated,
                started_at=utc_now(),
                metadata_json={"simulated": is_simulated},
            )
            self.session.add(call)
            self.session.flush()
        else:
            lead = self.session.get(Lead, call.lead_id)
            assert lead is not None

        digits = (event.digits or "").strip()
        call.ivr_attempts = max(call.ivr_attempts, attempt)

        if digits in _MENU_CATEGORY_MAP:
            category, message = _MENU_CATEGORY_MAP[digits]
            lead.insurance_category = category
            call.ivr_selection = digits
            call.metadata_json = {
                **(call.metadata_json or {}),
                "ivr_outcome": category.value,
            }
            twiml = self.provider.build_ivr_say_hangup_xml(message=message)
            self.session.commit()
            return IvrOutcome(
                call=call,
                lead=lead,
                twiml_xml=twiml,
                selected_action=f"category:{category.value}",
            )

        if digits == "0":
            call.ivr_selection = "0"
            # Deduplicated per source_call_id so webhook retries do not duplicate callbacks.
            cb_insert = (
                pg_insert(CallbackRequest)
                .values(
                    lead_id=lead.id,
                    source_call_id=call.id,
                    status=CallbackRequestStatus.REQUESTED,
                    reason="ivr_callback_request",
                    notes="Requested via IVR menu option 0 (no appointment confirmed).",
                    is_simulated=is_simulated,
                )
                .on_conflict_do_nothing(constraint="uq_callback_requests_source_call_id")
            )
            self.session.execute(cb_insert)
            cb = self.session.execute(
                select(CallbackRequest).where(CallbackRequest.source_call_id == call.id)
            ).scalar_one()

            call.metadata_json = {
                **(call.metadata_json or {}),
                "ivr_outcome": "callback_requested",
                "callback_request_id": str(cb.id),
            }
            message = (
                "Your callback request has been recorded. This is a demonstration service; "
                "no appointment has been confirmed yet. Thank you and goodbye."
            )
            twiml = self.provider.build_ivr_say_hangup_xml(message=message)
            self.session.commit()
            return IvrOutcome(
                call=call,
                lead=lead,
                twiml_xml=twiml,
                callback_request=cb,
                selected_action="callback_requested",
            )

        # Invalid or missing DTMF selection: bounded retry loop.
        call.ivr_selection = digits or "none"
        if attempt < MAX_IVR_ATTEMPTS:
            retry_prompt = "Sorry, that was not a valid selection. " + IVR_GREETING_PROMPT
            twiml = self.provider.build_ivr_greeting_xml(
                action_url=menu_action_url,
                prompt_text=retry_prompt,
                no_input_message=IVR_NO_INPUT_MESSAGE,
                attempt=attempt + 1,
            )
            action = "invalid_retry"
        else:
            twiml = self.provider.build_ivr_say_hangup_xml(
                message=(
                    "We could not capture a valid selection after multiple attempts. "
                    "Please call back later. Goodbye."
                )
            )
            action = "invalid_max_retries"

        self.session.commit()
        return IvrOutcome(
            call=call,
            lead=lead,
            twiml_xml=twiml,
            selected_action=action,
        )
