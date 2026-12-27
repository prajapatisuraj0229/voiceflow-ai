"""Application settings validated via Pydantic Settings."""

from __future__ import annotations

import json
from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.utils.phone import normalize_phone_number

AppEnvironment = Literal["development", "test", "staging", "production"]
LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
TelephonyProviderType = Literal["mock", "twilio"]
LLMProviderType = Literal["mock", "openai"]
VoiceProviderType = Literal["mock", "retell"]
CRMProviderType = Literal["mock", "hubspot"]
CalendarProviderType = Literal["local", "google"]

_ALLOWED_DB_SCHEMES = (
    "postgresql://",
    "postgres://",
    "postgresql+psycopg://",
    "postgresql+psycopg2://",
)


class Settings(BaseSettings):
    """Typed environment configuration for VoiceFlow AI backend."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Application
    app_name: str = "VoiceFlow AI"
    app_version: str = "0.2.0"
    app_env: AppEnvironment = "development"
    log_level: LogLevel = "INFO"
    demo_mode: bool = True
    demo_endpoints_enabled: bool = True

    # Safety switch: live outbound calls/SMS are strictly disabled by default.
    live_outreach_enabled: bool = False
    # Kept as an alias so Phase 1 env files setting ENABLE_REAL_OUTREACH do not break.
    enable_real_outreach: bool = False

    # Server
    host: str = "0.0.0.0"
    port: int = Field(default=8000, ge=1, le=65535)

    # Database
    database_url: str = Field(
        default="postgresql+psycopg://postgres:postgres@localhost:5432/voiceflow_ai",
        description="PostgreSQL SQLAlchemy connection URL.",
    )
    test_database_url: str | None = Field(
        default=None,
        description="Optional isolated PostgreSQL database URL for tests.",
    )
    db_pool_size: int = Field(default=5, ge=1, le=50)
    db_max_overflow: int = Field(default=10, ge=0, le=50)
    db_pool_timeout_seconds: int = Field(default=30, ge=1, le=120)
    db_echo: bool = False

    # CORS (comma-separated string or JSON list via env)
    cors_origins: str = "http://localhost:3000,http://localhost:5173"

    # Authentication (optional in local dev/test, required in staging/production)
    app_api_key: SecretStr | None = None

    # Telephony & Webhooks (Phase 2)
    telephony_provider: TelephonyProviderType = "mock"
    public_webhook_base_url: str | None = None
    webhook_signature_validation: bool = True
    trusted_proxy_headers: bool = False
    authorized_test_numbers: str = ""

    # Twilio credentials (optional in DEMO_MODE; required when live Twilio mode is active)
    twilio_account_sid: str | None = None
    twilio_auth_token: SecretStr | None = None
    twilio_phone_number: str | None = None
    twilio_messaging_service_sid: str | None = None

    # LLM & AI Agent Settings (Phase 3 — Mock mode requires zero credentials)
    llm_provider: LLMProviderType = "mock"
    openai_api_key: SecretStr | None = None
    openai_model: str = "gpt-4o-mini"
    llm_timeout_seconds: float = Field(default=20.0, ge=1.0, le=120.0)
    llm_max_output_tokens: int = Field(default=500, ge=50, le=4000)
    llm_max_context_tokens: int = Field(default=3000, ge=256, le=32000)
    llm_max_retries: int = Field(default=2, ge=0, le=5)

    # Real-Time Voice Agent (Selected provider: Retell AI; Twilio IVR stays fallback)
    voice_provider: VoiceProviderType = "mock"
    voice_agent_enabled: bool = False
    retell_api_key: SecretStr | None = None
    retell_agent_id: str | None = None

    # CRM Integration (Phase 4 — Mock mode works without credentials)
    crm_provider: str | None = None
    crm_provider_name: CRMProviderType = "mock"
    crm_sync_enabled: bool = True
    hubspot_access_token: SecretStr | None = None
    hubspot_base_url: str = "https://api.hubapi.com"
    crm_api_base_url: str | None = None
    crm_api_key: SecretStr | None = None

    # Calendar / Callback Scheduling (local PostgreSQL baseline; Google optional)
    calendar_provider: CalendarProviderType = "local"
    google_calendar_id: str | None = None
    google_calendar_credentials_path: str | None = None
    default_agency_timezone: str = "America/New_York"

    # Automated Follow-up Sequences (disabled by default)
    follow_up_enabled: bool = False
    follow_up_max_attempts: int = Field(default=3, ge=1, le=20)
    follow_up_max_duration_days: int = Field(default=14, ge=1, le=90)
    follow_up_quiet_hours_start: int = Field(default=20, ge=0, le=23)
    follow_up_quiet_hours_end: int = Field(default=9, ge=0, le=23)

    # Outbox Worker settings
    worker_poll_interval_seconds: float = Field(default=1.0, gt=0.05, le=60.0)
    worker_lease_seconds: int = Field(default=60, ge=5, le=600)
    worker_max_attempts: int = Field(default=5, ge=1, le=20)
    worker_backoff_base_seconds: float = Field(default=2.0, ge=0.1, le=60.0)

    @field_validator("database_url", "test_database_url")
    @classmethod
    def validate_postgres_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned.startswith(_ALLOWED_DB_SCHEMES):
            raise ValueError(
                f"Database URL must use a PostgreSQL scheme ({', '.join(_ALLOWED_DB_SCHEMES)})."
            )
        return cleaned

    @field_validator("database_url")
    @classmethod
    def normalize_psycopg_driver(cls, value: str) -> str:
        if value.startswith("postgres://"):
            return value.replace("postgres://", "postgresql+psycopg://", 1)
        if value.startswith("postgresql://"):
            return value.replace("postgresql://", "postgresql+psycopg://", 1)
        return value

    @field_validator(
        "app_api_key",
        "twilio_auth_token",
        "openai_api_key",
        "retell_api_key",
        "hubspot_access_token",
        "crm_api_key",
        mode="before",
    )
    @classmethod
    def blank_secret_to_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator(
        "twilio_account_sid",
        "twilio_phone_number",
        "twilio_messaging_service_sid",
        "retell_agent_id",
        mode="before",
    )
    @classmethod
    def blank_str_to_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("public_webhook_base_url")
    @classmethod
    def validate_webhook_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            return None
        if not (cleaned.startswith("https://") or cleaned.startswith("http://")):
            raise ValueError("PUBLIC_WEBHOOK_BASE_URL must start with http:// or https://.")
        return cleaned.rstrip("/")

    @property
    def cors_origins_list(self) -> list[str]:
        raw = self.cors_origins.strip()
        if not raw:
            return []
        if raw.startswith("["):
            parsed = json.loads(raw)
            if not isinstance(parsed, list):
                raise ValueError("CORS_ORIGINS JSON value must be a list of strings.")
            return [str(item).strip() for item in parsed if str(item).strip()]
        return [item.strip() for item in raw.split(",") if item.strip()]

    @property
    def authorized_test_numbers_set(self) -> frozenset[str]:
        raw = self.authorized_test_numbers.strip()
        if not raw:
            return frozenset()
        items = json.loads(raw) if raw.startswith("[") else raw.split(",")
        normalized: set[str] = set()
        for item in items:
            candidate = str(item).strip()
            if candidate:
                normalized.add(normalize_phone_number(candidate))
        return frozenset(normalized)

    @property
    def is_live_telephony(self) -> bool:
        return (not self.demo_mode) and self.telephony_provider == "twilio"

    @property
    def effective_live_outreach_enabled(self) -> bool:
        return self.live_outreach_enabled or self.enable_real_outreach

    @model_validator(mode="after")
    def validate_mode_and_security_safeguards(self) -> Settings:
        if self.db_echo and self.app_env in ("staging", "production"):
            raise ValueError("DB_ECHO must be false in staging and production environments.")

        origins = self.cors_origins_list
        if self.app_env in ("staging", "production"):
            if "*" in origins:
                raise ValueError("Wildcard '*' CORS origin is forbidden in staging/production.")
            if self.app_api_key is None or len(self.app_api_key.get_secret_value()) < 16:
                raise ValueError(
                    "APP_API_KEY (minimum 16 characters) is required in staging and production."
                )

        # Reject conflicting live/demo configuration.
        if self.demo_mode and self.telephony_provider == "twilio":
            raise ValueError(
                "Conflicting configuration: TELEPHONY_PROVIDER=twilio requires DEMO_MODE=false."
            )
        if self.demo_mode and self.effective_live_outreach_enabled:
            raise ValueError(
                "Conflicting configuration: LIVE_OUTREACH_ENABLED=true is forbidden "
                "when DEMO_MODE=true."
            )

        # Validate live Twilio configuration strictly.
        if self.is_live_telephony:
            if not self.webhook_signature_validation:
                raise ValueError(
                    "WEBHOOK_SIGNATURE_VALIDATION must remain true in live Twilio mode."
                )
            if not self.twilio_account_sid or not self.twilio_account_sid.startswith("AC"):
                raise ValueError(
                    "Valid TWILIO_ACCOUNT_SID (starting with 'AC') is required in live mode."
                )
            if self.twilio_auth_token is None:
                raise ValueError("TWILIO_AUTH_TOKEN is required in live Twilio mode.")
            if not self.twilio_phone_number and not self.twilio_messaging_service_sid:
                raise ValueError(
                    "TWILIO_PHONE_NUMBER or TWILIO_MESSAGING_SERVICE_SID is required in live mode."
                )
            if self.twilio_phone_number:
                self.twilio_phone_number = normalize_phone_number(self.twilio_phone_number)
            if not self.public_webhook_base_url or not self.public_webhook_base_url.startswith(
                "https://"
            ):
                raise ValueError(
                    "PUBLIC_WEBHOOK_BASE_URL (https://) is required in live Twilio mode."
                )

        # Validate live OpenAI configuration strictly.
        if self.llm_provider == "openai":
            if self.openai_api_key is None:
                raise ValueError("OPENAI_API_KEY is required when LLM_PROVIDER=openai.")
            if not self.openai_model.strip():
                raise ValueError("OPENAI_MODEL must not be empty when LLM_PROVIDER=openai.")

        # Validate live Retell AI voice agent configuration strictly.
        if self.voice_provider == "retell" and self.voice_agent_enabled:
            if self.retell_api_key is None:
                raise ValueError(
                    "RETELL_API_KEY is required when VOICE_PROVIDER=retell and enabled."
                )
            if not self.retell_agent_id:
                raise ValueError(
                    "RETELL_AGENT_ID is required when VOICE_PROVIDER=retell and enabled."
                )

        # Validate live HubSpot CRM configuration strictly.
        if self.crm_provider == "hubspot":
            self.crm_provider_name = "hubspot"
        if self.crm_provider_name == "hubspot" and self.hubspot_access_token is None:
            raise ValueError("HUBSPOT_ACCESS_TOKEN is required when CRM_PROVIDER=hubspot.")

        # Validate Google Calendar configuration when explicitly selected.
        if self.calendar_provider == "google" and (
            not self.google_calendar_id or not self.google_calendar_credentials_path
        ):
            raise ValueError(
                "GOOGLE_CALENDAR_ID and GOOGLE_CALENDAR_CREDENTIALS_PATH are required "
                "when CALENDAR_PROVIDER=google."
            )

        # Validate authorized_test_numbers entries eagerly if configured.
        _ = self.authorized_test_numbers_set
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings loaded from the environment."""
    return Settings()
