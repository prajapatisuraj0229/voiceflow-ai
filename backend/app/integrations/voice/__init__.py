"""Real-time AI voice-agent integration package (selected provider: Retell AI).

Twilio IVR remains the deterministic fallback. `VOICE_PROVIDER=mock` and
`VOICE_AGENT_ENABLED=false` are the defaults so no paid calls occur without setup.
"""

from __future__ import annotations

import hashlib
import hmac
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class VoiceSessionEvent:
    provider: str
    external_session_id: str
    event_type: str  # "call_started" | "call_ended" | "call_analyzed" | "tool_call"
    from_number: str | None = None
    to_number: str | None = None
    duration_seconds: int | None = None
    disconnection_reason: str | None = None
    transcript_summary: str | None = None
    extracted_attributes: dict[str, Any] = field(default_factory=dict)
    is_simulated: bool = False


class VoiceAgentProvider(ABC):
    provider_name: str
    is_simulated: bool

    @abstractmethod
    def verify_webhook_signature(
        self,
        *,
        raw_body: bytes,
        signature: str | None,
    ) -> bool: ...

    @abstractmethod
    def parse_event(self, payload: dict[str, Any]) -> VoiceSessionEvent: ...


class MockVoiceAgentProvider(VoiceAgentProvider):
    """Offline simulated voice-agent event parser."""

    provider_name = "mock"
    is_simulated = True

    def verify_webhook_signature(self, *, raw_body: bytes, signature: str | None) -> bool:
        _ = (raw_body, signature)
        return True

    def parse_event(self, payload: dict[str, Any]) -> VoiceSessionEvent:
        call = payload.get("call") or payload
        return VoiceSessionEvent(
            provider="mock",
            external_session_id=str(call.get("call_id", "mock-voice-001")),
            event_type=str(payload.get("event", "call_ended")),
            from_number=call.get("from_number"),
            to_number=call.get("to_number"),
            duration_seconds=call.get("duration_seconds"),
            disconnection_reason=call.get("disconnection_reason"),
            transcript_summary=call.get("transcript_summary"),
            extracted_attributes=dict(call.get("extracted_attributes") or {}),
            is_simulated=True,
        )


class RetellVoiceAgentProvider(VoiceAgentProvider):
    """Retell AI webhook verifier and event normalizer (LIVE VOICE MODE).

    Verifies Retell `X-Retell-Signature` HMAC-SHA256 using `RETELL_API_KEY`.
    Does not fabricate live connections or enable unnecessary call recording.
    """

    provider_name = "retell"
    is_simulated = False

    def __init__(self, *, api_key: str, agent_id: str) -> None:
        if not api_key or not agent_id:
            raise ValueError("RETELL_API_KEY and RETELL_AGENT_ID are required for Retell mode.")
        self._api_key = api_key
        self.agent_id = agent_id

    def verify_webhook_signature(self, *, raw_body: bytes, signature: str | None) -> bool:
        if not signature:
            return False
        expected = hmac.new(
            self._api_key.encode("utf-8"),
            raw_body,
            hashlib.sha256,
        ).hexdigest()
        return hmac.compare_digest(expected, signature.strip())

    def parse_event(self, payload: dict[str, Any]) -> VoiceSessionEvent:
        call = payload.get("call") or {}
        analysis = call.get("call_analysis") or {}
        return VoiceSessionEvent(
            provider="retell",
            external_session_id=str(call.get("call_id", "")),
            event_type=str(payload.get("event", "unknown")),
            from_number=call.get("from_number"),
            to_number=call.get("to_number"),
            duration_seconds=(
                int(call["duration_ms"] / 1000) if call.get("duration_ms") is not None else None
            ),
            disconnection_reason=call.get("disconnection_reason"),
            transcript_summary=analysis.get("call_summary"),
            extracted_attributes=dict(analysis.get("custom_analysis_data") or {}),
            is_simulated=False,
        )
