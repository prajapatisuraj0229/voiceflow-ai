"""Demo simulation request schemas (strictly separated from live Twilio webhooks)."""

from __future__ import annotations

from pydantic import BaseModel, Field


class DemoInboundSmsRequest(BaseModel):
    from_number: str = Field(default="+14155550191", min_length=7, max_length=32)
    to_number: str = Field(default="+15005550006", min_length=7, max_length=32)
    message_sid: str = Field(min_length=4, max_length=128)
    body: str = Field(min_length=1, max_length=1600)


class DemoInboundCallRequest(BaseModel):
    from_number: str = Field(default="+14155550191", min_length=7, max_length=32)
    to_number: str = Field(default="+15005550006", min_length=7, max_length=32)
    call_sid: str = Field(min_length=4, max_length=128)
    call_status: str = Field(default="ringing", max_length=32)
    digits: str | None = Field(default=None, max_length=8)
    attempt: int = Field(default=1, ge=1, le=5)


class DemoCallStatusRequest(BaseModel):
    call_sid: str = Field(min_length=4, max_length=128)
    call_status: str = Field(min_length=2, max_length=32)
    duration_seconds: int | None = Field(default=None, ge=0)
    timestamp: str | None = Field(default=None, max_length=64)


class DemoMessageStatusRequest(BaseModel):
    message_sid: str = Field(min_length=4, max_length=128)
    message_status: str = Field(min_length=2, max_length=32)
    error_code: str | None = Field(default=None, max_length=64)
    error_message: str | None = Field(default=None, max_length=500)
