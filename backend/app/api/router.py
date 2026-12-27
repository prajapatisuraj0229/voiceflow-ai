"""Central API router registration."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api.routes import (
    ai,
    appointments,
    calls,
    conversations,
    crm,
    demo,
    handoffs,
    health,
    leads,
    messages,
    monitoring,
    webhooks,
    workflows,
)
from app.core.security import require_api_key

api_router = APIRouter()
api_router.include_router(health.router)

# Provider webhooks use X-Twilio-Signature authentication, NOT dashboard API keys.
webhook_router = APIRouter(prefix="/api/v1")
webhook_router.include_router(webhooks.router)
api_router.include_router(webhook_router)

# Dashboard / operational / demo APIs use APP_API_KEY authentication.
v1_router = APIRouter(
    prefix="/api/v1",
    dependencies=[Depends(require_api_key)],
)
v1_router.include_router(leads.router)
v1_router.include_router(calls.router)
v1_router.include_router(conversations.router)
v1_router.include_router(messages.router)
v1_router.include_router(monitoring.router)
v1_router.include_router(ai.router)
v1_router.include_router(crm.router)
v1_router.include_router(appointments.router)
v1_router.include_router(handoffs.router)
v1_router.include_router(workflows.router)
v1_router.include_router(demo.router)

api_router.include_router(v1_router)
