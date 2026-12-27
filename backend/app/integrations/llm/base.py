"""Provider-independent LLM interface."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from app.integrations.llm.schemas import (
    LLMGenerationResult,
    StructuredSummaryOutput,
    StructuredTurnOutput,
)


class LLMProvider(ABC):
    """Abstract interface isolating AI orchestration from OpenAI-specific SDK types."""

    provider_name: str
    model_name: str
    is_simulated: bool

    @abstractmethod
    def analyze_turn(
        self,
        *,
        system_prompt: str,
        context_snapshot: dict[str, Any],
        recent_messages: list[dict[str, str]],
        latest_user_message: str,
        channel: str,
    ) -> LLMGenerationResult[StructuredTurnOutput]:
        """Analyze one conversation turn and return strictly validated structured output."""

    @abstractmethod
    def summarize_conversation(
        self,
        *,
        system_prompt: str,
        context_snapshot: dict[str, Any],
        recent_messages: list[dict[str, str]],
    ) -> LLMGenerationResult[StructuredSummaryOutput]:
        """Generate a bounded structured summary of the conversation."""
