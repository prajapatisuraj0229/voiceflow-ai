"""Lead request and response schemas."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from app.models.enums import InsuranceCategory, LeadStatus, QualificationStatus
from app.utils.datetime_utils import validate_timezone_name
from app.utils.phone import normalize_phone_number


class LeadCreate(BaseModel):
    """Payload to register a new insurance lead."""

    full_name: str = Field(min_length=1, max_length=200)
    phone_number: str = Field(min_length=7, max_length=32)
    email: EmailStr | None = None
    insurance_category: InsuranceCategory
    lead_status: LeadStatus = LeadStatus.NEW
    qualification_status: QualificationStatus = QualificationStatus.PENDING
    outreach_consent: bool = False
    opted_out: bool = False
    consent_source: str | None = Field(default=None, max_length=100)
    consent_recorded_at: datetime | None = None
    opted_out_at: datetime | None = None
    timezone: str = Field(default="UTC", max_length=64)

    @field_validator("full_name")
    @classmethod
    def strip_full_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("full_name must not be blank.")
        return cleaned

    @field_validator("phone_number")
    @classmethod
    def validate_phone(cls, value: str) -> str:
        return normalize_phone_number(value)

    @field_validator("timezone")
    @classmethod
    def validate_tz(cls, value: str) -> str:
        return validate_timezone_name(value)

    @field_validator("consent_source")
    @classmethod
    def strip_consent_source(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @field_validator("consent_recorded_at", "opted_out_at")
    @classmethod
    def require_tz_aware(cls, value: datetime | None) -> datetime | None:
        if value is not None and (value.tzinfo is None or value.utcoffset() is None):
            raise ValueError("Timestamps must include timezone information.")
        return value

    @model_validator(mode="after")
    def validate_consent_consistency(self) -> LeadCreate:
        if self.consent_source and not self.outreach_consent:
            raise ValueError("consent_source requires outreach_consent=true.")
        return self


class LeadUpdate(BaseModel):
    """Partial update payload for an existing lead."""

    full_name: str | None = Field(default=None, min_length=1, max_length=200)
    phone_number: str | None = Field(default=None, min_length=7, max_length=32)
    email: EmailStr | None = None
    insurance_category: InsuranceCategory | None = None
    lead_status: LeadStatus | None = None
    qualification_status: QualificationStatus | None = None
    outreach_consent: bool | None = None
    opted_out: bool | None = None
    consent_source: str | None = Field(default=None, max_length=100)
    consent_recorded_at: datetime | None = None
    opted_out_at: datetime | None = None
    timezone: str | None = Field(default=None, max_length=64)

    @field_validator("full_name")
    @classmethod
    def strip_full_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("full_name must not be blank.")
        return cleaned

    @field_validator("phone_number")
    @classmethod
    def validate_phone(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return normalize_phone_number(value)

    @field_validator("timezone")
    @classmethod
    def validate_tz(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return validate_timezone_name(value)

    @field_validator("consent_recorded_at", "opted_out_at")
    @classmethod
    def require_tz_aware(cls, value: datetime | None) -> datetime | None:
        if value is not None and (value.tzinfo is None or value.utcoffset() is None):
            raise ValueError("Timestamps must include timezone information.")
        return value


class LeadRead(BaseModel):
    """Serialized lead resource."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    full_name: str
    phone_number: str
    email: str | None
    insurance_category: InsuranceCategory
    lead_status: LeadStatus
    qualification_status: QualificationStatus
    outreach_consent: bool
    opted_out: bool
    consent_source: str | None
    consent_recorded_at: datetime | None
    opted_out_at: datetime | None
    timezone: str
    created_at: datetime
    updated_at: datetime
