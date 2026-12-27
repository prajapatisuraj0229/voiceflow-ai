"""Abstract telephony provider contract and TwiML generation helpers."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Mapping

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


class TelephonyProvider(ABC):
    """Provider-agnostic interface isolating domain services from SDK specifics."""

    provider_name: str
    is_simulated: bool

    @abstractmethod
    def initiate_call(self, request: OutboundCallRequest) -> OutboundCallResult:
        """Initiate an authorized outbound voice call."""

    @abstractmethod
    def send_sms(self, request: OutboundSmsRequest) -> OutboundSmsResult:
        """Send an authorized outbound SMS message."""

    @abstractmethod
    def build_ivr_greeting_xml(
        self,
        *,
        action_url: str,
        prompt_text: str,
        no_input_message: str,
        attempt: int = 1,
    ) -> str:
        """Build TwiML XML for an IVR greeting with bounded DTMF gathering."""

    @abstractmethod
    def build_ivr_say_hangup_xml(self, *, message: str) -> str:
        """Build TwiML XML that speaks a final message and hangs up."""

    @abstractmethod
    def build_empty_sms_ack_xml(self) -> str:
        """Build an empty TwiML MessagingResponse acknowledging an inbound SMS."""

    @abstractmethod
    def parse_voice_event(self, form_data: Mapping[str, str]) -> ParsedVoiceEvent:
        """Normalize incoming voice webhook form parameters."""

    @abstractmethod
    def parse_sms_event(self, form_data: Mapping[str, str]) -> ParsedSmsEvent:
        """Normalize incoming SMS webhook form parameters."""

    @abstractmethod
    def fetch_call(self, provider_call_id: str) -> CallDetails | None:
        """Fetch call status for reconciliation when supported."""

    @abstractmethod
    def fetch_message(self, provider_message_id: str) -> MessageDetails | None:
        """Fetch message delivery status for reconciliation when supported."""
