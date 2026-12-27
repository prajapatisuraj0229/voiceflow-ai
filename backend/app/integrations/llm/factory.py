"""LLM provider factory selecting Mock or OpenAI explicitly."""

from __future__ import annotations

from app.core.config import Settings
from app.integrations.llm.base import LLMProvider
from app.integrations.llm.exceptions import LLMAuthenticationError
from app.integrations.llm.mock_provider import MockLLMProvider
from app.integrations.llm.openai_provider import OpenAIProvider


def build_llm_provider(settings: Settings) -> LLMProvider:
    if settings.llm_provider == "mock":
        return MockLLMProvider()

    if settings.llm_provider == "openai":
        api_key = (
            settings.openai_api_key.get_secret_value()
            if settings.openai_api_key is not None
            else ""
        )
        return OpenAIProvider(
            api_key=api_key,
            model=settings.openai_model,
            timeout_seconds=settings.llm_timeout_seconds,
            max_output_tokens=settings.llm_max_output_tokens,
            max_retries=settings.llm_max_retries,
        )

    raise LLMAuthenticationError(
        f"Unsupported LLM_PROVIDER: {settings.llm_provider!r}",
        provider=settings.llm_provider,
    )
