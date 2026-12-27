"""Pytest fixtures and test configuration.

Database-backed tests require an isolated PostgreSQL database configured via
TEST_DATABASE_URL (or DATABASE_URL pointing to a dedicated test database).
Tests do not mock away PostgreSQL constraints or relationships.
"""

from __future__ import annotations

import os
from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from alembic import command
from alembic.config import Config
from app.core.config import Settings
from app.main import create_app


def _get_test_database_url() -> str | None:
    return os.environ.get("TEST_DATABASE_URL")


@pytest.fixture(scope="session")
def pg_engine() -> Generator[Engine, None, None]:
    """Connect to an isolated PostgreSQL test database and apply Alembic migrations."""
    db_url = _get_test_database_url()
    if not db_url:
        pytest.skip("TEST_DATABASE_URL is not set; skipping PostgreSQL integration tests.")

    engine = create_engine(db_url, pool_pre_ping=True, future=True)
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        engine.dispose()
        pytest.skip(f"PostgreSQL test database unreachable: {type(exc).__name__}")

    os.environ["DATABASE_URL"] = db_url
    from app.core.config import get_settings

    get_settings.cache_clear()
    alembic_cfg = Config("alembic.ini")
    alembic_cfg.set_main_option("sqlalchemy.url", db_url.replace("%", "%%"))
    command.upgrade(alembic_cfg, "head")

    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture()
def db_session(pg_engine: Engine) -> Generator[Session, None, None]:
    """Provide a clean PostgreSQL session per test by truncating domain tables."""
    with pg_engine.begin() as conn:
        conn.execute(
            text(
                "TRUNCATE TABLE follow_up_jobs, follow_up_enrollments, follow_up_sequence_steps, "
                "follow_up_sequences, lead_activity_events, ai_runs, human_handoffs, "
                "lead_qualifications, voice_agent_sessions, callback_requests, "
                "communication_preference_audits, provider_status_events, idempotency_records, "
                "messages, outbox_jobs, crm_sync_records, appointments, calls, conversations, "
                "webhook_events, leads RESTART IDENTITY CASCADE"
            )
        )

    session_factory = sessionmaker(
        bind=pg_engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )
    session = session_factory()
    try:
        yield session
    finally:
        session.rollback()
        session.close()


@pytest.fixture()
def test_settings() -> Settings:
    db_url = (
        _get_test_database_url()
        or "postgresql+psycopg://postgres:postgres@localhost:5432/voiceflow_ai_test"
    )
    return Settings(
        app_env="test",
        database_url=db_url,
        cors_origins="http://localhost:3000",
        app_api_key=None,
        demo_mode=True,
        enable_real_outreach=False,
    )


@pytest.fixture()
def client(
    pg_engine: Engine,
    db_session: Session,
    test_settings: Settings,
) -> Generator[TestClient, None, None]:
    """FastAPI TestClient backed by the migrated isolated PostgreSQL database."""
    _ = db_session
    app = create_app(settings=test_settings, db_engine=pg_engine)
    with TestClient(app) as http_client:
        yield http_client
