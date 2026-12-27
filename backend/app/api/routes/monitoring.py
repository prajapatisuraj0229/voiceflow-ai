"""Authenticated operational monitoring endpoints for webhooks, jobs, and telephony health."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.dependencies import get_db_session
from app.core.config import Settings, get_settings
from app.core.exceptions import NotFoundError
from app.models import OutboxJob, WebhookEvent
from app.models.enums import OutboxJobStatus, WebhookProcessingStatus
from app.schemas.common import PageMeta, PaginatedResponse
from app.schemas.monitoring import OutboxJobRead, WebhookEventRead
from app.services.telephony_service import get_telephony_health_summary

router = APIRouter(tags=["monitoring"])


@router.get(
    "/webhook-events",
    response_model=PaginatedResponse[WebhookEventRead],
    summary="List sanitized webhook events",
)
def list_webhook_events(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    provider: str | None = Query(default=None),
    event_type: str | None = Query(default=None),
    processing_status: WebhookProcessingStatus | None = Query(default=None),
    has_duplicates: bool | None = Query(default=None),
    since: datetime | None = Query(default=None),
    until: datetime | None = Query(default=None),
    session: Session = Depends(get_db_session),
) -> PaginatedResponse[WebhookEventRead]:
    filters = []
    if provider:
        filters.append(WebhookEvent.provider == provider)
    if event_type:
        filters.append(WebhookEvent.event_type == event_type)
    if processing_status is not None:
        filters.append(WebhookEvent.processing_status == processing_status)
    if has_duplicates is True:
        filters.append(WebhookEvent.duplicate_count > 0)
    elif has_duplicates is False:
        filters.append(WebhookEvent.duplicate_count == 0)
    if since is not None:
        filters.append(WebhookEvent.received_at >= since)
    if until is not None:
        filters.append(WebhookEvent.received_at <= until)

    count_stmt = select(func.count(WebhookEvent.id))
    items_stmt = select(WebhookEvent).order_by(WebhookEvent.received_at.desc())
    if filters:
        count_stmt = count_stmt.where(*filters)
        items_stmt = items_stmt.where(*filters)

    total = session.execute(count_stmt).scalar_one()
    items = list(session.execute(items_stmt.limit(limit).offset(offset)).scalars().all())
    return PaginatedResponse(
        items=[WebhookEventRead.model_validate(item) for item in items],
        meta=PageMeta(
            total=total,
            limit=limit,
            offset=offset,
            has_more=(offset + len(items)) < total,
        ),
    )


@router.get(
    "/webhook-events/{event_id}",
    response_model=WebhookEventRead,
    summary="Get a sanitized webhook event by ID",
)
def get_webhook_event(
    event_id: uuid.UUID,
    session: Session = Depends(get_db_session),
) -> WebhookEventRead:
    event = session.get(WebhookEvent, event_id)
    if event is None:
        raise NotFoundError(f"Webhook event {event_id} was not found.")
    return WebhookEventRead.model_validate(event)


@router.get(
    "/jobs",
    response_model=PaginatedResponse[OutboxJobRead],
    summary="List durable outbox jobs",
)
def list_jobs(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    job_type: str | None = Query(default=None),
    status_filter: OutboxJobStatus | None = Query(default=None, alias="status"),
    failed_only: bool = Query(default=False),
    session: Session = Depends(get_db_session),
) -> PaginatedResponse[OutboxJobRead]:
    filters = []
    if job_type:
        filters.append(OutboxJob.job_type == job_type)
    if failed_only:
        filters.append(OutboxJob.status.in_([OutboxJobStatus.FAILED, OutboxJobStatus.DEAD_LETTER]))
    elif status_filter is not None:
        filters.append(OutboxJob.status == status_filter)

    count_stmt = select(func.count(OutboxJob.id))
    items_stmt = select(OutboxJob).order_by(OutboxJob.created_at.desc())
    if filters:
        count_stmt = count_stmt.where(*filters)
        items_stmt = items_stmt.where(*filters)

    total = session.execute(count_stmt).scalar_one()
    items = list(session.execute(items_stmt.limit(limit).offset(offset)).scalars().all())
    return PaginatedResponse(
        items=[OutboxJobRead.model_validate(item) for item in items],
        meta=PageMeta(
            total=total,
            limit=limit,
            offset=offset,
            has_more=(offset + len(items)) < total,
        ),
    )


@router.get(
    "/jobs/{job_id}",
    response_model=OutboxJobRead,
    summary="Get an outbox job by ID",
)
def get_job(
    job_id: uuid.UUID,
    session: Session = Depends(get_db_session),
) -> OutboxJobRead:
    job = session.get(OutboxJob, job_id)
    if job is None:
        raise NotFoundError(f"Job {job_id} was not found.")
    return OutboxJobRead.model_validate(job)


@router.get(
    "/telephony/health",
    summary="Telephony & webhook operational metrics computed from real DB records",
)
def telephony_health(
    session: Session = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    return get_telephony_health_summary(session, settings)


@router.get(
    "/settings/status",
    summary="Read-only non-secret deployment & integration status",
)
def settings_status(settings: Settings = Depends(get_settings)) -> dict[str, Any]:
    return {
        "app_env": settings.app_env,
        "app_version": settings.app_version,
        "demo_mode": settings.demo_mode,
        "demo_endpoints_enabled": settings.demo_endpoints_enabled,
        "telephony_provider": settings.telephony_provider,
        "llm_provider": settings.llm_provider,
        "llm_model": (
            settings.openai_model if settings.llm_provider == "openai" else "mock-deterministic-v1"
        ),
        "voice_provider": settings.voice_provider,
        "voice_agent_enabled": settings.voice_agent_enabled,
        "crm_provider": settings.crm_provider_name,
        "crm_sync_enabled": settings.crm_sync_enabled,
        "calendar_provider": settings.calendar_provider,
        "live_outreach_enabled": settings.effective_live_outreach_enabled,
        "follow_up_enabled": settings.follow_up_enabled,
        "webhook_signature_validation": settings.webhook_signature_validation,
        "default_agency_timezone": settings.default_agency_timezone,
        "api_key_configured": settings.app_api_key is not None,
    }
