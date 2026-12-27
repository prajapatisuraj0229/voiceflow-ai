"""Provider-agnostic request and response dataclasses for telephony operations."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class OutboundCallRequest:
    to_number: str
    from_number: str
    callback_url: str
    status_callback_url: str
    internal_call_id: str
    purpose: str
    timeout_seconds: int = 30


@dataclass(frozen=True)
class OutboundCallResult:
    provider: str
    provider_call_id: str
    status: str
    is_simulated: bool
    raw_status: str
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class OutboundSmsRequest:
    to_number: str
    body: str
    from_number: str | None = None
    messaging_service_sid: str | None = None
    status_callback_url: str | None = None
    internal_message_id: str | None = None


@dataclass(frozen=True)
class OutboundSmsResult:
    provider: str
    provider_message_id: str
    status: str
    is_simulated: bool
    raw_status: str
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class CallDetails:
    provider: str
    provider_call_id: str
    status: str
    duration_seconds: int | None
    is_simulated: bool


@dataclass(frozen=True)
class MessageDetails:
    provider: str
    provider_message_id: str
    status: str
    error_code: str | None
    error_message: str | None
    is_simulated: bool


@dataclass(frozen=True)
class ParsedVoiceEvent:
    provider: str
    call_sid: str
    from_number: str
    to_number: str
    raw_status: str
    digits: str | None = None
    duration_seconds: int | None = None
    timestamp: str | None = None
    direction: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ParsedSmsEvent:
    provider: str
    message_sid: str
    from_number: str
    to_number: str
    body: str
    raw_status: str | None = None
    error_code: str | None = None
    error_message: str | None = None
    num_media: int = 0
    metadata: dict[str, Any] = field(default_factory=dict)
