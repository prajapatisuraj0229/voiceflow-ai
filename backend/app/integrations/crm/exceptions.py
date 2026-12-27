"""Normalized CRM provider error taxonomy."""

from __future__ import annotations


class CRMError(Exception):
    def __init__(
        self,
        message: str,
        *,
        provider: str = "unknown",
        code: str | None = None,
        retryable: bool = False,
        ambiguous: bool = False,
        retry_after_seconds: int | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.provider = provider
        self.code = code
        self.retryable = retryable
        self.ambiguous = ambiguous
        self.retry_after_seconds = retry_after_seconds


class CRMAuthError(CRMError):
    def __init__(
        self, message: str = "CRM authentication failed.", *, provider: str = "unknown"
    ) -> None:
        super().__init__(message, provider=provider, code="auth_error", retryable=False)


class CRMRateLimitError(CRMError):
    def __init__(
        self,
        message: str = "CRM rate limit exceeded.",
        *,
        provider: str = "unknown",
        retry_after_seconds: int | None = None,
    ) -> None:
        super().__init__(
            message,
            provider=provider,
            code="rate_limit",
            retryable=True,
            retry_after_seconds=retry_after_seconds,
        )


class CRMAmbiguousOutcomeError(CRMError):
    """Network timeout or lost response during CRM contact creation.

    Callers MUST reconcile before attempting another create.
    """

    def __init__(
        self,
        message: str = "CRM create outcome unknown; reconcile before retrying.",
        *,
        provider: str = "unknown",
    ) -> None:
        super().__init__(message, provider=provider, code="ambiguous_outcome", ambiguous=True)


class CRMConflictError(CRMError):
    def __init__(
        self, message: str = "CRM contact conflict.", *, provider: str = "unknown"
    ) -> None:
        super().__init__(message, provider=provider, code="conflict", retryable=False)


class CRMUnavailableError(CRMError):
    def __init__(
        self, message: str = "CRM provider unavailable.", *, provider: str = "unknown"
    ) -> None:
        super().__init__(message, provider=provider, code="unavailable", retryable=True)
