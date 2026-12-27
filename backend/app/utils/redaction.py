"""Sensitive data redaction helpers for structured logs and error metadata."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Any

REDACTED = "[REDACTED]"

SENSITIVE_KEY_NAMES = frozenset(
    {
        "authorization",
        "cookie",
        "set-cookie",
        "x-api-key",
        "api_key",
        "app_api_key",
        "token",
        "access_token",
        "refresh_token",
        "secret",
        "password",
        "passwd",
        "twilio_auth_token",
        "openai_api_key",
        "crm_api_key",
        "database_url",
        "dsn",
        "content",
        "body",
        "message_body",
    }
)

PHONE_KEY_NAMES = frozenset(
    {
        "phone",
        "phone_number",
        "from",
        "to",
        "caller",
        "callee",
        "from_number",
        "to_number",
    }
)

EMAIL_KEY_NAMES = frozenset({"email", "email_address"})

_PHONE_IN_TEXT_RE = re.compile(r"(?<!\w)(?:\+?\d[\d\s().-]{7,18}\d)(?!\w)")
_EMAIL_IN_TEXT_RE = re.compile(
    r"\b([A-Za-z0-9._%+-])[A-Za-z0-9._%+-]*@([A-Za-z0-9.-]+\.[A-Za-z]{2,})\b"
)
_QUERY_SECRET_RE = re.compile(
    r"([?&](?:api_key|token|access_token|secret|password|key|phone|email)=)([^&\s]+)",
    re.IGNORECASE,
)


def mask_email(email: str) -> str:
    """Mask an email address while retaining first character and domain."""
    if "@" not in email:
        return REDACTED
    local, domain = email.split("@", 1)
    if not local:
        return f"***@{domain}"
    return f"{local[0]}***@{domain}"


def redact_text(value: str) -> str:
    """Redact phone numbers, email addresses, and sensitive query params in text."""
    text = _QUERY_SECRET_RE.sub(rf"\1{REDACTED}", value)
    text = _EMAIL_IN_TEXT_RE.sub(r"\1***@\2", text)

    def _replace_phone(match: re.Match[str]) -> str:
        raw = match.group(0)
        digits = re.sub(r"\D", "", raw)
        # Avoid redacting short numeric IDs or timestamps like 2026-12-27.
        if len(digits) < 9 or len(digits) > 15:
            return raw
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw):
            return raw
        prefix = "+" if raw.lstrip().startswith("+") else ""
        return f"{prefix}{'*' * (len(digits) - 4)}{digits[-4:]}"

    return _PHONE_IN_TEXT_RE.sub(_replace_phone, text)


def redact_value(value: Any, *, key: str | None = None, _depth: int = 0) -> Any:
    """Recursively redact sensitive fields and PII from nested data structures."""
    if _depth > 6:
        return "[TRUNCATED]"

    normalized_key = key.lower().strip() if key else ""
    if normalized_key in SENSITIVE_KEY_NAMES:
        return REDACTED
    if normalized_key in PHONE_KEY_NAMES and isinstance(value, str):
        digits = re.sub(r"\D", "", value)
        if len(digits) >= 4:
            prefix = "+" if value.strip().startswith("+") else ""
            return f"{prefix}{'*' * (len(digits) - 4)}{digits[-4:]}"
        return REDACTED
    if normalized_key in EMAIL_KEY_NAMES and isinstance(value, str):
        return mask_email(value)

    if isinstance(value, Mapping):
        return {str(k): redact_value(v, key=str(k), _depth=_depth + 1) for k, v in value.items()}
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        return [redact_value(item, _depth=_depth + 1) for item in value]
    if isinstance(value, str):
        return redact_text(value)
    return value
