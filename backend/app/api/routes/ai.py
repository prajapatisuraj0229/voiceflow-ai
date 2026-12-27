"""AI observability endpoints (`ai_runs` & aggregated real metrics)."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.dependencies import get_db_session
from app.core.config import Settings, get_settings
from app.core.exceptions import NotFoundError
from app.models import AiRun
from app.schemas.common import PageMeta, PaginatedResponse

router = APIRouter(prefix="/ai", tags=["ai-observability"])


def _serialize_run(run: AiRun) -> dict[str, Any]:
    return {
        "id": str(run.id),
        "conversation_id": str(run.conversation_id),
        "source_message_id": str(run.source_message_id) if run.source_message_id else None,
        "request_id": run.request_id,
        "provider": run.provider,
        "model": run.model,
        "operation": run.operation,
        "outcome": run.outcome,
        "is_simulated": run.is_simulated,
        "latency_ms": run.latency_ms,
        "input_tokens": run.input_tokens,
        "output_tokens": run.output_tokens,
        "estimated_cost_usd": run.estimated_cost_usd,
        "retry_count": run.retry_count,
        "validation_failed": run.validation_failed,
        "fallback_used": run.fallback_used,
        "handoff_triggered": run.handoff_triggered,
        "error_summary": run.error_summary,
        "created_at": run.created_at.isoformat(),
    }


@router.get("/runs", summary="List AI processing runs (sanitized, no prompts/PII)")
def list_ai_runs(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    conversation_id: uuid.UUID | None = Query(default=None),
    outcome: str | None = Query(default=None),
    is_simulated: bool | None = Query(default=None),
    session: Session = Depends(get_db_session),
) -> PaginatedResponse[dict[str, Any]]:
    filters = []
    if conversation_id is not None:
        filters.append(AiRun.conversation_id == conversation_id)
    if outcome:
        filters.append(AiRun.outcome == outcome)
    if is_simulated is not None:
        filters.append(AiRun.is_simulated == is_simulated)

    count_stmt = select(func.count(AiRun.id))
    items_stmt = select(AiRun).order_by(AiRun.created_at.desc())
    if filters:
        count_stmt = count_stmt.where(*filters)
        items_stmt = items_stmt.where(*filters)

    total = session.execute(count_stmt).scalar_one()
    items = list(session.execute(items_stmt.limit(limit).offset(offset)).scalars().all())
    return PaginatedResponse(
        items=[_serialize_run(item) for item in items],
        meta=PageMeta(
            total=total,
            limit=limit,
            offset=offset,
            has_more=(offset + len(items)) < total,
        ),
    )


@router.get("/runs/{run_id}", summary="Get a single AI processing run")
def get_ai_run(
    run_id: uuid.UUID,
    session: Session = Depends(get_db_session),
) -> dict[str, Any]:
    run = session.get(AiRun, run_id)
    if run is None:
        raise NotFoundError(f"AI run {run_id} was not found.")
    return _serialize_run(run)


@router.get("/metrics", summary="Real DB-backed AI observability metrics")
def get_ai_metrics(
    session: Session = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    total_runs = session.execute(select(func.count(AiRun.id))).scalar_one()
    simulated_runs = session.execute(
        select(func.count(AiRun.id)).where(AiRun.is_simulated.is_(True))
    ).scalar_one()
    fallback_runs = session.execute(
        select(func.count(AiRun.id)).where(AiRun.fallback_used.is_(True))
    ).scalar_one()
    validation_failures = session.execute(
        select(func.count(AiRun.id)).where(AiRun.validation_failed.is_(True))
    ).scalar_one()
    handoff_runs = session.execute(
        select(func.count(AiRun.id)).where(AiRun.handoff_triggered.is_(True))
    ).scalar_one()
    total_input_tokens = session.execute(
        select(func.coalesce(func.sum(AiRun.input_tokens), 0)).where(AiRun.is_simulated.is_(False))
    ).scalar_one()
    total_output_tokens = session.execute(
        select(func.coalesce(func.sum(AiRun.output_tokens), 0)).where(AiRun.is_simulated.is_(False))
    ).scalar_one()

    return {
        "llm_provider": settings.llm_provider,
        "llm_model": settings.openai_model
        if settings.llm_provider == "openai"
        else "mock-deterministic-v1",
        "voice_provider": settings.voice_provider,
        "voice_agent_enabled": settings.voice_agent_enabled,
        "total_runs": total_runs,
        "simulated_runs": simulated_runs,
        "live_runs": total_runs - simulated_runs,
        "fallback_runs": fallback_runs,
        "validation_failures": validation_failures,
        "handoff_triggered_runs": handoff_runs,
        "live_input_tokens_reported": int(total_input_tokens),
        "live_output_tokens_reported": int(total_output_tokens),
    }
