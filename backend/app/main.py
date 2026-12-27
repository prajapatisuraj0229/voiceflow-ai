"""FastAPI application factory and ASGI entry point."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.engine import Engine

from app.api.router import api_router
from app.core.config import Settings, get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging, get_logger
from app.core.middleware import RequestContextMiddleware
from app.db.session import build_engine, build_session_factory

logger = get_logger(__name__)


def create_app(
    *,
    settings: Settings | None = None,
    db_engine: Engine | None = None,
) -> FastAPI:
    """Create and configure a FastAPI application without import-time side effects."""
    app_settings = settings or get_settings()
    configure_logging(app_settings.log_level)

    owns_engine = db_engine is None

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = db_engine or build_engine(app_settings)
        app.state.db_engine = engine
        app.state.session_factory = build_session_factory(engine)

        if app_settings.app_api_key is None:
            logger.warning(
                "APP_API_KEY is not set; /api/v1 endpoints are unauthenticated in local mode."
            )
        if app_settings.enable_real_outreach:
            logger.warning(
                "ENABLE_REAL_OUTREACH is true, but outbound integrations are disabled in Phase 1."
            )

        logger.info(
            "VoiceFlow AI backend initialized",
            extra={
                "app_env": app_settings.app_env,
                "version": app_settings.app_version,
                "demo_mode": app_settings.demo_mode,
                "real_outreach_enabled": False,
            },
        )
        try:
            yield
        finally:
            if owns_engine:
                engine.dispose()
                logger.info("Database engine disposed cleanly.")

    app = FastAPI(
        title=f"{app_settings.app_name} API",
        version=app_settings.app_version,
        description=(
            "Phase 1 backend foundation for VoiceFlow AI — an insurance lead automation "
            "and customer engagement platform. External telephony, SMS, LLM, and CRM "
            "integrations are intentionally inactive in Phase 1."
        ),
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )

    app.dependency_overrides[get_settings] = lambda: app_settings

    # Middleware runs LIFO: RequestContextMiddleware wraps CORSMiddleware and routes.
    allowed_origins = app_settings.cors_origins_list
    if allowed_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=allowed_origins,
            allow_credentials=False,
            allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
            allow_headers=["Content-Type", "X-API-Key", "X-Request-ID"],
        )
    app.add_middleware(RequestContextMiddleware)

    register_exception_handlers(app)
    app.include_router(api_router)
    return app


app = create_app()
