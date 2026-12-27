"""Tests for Pydantic Settings environment validation."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_default_settings_do_not_require_external_api_keys() -> None:
    settings = Settings(_env_file=None)
    assert settings.app_env == "development"
    assert settings.demo_mode is True
    assert settings.enable_real_outreach is False
    assert settings.twilio_account_sid is None
    assert settings.openai_api_key is None
    assert settings.crm_api_key is None


def test_database_url_rejects_non_postgres_scheme() -> None:
    with pytest.raises(ValidationError, match="PostgreSQL scheme"):
        Settings(_env_file=None, database_url="http://example.com/db")


def test_database_url_normalizes_psycopg_driver() -> None:
    settings = Settings(
        _env_file=None,
        database_url="postgres://user:pass@localhost:5432/voiceflow_ai",
    )
    assert settings.database_url == "postgresql+psycopg://user:pass@localhost:5432/voiceflow_ai"


def test_port_validation_bounds() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, port=0)
    with pytest.raises(ValidationError):
        Settings(_env_file=None, port=70000)


def test_cors_origins_parses_comma_separated_and_json_list() -> None:
    csv_settings = Settings(
        _env_file=None,
        cors_origins="https://a.example, https://b.example ",
    )
    assert csv_settings.cors_origins_list == ["https://a.example", "https://b.example"]

    json_settings = Settings(
        _env_file=None,
        cors_origins='["https://one.example", "https://two.example"]',
    )
    assert json_settings.cors_origins_list == ["https://one.example", "https://two.example"]


def test_production_forbids_wildcard_cors_and_requires_api_key() -> None:
    with pytest.raises(ValidationError, match="Wildcard"):
        Settings(
            _env_file=None,
            app_env="production",
            cors_origins="*",
            app_api_key="a-very-long-valid-secret-key",
        )

    with pytest.raises(ValidationError, match="APP_API_KEY"):
        Settings(
            _env_file=None,
            app_env="production",
            cors_origins="https://app.example.com",
            app_api_key=None,
        )


def test_production_forbids_db_echo() -> None:
    with pytest.raises(ValidationError, match="DB_ECHO"):
        Settings(
            _env_file=None,
            app_env="staging",
            cors_origins="https://staging.example.com",
            app_api_key="a-very-long-valid-secret-key",
            db_echo=True,
        )


def test_webhook_url_requires_http_scheme() -> None:
    with pytest.raises(ValidationError, match="http:// or https://"):
        Settings(_env_file=None, public_webhook_base_url="ftp://hooks.example.com")
