"""FastAPI dependencies injected into route handlers."""

from __future__ import annotations

from collections.abc import Generator

from fastapi import Depends, Request
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import iter_session
from app.integrations.crm.base import CRMProvider
from app.integrations.crm.factory import build_crm_provider
from app.integrations.telephony.base import TelephonyProvider
from app.integrations.telephony.factory import build_telephony_provider


def get_db_engine(request: Request) -> Engine:
    """Retrieve the shared SQLAlchemy engine from app state."""
    return request.app.state.db_engine


def get_db_session(request: Request) -> Generator[Session, None, None]:
    """Yield a per-request SQLAlchemy database session."""
    yield from iter_session(request.app.state.session_factory)


def get_telephony_provider(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> TelephonyProvider:
    """Return the configured TelephonyProvider stored on app state (or build one)."""
    provider = getattr(request.app.state, "telephony_provider", None)
    if provider is not None:
        return provider
    return build_telephony_provider(settings)


def get_crm_provider(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> CRMProvider:
    """Return the configured CRMProvider stored on app state (or build one)."""
    provider = getattr(request.app.state, "crm_provider", None)
    if provider is not None:
        return provider
    return build_crm_provider(settings)


def get_caller_id(request: Request) -> str:
    """Derive a non-secret caller identifier for scoping client idempotency keys."""
    api_key = request.headers.get("X-API-Key")
    if api_key:
        import hashlib

        return "key:" + hashlib.sha256(api_key.encode("utf-8")).hexdigest()[:16]
    client_host = request.client.host if request.client else "unknown"
    return f"local:{client_host}"
