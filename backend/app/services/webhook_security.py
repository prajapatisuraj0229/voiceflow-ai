"""Twilio webhook signature validation with safe forwarded-header handling."""

from __future__ import annotations

from collections.abc import Mapping
from urllib.parse import urlsplit

from fastapi import Request
from twilio.request_validator import RequestValidator

from app.core.config import Settings
from app.core.exceptions import AuthenticationError
from app.core.logging import get_logger

logger = get_logger(__name__)


def resolve_webhook_url(request: Request, settings: Settings) -> str:
    """Resolve the canonical external webhook URL for Twilio signature validation.

    Priority:
    1. Configured `PUBLIC_WEBHOOK_BASE_URL` (recommended in live mode).
    2. If `TRUSTED_PROXY_HEADERS=true`, honor `X-Forwarded-Proto` and
       `X-Forwarded-Host` from a trusted reverse proxy.
    3. Otherwise use the request's direct URL scheme and host (never trusting
       client-spoofed forwarded headers).
    """
    path = request.url.path
    query = request.url.query
    suffix = f"{path}?{query}" if query else path

    if settings.public_webhook_base_url:
        base = settings.public_webhook_base_url.rstrip("/")
        return f"{base}{suffix}"

    scheme = request.url.scheme
    host = request.headers.get("host") or request.url.netloc

    if settings.trusted_proxy_headers:
        forwarded_proto = request.headers.get("x-forwarded-proto", "").split(",")[0].strip()
        forwarded_host = request.headers.get("x-forwarded-host", "").split(",")[0].strip()
        if forwarded_proto in ("http", "https"):
            scheme = forwarded_proto
        if forwarded_host and "/" not in forwarded_host and " " not in forwarded_host:
            host = forwarded_host

    parsed = urlsplit(f"{scheme}://{host}{suffix}")
    return f"{parsed.scheme}://{parsed.netloc}{parsed.path}" + (
        f"?{parsed.query}" if parsed.query else ""
    )


def validate_twilio_signature(
    *,
    url: str,
    params: Mapping[str, str],
    signature: str | None,
    auth_token: str,
) -> bool:
    """Verify Twilio X-Twilio-Signature using the official SDK RequestValidator."""
    if not signature or not auth_token:
        return False
    validator = RequestValidator(auth_token)
    return bool(validator.validate(url, dict(params), signature))


def enforce_webhook_signature(
    *,
    request: Request,
    form_params: Mapping[str, str],
    settings: Settings,
) -> bool:
    """Validate incoming Twilio webhook signature before any database mutation.

    Returns True when signature validation succeeded (or skipped explicitly in
    DEMO_MODE when `WEBHOOK_SIGNATURE_VALIDATION=false`).
    Raises AuthenticationError (HTTP 401/403) on missing or invalid signatures.
    """
    if settings.demo_mode and not settings.webhook_signature_validation:
        return False

    if settings.twilio_auth_token is None:
        if settings.is_live_telephony:
            logger.error("Live webhook rejected: TWILIO_AUTH_TOKEN is missing.")
            raise AuthenticationError("Webhook authentication is not configured.")
        # In demo mode with validation enabled and no token configured, reject unsigned
        # calls to the live webhook endpoint — use /api/v1/demo/* for simulation.
        raise AuthenticationError(
            "Twilio webhook signature validation failed: auth token is not configured. "
            "Use /api/v1/demo/* for simulated events."
        )

    signature = request.headers.get("X-Twilio-Signature")
    if not signature:
        logger.warning(
            "Rejected webhook request missing X-Twilio-Signature",
            extra={"path": request.url.path},
        )
        raise AuthenticationError("Missing X-Twilio-Signature header.")

    url = resolve_webhook_url(request, settings)
    is_valid = validate_twilio_signature(
        url=url,
        params=form_params,
        signature=signature,
        auth_token=settings.twilio_auth_token.get_secret_value(),
    )
    if not is_valid:
        logger.warning(
            "Rejected webhook request with invalid X-Twilio-Signature",
            extra={
                "path": request.url.path,
                "has_forwarded": "x-forwarded-host" in request.headers,
            },
        )
        raise AuthenticationError("Invalid X-Twilio-Signature header.")
    return True
