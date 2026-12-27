"""Common pagination and error schemas."""

from __future__ import annotations

from pydantic import BaseModel, Field


class PageMeta(BaseModel):
    """Pagination metadata returned with collection endpoints."""

    total: int = Field(ge=0)
    limit: int = Field(ge=1)
    offset: int = Field(ge=0)
    has_more: bool


class PaginatedResponse[T](BaseModel):
    """Standard paginated collection response envelope."""

    items: list[T]
    meta: PageMeta
