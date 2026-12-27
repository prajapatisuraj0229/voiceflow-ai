"""Tests for liveness (/health) and database readiness (/ready) endpoints."""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from app.core.config import Settings
from app.main import create_app


def test_health_liveness_returns_200_without_db_connection() -> None:
    unreachable_engine = create_engine(
        "postgresql+psycopg://postgres:postgres@127.0.0.1:1/nonexistent",
        pool_pre_ping=False,
    )
    settings = Settings(
        _env_file=None,
        app_env="test",
        database_url="postgresql+psycopg://postgres:postgres@127.0.0.1:1/nonexistent",
    )
    app = create_app(settings=settings, db_engine=unreachable_engine)
    try:
        with TestClient(app) as client:
            response = client.get("/health")
            assert response.status_code == 200
            body = response.json()
            assert body["status"] == "ok"
            assert body["service"] == "voiceflow-ai-backend"
            assert body["demo_mode"] is True
            assert "X-Request-ID" in response.headers
            assert response.headers["X-Content-Type-Options"] == "nosniff"
    finally:
        unreachable_engine.dispose()


def test_ready_returns_503_when_database_is_unreachable() -> None:
    unreachable_engine = create_engine(
        "postgresql+psycopg://postgres:postgres@127.0.0.1:1/nonexistent",
        connect_args={"connect_timeout": 1},
    )
    settings = Settings(
        _env_file=None,
        app_env="test",
        database_url="postgresql+psycopg://postgres:postgres@127.0.0.1:1/nonexistent",
    )
    app = create_app(settings=settings, db_engine=unreachable_engine)
    try:
        with TestClient(app) as client:
            response = client.get("/ready")
            assert response.status_code == 503
            body = response.json()
            assert body["error"]["code"] == "service_unavailable"
            assert "request_id" in body["error"]
    finally:
        unreachable_engine.dispose()


def test_ready_returns_200_when_database_is_connected(client: TestClient) -> None:
    response = client.get("/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready", "database": "ok"}
