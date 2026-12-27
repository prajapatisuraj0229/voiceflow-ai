"""Phone number normalization and masking utilities."""

from __future__ import annotations

import re

E164_PATTERN = re.compile(r"^\+[1-9][0-9]{6,14}$")
_STRIP_CHARS = re.compile(r"[\s().-]+")


def normalize_phone_number(raw: str) -> str:
    """Normalize common phone formatting into E.164 format.

    Accepts strings with spaces, hyphens, parentheses, or dots. Does not guess
    a country code when none is provided.
    """
    cleaned = _STRIP_CHARS.sub("", raw.strip())
    if not E164_PATTERN.match(cleaned):
        raise ValueError("Phone number must be in valid E.164 format (e.g. +14155550101).")
    return cleaned


def mask_phone_number(phone: str) -> str:
    """Mask a phone number leaving only the last 4 digits visible."""
    digits_only = re.sub(r"\D", "", phone)
    if len(digits_only) <= 4:
        return "****"
    prefix = "+" if phone.strip().startswith("+") else ""
    return f"{prefix}{'*' * (len(digits_only) - 4)}{digits_only[-4:]}"
