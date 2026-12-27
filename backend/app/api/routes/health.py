"""Liveness and database readiness endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError

from app.api.dependencies import get_db_engine
from app.core.config import Settings, get_settings
from app.core.exceptions import ServiceUnavailableError
from app.core.logging import get_logger
from app.db.session import ping_database
from app.schemas.health import HealthResponse, ReadinessResponse

logger = get_logger(__name__)
router = APIRouter(tags=["health"])


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Liveness probe",
    description="Confirms the HTTP service process is running without querying external systems.",
)
def liveness(settings: Settings = Depends(get_settings)) -> HealthResponse:
    return HealthResponse(
        status="ok",
        service="voiceflow-ai-backend",
        version=settings.app_version,
        environment=settings.app_env,
        demo_mode=settings.demo_mode,
    )


@router.get(
    "/ready",
    response_model=ReadinessResponse,
    summary="Readiness probe",
    description="Verifies PostgreSQL connectivity before accepting customer traffic.",
)
def readiness(engine: Engine = Depends(get_db_engine)) -> ReadinessResponse:
    try:
        is_ready = ping_database(engine)
    except SQLAlchemyError as exc:
        logger.warning(
            "Database readiness check failed",
            extra={"error_type": type(exc).__name__},
        )
        raise ServiceUnavailableError("Database is not ready.") from exc

    if not is_ready:
        raise ServiceUnavailableError("Database is not ready.")

    return ReadinessResponse(status="ready", database="ok")
