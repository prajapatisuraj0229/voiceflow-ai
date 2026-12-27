"""Communication preference, STOP opt-out, and outreach authorization service."""

from __future__ import annotations

import re

from fastapi import status
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import AppError
from app.models.communication_preference_audit import CommunicationPreferenceAudit
from app.models.lead import Lead
from app.utils.datetime_utils import utc_now

# Standard North American / CTIA opt-out keywords (case-insensitive exact token).
OPT_OUT_KEYWORDS = frozenset({"STOP", "STOPALL", "UNSUBSCRIBE", "CANCEL", "END", "QUIT"})
_CLEAN_RE = re.compile(r"[^A-Z]")


class OutreachBlockedError(AppError):
    """Raised when consent, opt-out, allowlist, or live-mode safeguards block outreach."""

    def __init__(self, message: str, *, error_code: str = "outreach_blocked") -> None:
        super().__init__(
            message,
            status_code=status.HTTP_403_FORBIDDEN,
            error_code=error_code,
        )


def is_opt_out_message(body: str) -> bool:
    """Return True if an inbound SMS body is a recognized opt-out keyword."""
    cleaned = _CLEAN_RE.sub("", body.strip().upper())
    return cleaned in OPT_OUT_KEYWORDS


def record_opt_out(
    session: Session,
    *,
    lead: Lead,
    source: str,
    reason: str = "inbound_stop_keyword",
) -> bool:
    """Persist opt-out state and write an immutable audit entry.

    Returns True if the lead transitioned from not opted out to opted out.
    """
    prev_consent = lead.outreach_consent
    prev_opted_out = lead.opted_out
    if prev_opted_out:
        return False

    lead.opted_out = True
    lead.opted_out_at = utc_now()
    session.add(
        CommunicationPreferenceAudit(
            lead_id=lead.id,
            previous_consent=prev_consent,
            new_consent=lead.outreach_consent,
            previous_opted_out=prev_opted_out,
            new_opted_out=True,
            source=source,
            reason=reason,
        )
    )
    return True


def authorize_outreach(
    *,
    lead: Lead,
    settings: Settings,
    channel: str,
) -> None:
    """Enforce consent, opt-out, live-mode, and authorized test-number checks.

    Raises OutreachBlockedError if outreach is not permitted.
    """
    if lead.opted_out:
        raise OutreachBlockedError(
            f"Lead has opted out of {channel} outreach.",
            error_code="lead_opted_out",
        )
    if not lead.outreach_consent:
        raise OutreachBlockedError(
            f"Lead does not have recorded outreach consent for {channel}.",
            error_code="consent_required",
        )

    if settings.is_live_telephony:
        if not settings.effective_live_outreach_enabled:
            raise OutreachBlockedError(
                "Live outreach is disabled (set LIVE_OUTREACH_ENABLED=true to permit).",
                error_code="live_outreach_disabled",
            )
        allowlist = settings.authorized_test_numbers_set
        if not allowlist or lead.phone_number not in allowlist:
            raise OutreachBlockedError(
                "Recipient is not in AUTHORIZED_TEST_NUMBERS for live outreach.",
                error_code="recipient_not_authorized",
            )
