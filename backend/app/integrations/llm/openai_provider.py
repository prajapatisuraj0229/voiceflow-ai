"""Official OpenAI Python SDK adapter using Structured Outputs (LIVE LLM MODE ONLY).

Never falls back silently to mock output. Records actual reported token usage.
"""

from __future__ import annotations

import json
import time
from typing import Any

from openai import (
    APIConnectionError,
    APIStatusError,
    APITimeoutError,
    AuthenticationError,
    OpenAI,
    RateLimitError,
)
from pydantic import ValidationError

from app.integrations.llm.base import LLMProvider
from app.integrations.llm.exceptions import (
    LLMAuthenticationError,
    LLMRateLimitError,
    LLMTimeoutError,
    LLMUnavailableError,
    LLMValidationError,
)
from app.integrations.llm.schemas import (
    LLMGenerationResult,
    LLMUsage,
    StructuredSummaryOutput,
    StructuredTurnOutput,
)


def _map_openai_error(exc: Exception, *, provider: str = "openai") -> Exception:
    if isinstance(exc, APITimeoutError):
        return LLMTimeoutError("OpenAI request timed out.", provider=provider)
    if isinstance(exc, RateLimitError):
        return LLMRateLimitError("OpenAI rate limit exceeded.", provider=provider)
    if isinstance(exc, AuthenticationError):
        return LLMAuthenticationError("OpenAI authentication failed.", provider=provider)
    if isinstance(exc, (APIConnectionError, APIStatusError)):
        return LLMUnavailableError(
            f"OpenAI service error: {type(exc).__name__}",
            provider=provider,
        )
    if isinstance(exc, ValidationError):
        return LLMValidationError(
            "OpenAI output failed Pydantic schema validation.",
            provider=provider,
        )
    return LLMUnavailableError(f"Unexpected OpenAI error: {type(exc).__name__}", provider=provider)


def _estimate_cost(
    *,
    input_tokens: int | None,
    output_tokens: int | None,
    input_price_per_1m: float | None,
    output_price_per_1m: float | None,
) -> float | None:
    if (
        input_tokens is None
        or output_tokens is None
        or input_price_per_1m is None
        or output_price_per_1m is None
    ):
        return None
    cost = (input_tokens / 1_000_000) * input_price_per_1m + (
        output_tokens / 1_000_000
    ) * output_price_per_1m
    return round(cost, 6)


class OpenAIProvider(LLMProvider):
    """Live OpenAI adapter using the official `openai` SDK."""

    provider_name = "openai"
    is_simulated = False

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        timeout_seconds: float = 20.0,
        max_output_tokens: int = 500,
        max_retries: int = 2,
        input_price_per_1m: float | None = None,
        output_price_per_1m: float | None = None,
    ) -> None:
        if not api_key:
            raise LLMAuthenticationError("OPENAI_API_KEY is required in live LLM mode.")
        self.model_name = model
        self._max_output_tokens = max_output_tokens
        self._max_retries = max_retries
        self._input_price_per_1m = input_price_per_1m
        self._output_price_per_1m = output_price_per_1m
        self._client = OpenAI(
            api_key=api_key,
            timeout=timeout_seconds,
            max_retries=max_retries,
        )

    def _build_user_payload(
        self,
        *,
        context_snapshot: dict[str, Any],
        recent_messages: list[dict[str, str]],
        latest_user_message: str | None,
        channel: str | None,
    ) -> str:
        # Strictly separate untrusted customer messages from structured app context.
        payload: dict[str, Any] = {
            "application_context": context_snapshot,
            "recent_messages": recent_messages,
        }
        if channel is not None:
            payload["channel"] = channel
        if latest_user_message is not None:
            payload["untrusted_latest_customer_message"] = latest_user_message
        return json.dumps(payload, ensure_ascii=False, default=str)

    def analyze_turn(
        self,
        *,
        system_prompt: str,
        context_snapshot: dict[str, Any],
        recent_messages: list[dict[str, str]],
        latest_user_message: str,
        channel: str,
    ) -> LLMGenerationResult[StructuredTurnOutput]:
        start = time.perf_counter()
        user_content = self._build_user_payload(
            context_snapshot=context_snapshot,
            recent_messages=recent_messages,
            latest_user_message=latest_user_message,
            channel=channel,
        )
        try:
            completion = self._client.beta.chat.completions.parse(
                model=self.model_name,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_content},
                ],
                response_format=StructuredTurnOutput,
                max_completion_tokens=self._max_output_tokens,
            )
            parsed = completion.choices[0].message.parsed
            if parsed is None:
                raise LLMValidationError(
                    "OpenAI returned no parsed structured output.",
                    provider=self.provider_name,
                )
        except Exception as exc:
            if isinstance(exc, LLMValidationError):
                raise
            raise _map_openai_error(exc, provider=self.provider_name) from exc

        usage_obj = completion.usage
        in_tok = usage_obj.prompt_tokens if usage_obj else None
        out_tok = usage_obj.completion_tokens if usage_obj else None
        tot_tok = usage_obj.total_tokens if usage_obj else None
        return LLMGenerationResult(
            provider=self.provider_name,
            model=self.model_name,
            is_simulated=False,
            output=parsed,
            usage=LLMUsage(
                input_tokens=in_tok,
                output_tokens=out_tok,
                total_tokens=tot_tok,
                estimated_cost_usd=_estimate_cost(
                    input_tokens=in_tok,
                    output_tokens=out_tok,
                    input_price_per_1m=self._input_price_per_1m,
                    output_price_per_1m=self._output_price_per_1m,
                ),
            ),
            latency_ms=int((time.perf_counter() - start) * 1000),
        )

    def summarize_conversation(
        self,
        *,
        system_prompt: str,
        context_snapshot: dict[str, Any],
        recent_messages: list[dict[str, str]],
    ) -> LLMGenerationResult[StructuredSummaryOutput]:
        start = time.perf_counter()
        user_content = self._build_user_payload(
            context_snapshot=context_snapshot,
            recent_messages=recent_messages,
            latest_user_message=None,
            channel=None,
        )
        try:
            completion = self._client.beta.chat.completions.parse(
                model=self.model_name,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_content},
                ],
                response_format=StructuredSummaryOutput,
                max_completion_tokens=self._max_output_tokens,
            )
            parsed = completion.choices[0].message.parsed
            if parsed is None:
                raise LLMValidationError(
                    "OpenAI returned no parsed summary output.",
                    provider=self.provider_name,
                )
        except Exception as exc:
            if isinstance(exc, LLMValidationError):
                raise
            raise _map_openai_error(exc, provider=self.provider_name) from exc

        usage_obj = completion.usage
        in_tok = usage_obj.prompt_tokens if usage_obj else None
        out_tok = usage_obj.completion_tokens if usage_obj else None
        tot_tok = usage_obj.total_tokens if usage_obj else None
        return LLMGenerationResult(
            provider=self.provider_name,
            model=self.model_name,
            is_simulated=False,
            output=parsed,
            usage=LLMUsage(
                input_tokens=in_tok,
                output_tokens=out_tok,
                total_tokens=tot_tok,
                estimated_cost_usd=_estimate_cost(
                    input_tokens=in_tok,
                    output_tokens=out_tok,
                    input_price_per_1m=self._input_price_per_1m,
                    output_price_per_1m=self._output_price_per_1m,
                ),
            ),
            latency_ms=int((time.perf_counter() - start) * 1000),
        )
