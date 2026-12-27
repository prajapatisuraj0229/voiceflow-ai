"""Telephony provider factory selecting LIVE (Twilio) or DEMO (mock) explicitly."""

from __future__ import annotations

from app.core.config import Settings
from app.integrations.telephony.base import TelephonyProvider
from app.integrations.telephony.exceptions import PermanentProviderError
from app.integrations.telephony.mock_provider import MockTelephonyProvider
from app.integrations.telephony.twilio_provider import TwilioTelephonyProvider


def build_telephony_provider(settings: Settings) -> TelephonyProvider:
    """Instantiate the configured telephony provider with no silent fallback."""
    if settings.demo_mode or settings.telephony_provider == "mock":
        return MockTelephonyProvider()

    if settings.telephony_provider == "twilio":
        auth_token = (
            settings.twilio_auth_token.get_secret_value()
            if settings.twilio_auth_token is not None
            else ""
        )
        return TwilioTelephonyProvider(
            account_sid=settings.twilio_account_sid or "",
            auth_token=auth_token,
            default_from_number=settings.twilio_phone_number,
            messaging_service_sid=settings.twilio_messaging_service_sid,
        )

    raise PermanentProviderError(
        f"Unsupported TELEPHONY_PROVIDER: {settings.telephony_provider!r}",
        provider=settings.telephony_provider,
        code="UNSUPPORTED_PROVIDER",
    )
