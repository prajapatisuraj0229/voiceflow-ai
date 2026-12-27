"""Official Twilio Python SDK provider adapter (LIVE MODE ONLY).

Never silently falls back to simulated success on errors or missing credentials.
"""

from __future__ import annotations

from collections.abc import Mapping

from twilio.base.exceptions import TwilioException, TwilioRestException
from twilio.http.http_client import TwilioHttpClient
from twilio.rest import Client

from app.integrations.telephony.base import TelephonyProvider
from app.integrations.telephony.exceptions import (
    AmbiguousProviderOutcomeError,
    PermanentProviderError,
    RetryableProviderError,
)
from app.integrations.telephony.mock_provider import (
    build_twiml_empty_sms_ack,
    build_twiml_gather,
    build_twiml_say_hangup,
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

# Retryable HTTP statuses from Twilio REST API (rate-limits and transient server errors).
_RETRYABLE_HTTP_STATUSES = frozenset({429, 502, 503})


def _map_twilio_error(exc: Exception, *, is_write: bool) -> Exception:
    if isinstance(exc, TwilioRestException):
        code = str(exc.code) if exc.code is not None else str(exc.status)
        msg = f"Twilio API error ({exc.status}): code={code}"
        if exc.status in _RETRYABLE_HTTP_STATUSES:
            return RetryableProviderError(msg, provider="twilio", code=code)
        if exc.status == 504 and is_write:
            return AmbiguousProviderOutcomeError(msg, provider="twilio", code=code)
        return PermanentProviderError(msg, provider="twilio", code=code)

    if isinstance(exc, (TimeoutError, ConnectionError)) and is_write:
        return AmbiguousProviderOutcomeError(
            "Twilio request timed out or lost connection; outcome is unknown.",
            provider="twilio",
            code="NETWORK_TIMEOUT",
        )

    if isinstance(exc, TwilioException):
        if is_write:
            return AmbiguousProviderOutcomeError(
                "Twilio SDK exception during outbound request; reconcile before retrying.",
                provider="twilio",
                code="TWILIO_SDK_ERROR",
            )
        return RetryableProviderError(
            "Twilio SDK exception during read request.",
            provider="twilio",
            code="TWILIO_SDK_ERROR",
        )

    return AmbiguousProviderOutcomeError(
        f"Unexpected error calling Twilio: {type(exc).__name__}",
        provider="twilio",
        code="UNEXPECTED_ERROR",
    )


class TwilioTelephonyProvider(TelephonyProvider):
    """Live Twilio adapter using the official `twilio` Python SDK."""

    provider_name = "twilio"
    is_simulated = False

    def __init__(
        self,
        *,
        account_sid: str,
        auth_token: str,
        default_from_number: str | None = None,
        messaging_service_sid: str | None = None,
        timeout_seconds: int = 15,
    ) -> None:
        if not account_sid or not auth_token:
            raise PermanentProviderError(
                "Twilio account SID and auth token are required for live mode.",
                provider=self.provider_name,
                code="MISSING_CREDENTIALS",
            )
        http_client = TwilioHttpClient(timeout=timeout_seconds)
        self._client = Client(account_sid, auth_token, http_client=http_client)
        self._default_from_number = default_from_number
        self._messaging_service_sid = messaging_service_sid

    def initiate_call(self, request: OutboundCallRequest) -> OutboundCallResult:
        try:
            call = self._client.calls.create(
                to=request.to_number,
                from_=request.from_number or self._default_from_number,
                url=request.callback_url,
                status_callback=request.status_callback_url,
                status_callback_event=["initiated", "ringing", "answered", "completed"],
                status_callback_method="POST",
                timeout=request.timeout_seconds,
            )
        except Exception as exc:
            raise _map_twilio_error(exc, is_write=True) from exc

        raw_status = str(call.status or "queued").lower()
        return OutboundCallResult(
            provider=self.provider_name,
            provider_call_id=str(call.sid),
            status=raw_status,
            is_simulated=False,
            raw_status=raw_status,
            metadata={"simulated": False},
        )

    def send_sms(self, request: OutboundSmsRequest) -> OutboundSmsResult:
        kwargs: dict[str, object] = {
            "to": request.to_number,
            "body": request.body,
        }
        messaging_sid = request.messaging_service_sid or self._messaging_service_sid
        if messaging_sid:
            kwargs["messaging_service_sid"] = messaging_sid
        elif request.from_number or self._default_from_number:
            kwargs["from_"] = request.from_number or self._default_from_number
        else:
            raise PermanentProviderError(
                "Either TWILIO_PHONE_NUMBER or TWILIO_MESSAGING_SERVICE_SID is required.",
                provider=self.provider_name,
                code="MISSING_SENDER",
            )
        if request.status_callback_url:
            kwargs["status_callback"] = request.status_callback_url

        try:
            message = self._client.messages.create(**kwargs)
        except Exception as exc:
            raise _map_twilio_error(exc, is_write=True) from exc

        raw_status = str(message.status or "queued").lower()
        return OutboundSmsResult(
            provider=self.provider_name,
            provider_message_id=str(message.sid),
            status=raw_status,
            is_simulated=False,
            raw_status=raw_status,
            metadata={"simulated": False},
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
            metadata={"simulated": False},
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
            metadata={"simulated": False},
        )

    def fetch_call(self, provider_call_id: str) -> CallDetails | None:
        try:
            call = self._client.calls(provider_call_id).fetch()
        except Exception as exc:
            raise _map_twilio_error(exc, is_write=False) from exc
        duration = int(call.duration) if call.duration is not None else None
        return CallDetails(
            provider=self.provider_name,
            provider_call_id=str(call.sid),
            status=str(call.status or "delivery_unknown").lower(),
            duration_seconds=duration,
            is_simulated=False,
        )

    def fetch_message(self, provider_message_id: str) -> MessageDetails | None:
        try:
            msg = self._client.messages(provider_message_id).fetch()
        except Exception as exc:
            raise _map_twilio_error(exc, is_write=False) from exc
        return MessageDetails(
            provider=self.provider_name,
            provider_message_id=str(msg.sid),
            status=str(msg.status or "delivery_unknown").lower(),
            error_code=str(msg.error_code) if msg.error_code is not None else None,
            error_message=str(msg.error_message) if msg.error_message else None,
            is_simulated=False,
        )
