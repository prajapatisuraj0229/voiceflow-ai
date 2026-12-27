"""Normalized telephony provider error taxonomy.

Distinguishes permanent rejections, retryable transient failures, and ambiguous
outcomes (such as timeouts where the remote provider may have already accepted
the request and blind retries risk duplicate calls or SMS).
"""

from __future__ import annotations


class TelephonyError(Exception):
    """Base error raised by telephony provider adapters."""

    def __init__(
        self,
        message: str,
        *,
        provider: str = "unknown",
        code: str | None = None,
        retryable: bool = False,
        ambiguous: bool = False,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.provider = provider
        self.code = code
        self.retryable = retryable
        self.ambiguous = ambiguous


class PermanentProviderError(TelephonyError):
    """Non-retryable provider rejection (invalid number, auth error, opt-out, etc.)."""

    def __init__(
        self,
        message: str,
        *,
        provider: str = "unknown",
        code: str | None = None,
    ) -> None:
        super().__init__(
            message,
            provider=provider,
            code=code,
            retryable=False,
            ambiguous=False,
        )


class RetryableProviderError(TelephonyError):
    """Transient failure safe to retry (e.g. rate limit / 503 prior to acceptance)."""

    def __init__(
        self,
        message: str,
        *,
        provider: str = "unknown",
        code: str | None = None,
    ) -> None:
        super().__init__(
            message,
            provider=provider,
            code=code,
            retryable=True,
            ambiguous=False,
        )


class AmbiguousProviderOutcomeError(TelephonyError):
    """Network timeout or lost response after transmitting a side-effecting request.

    Callers MUST NOT blindly retry; mark delivery/call outcome as unknown and
    reconcile or flag for manual review.
    """

    def __init__(
        self,
        message: str,
        *,
        provider: str = "unknown",
        code: str | None = None,
    ) -> None:
        super().__init__(
            message,
            provider=provider,
            code=code,
            retryable=False,
            ambiguous=True,
        )
