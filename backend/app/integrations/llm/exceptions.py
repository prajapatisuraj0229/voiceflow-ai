"""Normalized LLM provider error taxonomy."""

from __future__ import annotations


class LLMError(Exception):
    """Base error raised by LLM provider adapters."""

    def __init__(
        self,
        message: str,
        *,
        provider: str = "unknown",
        code: str | None = None,
        retryable: bool = False,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.provider = provider
        self.code = code
        self.retryable = retryable


class LLMTimeoutError(LLMError):
    def __init__(
        self, message: str = "LLM request timed out.", *, provider: str = "unknown"
    ) -> None:
        super().__init__(message, provider=provider, code="timeout", retryable=True)


class LLMRateLimitError(LLMError):
    def __init__(
        self,
        message: str = "LLM provider rate limit exceeded.",
        *,
        provider: str = "unknown",
    ) -> None:
        super().__init__(message, provider=provider, code="rate_limit", retryable=True)


class LLMAuthenticationError(LLMError):
    def __init__(
        self,
        message: str = "LLM authentication failed.",
        *,
        provider: str = "unknown",
    ) -> None:
        super().__init__(message, provider=provider, code="auth_error", retryable=False)


class LLMValidationError(LLMError):
    def __init__(
        self,
        message: str = "LLM returned invalid structured output.",
        *,
        provider: str = "unknown",
    ) -> None:
        super().__init__(message, provider=provider, code="validation_error", retryable=True)


class LLMUnavailableError(LLMError):
    def __init__(
        self,
        message: str = "LLM provider temporarily unavailable.",
        *,
        provider: str = "unknown",
    ) -> None:
        super().__init__(message, provider=provider, code="unavailable", retryable=True)
