"""API key authentication dependency for protected endpoints."""

from __future__ import annotations

import hmac

from fastapi import Depends, Security
from fastapi.security import APIKeyHeader

from app.core.config import Settings, get_settings
from app.core.exceptions import AuthenticationError

api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


def require_api_key(
    provided_key: str | None = Security(api_key_header),
    settings: Settings = Depends(get_settings),
) -> None:
    """Validate X-API-Key header when APP_API_KEY is configured.

    In staging and production, Settings validation requires APP_API_KEY to be set.
    In local development/test with APP_API_KEY unset, requests are allowed to keep
    local onboarding lightweight without requiring external secrets.
    """
    configured_secret = settings.app_api_key
    if configured_secret is None:
        if settings.app_env in ("staging", "production"):
            raise AuthenticationError("API authentication is not configured.")
        return

    expected = configured_secret.get_secret_value()
    if not provided_key or not hmac.compare_digest(provided_key, expected):
        raise AuthenticationError("Invalid or missing API key.")
