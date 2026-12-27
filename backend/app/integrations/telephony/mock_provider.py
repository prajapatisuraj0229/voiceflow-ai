"""Deterministic simulated telephony provider for DEMO MODE.

Never contacts Twilio or sends real calls/SMS. All generated identifiers are
prefixed with `MOCK` and marked `is_simulated=True`.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping

from twilio.twiml.messaging_response import MessagingResponse
from twilio.twiml.voice_response import Gather, VoiceResponse

from app.integrations.telephony.base import TelephonyProvider
from app.integrations.telephony.exceptions import (
    AmbiguousProviderOutcomeError,
    PermanentProviderError,
    RetryableProviderError,
)
from app.integrations.telephony.schemas import (
    CallDetails,
    MessageDetails,
    OutboundCallRequest,
    OutboundCallResult,
    OutboundSmsRequest,
    OutboundSmsResult,
    ParsedSmsEvent,
    ParsedVoiceEvent,
)


def _deterministic_id(prefix: str, seed: str) -> str:
    digest = hashlib.sha256(seed.encode("utf-8")).hexdigest()[:28].upper()
    return f"{prefix}{digest}"


def build_twiml_gather(
    *,
    action_url: str,
    prompt_text: str,
    no_input_message: str,
    attempt: int = 1,
) -> str:
    """Build valid TwiML VoiceResponse with DTMF Gather using the official Twilio SDK."""
    response = VoiceResponse()
    sep = "&" if "?" in action_url else "?"
    gather_action = f"{action_url}{sep}attempt={attempt}"
    gather = Gather(
        num_digits=1,
        action=gather_action,
        method="POST",
        timeout=6,
        input="dtmf",
    )
    gather.say(prompt_text, voice="alice")
    response.append(gather)
    response.say(no_input_message, voice="alice")
    response.hangup()
    return str(response)


def build_twiml_say_hangup(*, message: str) -> str:
    response = VoiceResponse()
    response.say(message, voice="alice")
    response.hangup()
    return str(response)


def build_twiml_empty_sms_ack() -> str:
    return str(MessagingResponse())


class MockTelephonyProvider(TelephonyProvider):
    """Offline deterministic provider used when DEMO_MODE=true or provider=mock."""

    provider_name = "mock"
    is_simulated = True

    def __init__(self) -> None:
        self._failure_mode: str | None = None

    def set_failure_mode(self, mode: str | None) -> None:
        """Test helper to simulate provider errors ('permanent', 'retryable', 'ambiguous')."""
        self._failure_mode = mode

    def _maybe_raise_simulated_error(self) -> None:
        if self._failure_mode == "permanent":
            raise PermanentProviderError(
                "Simulated permanent provider rejection.",
                provider=self.provider_name,
                code="MOCK_21211",
            )
        if self._failure_mode == "retryable":
            raise RetryableProviderError(
                "Simulated transient provider error.",
                provider=self.provider_name,
                code="MOCK_503",
            )
        if self._failure_mode == "ambiguous":
            raise AmbiguousProviderOutcomeError(
                "Simulated timeout after request transmission.",
                provider=self.provider_name,
                code="MOCK_TIMEOUT",
            )

    def initiate_call(self, request: OutboundCallRequest) -> OutboundCallResult:
        self._maybe_raise_simulated_error()
        sid = _deterministic_id("MOCKCA", f"{request.internal_call_id}:{request.to_number}")
        return OutboundCallResult(
            provider=self.provider_name,
            provider_call_id=sid,
            status="queued",
            is_simulated=True,
            raw_status="queued",
            metadata={"simulated": True, "purpose": request.purpose},
        )

    def send_sms(self, request: OutboundSmsRequest) -> OutboundSmsResult:
        self._maybe_raise_simulated_error()
        seed = request.internal_message_id or f"{request.to_number}:{request.body}"
        sid = _deterministic_id("MOCKSM", seed)
        return OutboundSmsResult(
            provider=self.provider_name,
            provider_message_id=sid,
            status="queued",
            is_simulated=True,
            raw_status="queued",
            metadata={"simulated": True},
        )

    def build_ivr_greeting_xml(
        self,
        *,
        action_url: str,
        prompt_text: str,
        no_input_message: str,
        attempt: int = 1,
    ) -> str:
        return build_twiml_gather(
            action_url=action_url,
            prompt_text=prompt_text,
            no_input_message=no_input_message,
            attempt=attempt,
        )

    def build_ivr_say_hangup_xml(self, *, message: str) -> str:
        return build_twiml_say_hangup(message=message)

    def build_empty_sms_ack_xml(self) -> str:
        return build_twiml_empty_sms_ack()

    def parse_voice_event(self, form_data: Mapping[str, str]) -> ParsedVoiceEvent:
        duration_raw = form_data.get("CallDuration")
        duration = int(duration_raw) if duration_raw and duration_raw.isdigit() else None
        return ParsedVoiceEvent(
            provider=self.provider_name,
            call_sid=form_data.get("CallSid", "").strip(),
            from_number=form_data.get("From", "").strip(),
            to_number=form_data.get("To", "").strip(),
            raw_status=form_data.get("CallStatus", "").strip().lower(),
            digits=form_data.get("Digits"),
            duration_seconds=duration,
            timestamp=form_data.get("Timestamp"),
            direction=form_data.get("Direction"),
            metadata={"simulated": True},
        )

    def parse_sms_event(self, form_data: Mapping[str, str]) -> ParsedSmsEvent:
        num_media_raw = form_data.get("NumMedia", "0")
        num_media = int(num_media_raw) if num_media_raw.isdigit() else 0
        return ParsedSmsEvent(
            provider=self.provider_name,
            message_sid=form_data.get("MessageSid", "").strip(),
            from_number=form_data.get("From", "").strip(),
            to_number=form_data.get("To", "").strip(),
            body=form_data.get("Body", ""),
            raw_status=(form_data.get("MessageStatus") or form_data.get("SmsStatus") or None),
            error_code=form_data.get("ErrorCode"),
            error_message=form_data.get("ErrorMessage"),
            num_media=num_media,
            metadata={"simulated": True},
        )

    def fetch_call(self, provider_call_id: str) -> CallDetails | None:
        if not provider_call_id.startswith("MOCKCA"):
            return None
        return CallDetails(
            provider=self.provider_name,
            provider_call_id=provider_call_id,
            status="delivery_unknown",
            duration_seconds=None,
            is_simulated=True,
        )

    def fetch_message(self, provider_message_id: str) -> MessageDetails | None:
        if not provider_message_id.startswith("MOCKSM"):
            return None
        return MessageDetails(
            provider=self.provider_name,
            provider_message_id=provider_message_id,
            status="delivery_unknown",
            error_code=None,
            error_message=None,
            is_simulated=True,
        )
