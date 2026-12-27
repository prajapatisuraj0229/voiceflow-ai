"""Tests for structured JSON logging and sensitive data redaction."""

from __future__ import annotations

import json
import logging

from app.core.logging import StructuredJsonFormatter, correlation_id_ctx
from app.utils.phone import mask_phone_number, normalize_phone_number
from app.utils.redaction import REDACTED, redact_text, redact_value


def test_mask_phone_number_preserves_only_last_four_digits() -> None:
    assert mask_phone_number("+14155550101") == "+*******0101"
    assert mask_phone_number("415-555-0101") == "******0101"
    assert mask_phone_number("1234") == "****"


def test_normalize_phone_number_accepts_common_formatting() -> None:
    assert normalize_phone_number("+1 (415) 555-0101") == "+14155550101"


def test_redact_text_masks_phone_email_and_query_secrets() -> None:
    raw = (
        "Call from +1 (415) 555-0101 email alice.smith@example.test "
        "url=/webhook?token=supersecret&phone=+14155550101"
    )
    sanitized = redact_text(raw)
    assert "555-0101" not in sanitized
    assert "alice.smith@example.test" not in sanitized
    assert "supersecret" not in sanitized
    assert "0101" in sanitized
    assert "a***@example.test" in sanitized
    assert f"token={REDACTED}" in sanitized


def test_redact_value_masks_nested_sensitive_keys() -> None:
    payload = {
        "authorization": "Bearer abc.def.ghi",
        "phone_number": "+14155550101",
        "email": "jordan.patel@example.test",
        "nested": {
            "openai_api_key": "sk-test-1234",
            "content": "Private customer SMS body",
            "status": "ok",
        },
    }
    sanitized = redact_value(payload)
    assert sanitized["authorization"] == REDACTED
    assert sanitized["phone_number"] == "+*******0101"
    assert sanitized["email"] == "j***@example.test"
    assert sanitized["nested"]["openai_api_key"] == REDACTED
    assert sanitized["nested"]["content"] == REDACTED
    assert sanitized["nested"]["status"] == "ok"


def test_structured_json_formatter_includes_request_id_and_redacts() -> None:
    formatter = StructuredJsonFormatter()
    token = correlation_id_ctx.set("req-test-123")
    try:
        record = logging.LogRecord(
            name="app.test",
            level=logging.INFO,
            pathname=__file__,
            lineno=1,
            msg="Processing lead +14155550101",
            args=(),
            exc_info=None,
        )
        record.api_key = "secret-key-value"
        rendered = json.loads(formatter.format(record))
    finally:
        correlation_id_ctx.reset(token)

    assert rendered["request_id"] == "req-test-123"
    assert "4155550101" not in rendered["message"]
    assert rendered["api_key"] == REDACTED
