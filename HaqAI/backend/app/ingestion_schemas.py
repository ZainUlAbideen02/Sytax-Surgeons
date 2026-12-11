from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
import re
import uuid

from app.services.research import validate_https_source_url


def _clean_slug(value: str) -> str:
    value = value.strip().lower()
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", value):
        raise ValueError("Slug must contain lowercase letters, numbers, and hyphens")
    return value


class ResearchSourceCreate(BaseModel):
    slug: str = Field(min_length=2, max_length=80)
    name: str = Field(min_length=2, max_length=160)
    base_url: str = Field(min_length=1, max_length=2048)
    query: str = Field(min_length=1, max_length=300)
    category_id: uuid.UUID | None = None
    location_id: uuid.UUID | None = None
    enabled: bool = False
    interval_minutes: int = Field(default=1440, ge=60, le=10080)
    max_results: int = Field(default=5, ge=1, le=10)

    @field_validator("slug")
    @classmethod
    def validate_slug(cls, value: str) -> str:
        return _clean_slug(value)

    @field_validator("name", "query")
    @classmethod
    def normalize_text(cls, value: str) -> str:
        value = " ".join(value.split())
        if not value:
            raise ValueError("Value cannot be blank")
        return value

    @field_validator("base_url")
    @classmethod
    def require_https_url(cls, value: str) -> str:
        normalized, _domain = validate_https_source_url(value)
        return normalized


class ResearchSourcePatch(BaseModel):
    slug: str | None = Field(default=None, min_length=2, max_length=80)
    name: str | None = Field(default=None, min_length=2, max_length=160)
    base_url: str | None = Field(default=None, min_length=1, max_length=2048)
    query: str | None = Field(default=None, min_length=1, max_length=300)
    category_id: uuid.UUID | None = None
    location_id: uuid.UUID | None = None
    enabled: bool | None = None
    interval_minutes: int | None = Field(default=None, ge=60, le=10080)
    max_results: int | None = Field(default=None, ge=1, le=10)

    @field_validator("slug")
    @classmethod
    def validate_slug(cls, value: str | None) -> str | None:
        return _clean_slug(value) if value is not None else None

    @field_validator("name", "query")
    @classmethod
    def normalize_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = " ".join(value.split())
        if not value:
            raise ValueError("Value cannot be blank")
        return value

    @field_validator("base_url")
    @classmethod
    def require_https_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized, _domain = validate_https_source_url(value)
        return normalized

    @model_validator(mode="after")
    def reject_null_required_fields(self):
        for name in (
            "slug",
            "name",
            "base_url",
            "query",
            "enabled",
            "interval_minutes",
            "max_results",
        ):
            if name in self.model_fields_set and getattr(self, name) is None:
                raise ValueError(f"{name} cannot be null")
        return self


class ResearchSourceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    slug: str
    name: str
    base_url: str
    domain: str
    query: str
    category_id: uuid.UUID | None = None
    location_id: uuid.UUID | None = None
    enabled: bool
    interval_minutes: int
    max_results: int
    next_run_at: datetime | None = None
    last_run_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class ResearchSourceListResponse(BaseModel):
    items: list[ResearchSourceRead]
    total: int
    limit: int
    offset: int


class IngestionLogRead(BaseModel):
    id: uuid.UUID
    source_id: uuid.UUID | None = None
    requested_by: uuid.UUID | None = None
    task_id: str | None = None
    query: str
    domain: str
    max_results: int
    trigger_type: str
    status: str
    attempt_count: int
    scheduled_for: datetime | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    results_found: int
    candidates_created: int
    duplicates_skipped: int
    out_of_scope_skipped: int
    error_summary: str | None = None
    error_code: str | None = None
    created_at: datetime


class IngestionLogListResponse(BaseModel):
    items: list[IngestionLogRead]
    total: int
    limit: int
    offset: int
