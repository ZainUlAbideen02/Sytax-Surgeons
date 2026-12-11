from datetime import date, datetime
from typing import Literal
import uuid

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.services.research import validate_https_source_url

OpportunityStatus = Literal["active", "closed", "expired", "unknown"]
VerificationStatus = Literal["unverified", "verified", "needs_review", "conflicting", "rejected"]
ResearchVerificationStatus = Literal["verified", "needs_review", "conflicting", "rejected"]
SourceType = Literal["official", "institution", "secondary"]


class OpportunityCategoryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    slug: str
    name: str
    description: str | None = None
    sort_order: int


class AdminOpportunityCategoryRead(OpportunityCategoryRead):
    is_active: bool
    created_at: datetime


class AdminOpportunityCategoryCreate(BaseModel):
    slug: str = Field(min_length=2, max_length=80, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    name: str = Field(min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    sort_order: int = Field(default=0, ge=0, le=10000)
    is_active: bool = True

    @field_validator("slug", "name")
    @classmethod
    def trim_fields(cls, value: str) -> str:
        return value.strip()


class AdminOpportunityCategoryPatch(BaseModel):
    slug: str | None = Field(default=None, min_length=2, max_length=80, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    name: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    sort_order: int | None = Field(default=None, ge=0, le=10000)
    is_active: bool | None = None

    @field_validator("slug", "name")
    @classmethod
    def trim_fields(cls, value: str | None) -> str | None:
        return value.strip() if value is not None else None

    @model_validator(mode="after")
    def reject_null_required_fields(self):
        for field_name in ("slug", "name", "sort_order", "is_active"):
            if field_name in self.model_fields_set and getattr(self, field_name) is None:
                raise ValueError(f"{field_name} cannot be null")
        return self


class OpportunitySourceInput(BaseModel):
    url: str = Field(min_length=1, max_length=2048)
    title: str | None = Field(default=None, max_length=300)
    source_type: SourceType = "secondary"
    is_official: bool = False
    notes: str | None = Field(default=None, max_length=5000)

    @field_validator("url")
    @classmethod
    def require_https_url(cls, value: str) -> str:
        normalized, _domain = validate_https_source_url(value)
        return normalized

    @model_validator(mode="after")
    def official_label_matches_type(self):
        if self.is_official and self.source_type != "official":
            raise ValueError("Only a source classified as official may be marked official")
        if self.source_type == "official" and not self.is_official:
            raise ValueError("An official source must be explicitly marked official")
        return self


class OpportunitySourceRead(BaseModel):
    id: uuid.UUID
    url: str
    domain: str
    title: str | None = None
    source_type: str
    is_official: bool
    notes: str | None = None
    retrieved_at: datetime | None = None


class OpportunityCreate(BaseModel):
    category_id: uuid.UUID
    title: str = Field(min_length=2, max_length=250)
    organization: str | None = Field(default=None, max_length=250)
    description: str = Field(min_length=1, max_length=20000)
    benefits: list[str] = Field(default_factory=list, max_length=30)
    eligibility: list[str] = Field(default_factory=list, max_length=40)
    required_documents: list[str] = Field(default_factory=list, max_length=40)
    application_procedure: str | None = Field(default=None, max_length=12000)
    application_url: str | None = Field(default=None, max_length=2048)
    publication_date: date | None = None
    opening_date: date | None = None
    deadline: date | None = None
    status: OpportunityStatus = "unknown"
    location_ids: list[uuid.UUID] = Field(default_factory=list, max_length=50)
    sources: list[OpportunitySourceInput] = Field(default_factory=list, max_length=20)

    @field_validator("benefits", "eligibility", "required_documents")
    @classmethod
    def clean_items(cls, values: list[str]) -> list[str]:
        cleaned = [value.strip() for value in values if value and value.strip()]
        if any(len(value) > 1000 for value in cleaned):
            raise ValueError("Each item must be 1000 characters or fewer")
        return cleaned

    @field_validator("organization")
    @classmethod
    def clean_organization(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = " ".join(value.split())
        return value or None

    @field_validator("application_url")
    @classmethod
    def validate_application_url(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        normalized, _domain = validate_https_source_url(value)
        return normalized

    @model_validator(mode="after")
    def unique_locations(self):
        self.location_ids = list(dict.fromkeys(self.location_ids))
        return self


class OpportunityPatch(BaseModel):
    category_id: uuid.UUID | None = None
    title: str | None = Field(default=None, min_length=2, max_length=250)
    organization: str | None = Field(default=None, max_length=250)
    description: str | None = Field(default=None, min_length=1, max_length=20000)
    benefits: list[str] | None = Field(default=None, max_length=30)
    eligibility: list[str] | None = Field(default=None, max_length=40)
    required_documents: list[str] | None = Field(default=None, max_length=40)
    application_procedure: str | None = Field(default=None, max_length=12000)
    application_url: str | None = Field(default=None, max_length=2048)
    publication_date: date | None = None
    opening_date: date | None = None
    deadline: date | None = None
    status: OpportunityStatus | None = None
    location_ids: list[uuid.UUID] | None = Field(default=None, max_length=50)
    sources: list[OpportunitySourceInput] | None = Field(default=None, max_length=20)

    @field_validator("benefits", "eligibility", "required_documents")
    @classmethod
    def clean_items(cls, values: list[str] | None) -> list[str] | None:
        if values is None:
            return None
        cleaned = [value.strip() for value in values if value and value.strip()]
        if any(len(value) > 1000 for value in cleaned):
            raise ValueError("Each item must be 1000 characters or fewer")
        return cleaned

    @field_validator("organization")
    @classmethod
    def clean_organization(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = " ".join(value.split())
        return value or None

    @field_validator("application_url")
    @classmethod
    def validate_application_url(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        normalized, _domain = validate_https_source_url(value)
        return normalized

    @model_validator(mode="after")
    def reject_null_required_values(self):
        for field_name in ("category_id", "title", "description", "benefits", "eligibility", "required_documents", "status", "location_ids", "sources"):
            if field_name in self.model_fields_set and getattr(self, field_name) is None:
                raise ValueError(f"{field_name} cannot be null")
        if self.location_ids is not None:
            self.location_ids = list(dict.fromkeys(self.location_ids))
        return self


class OpportunityRead(BaseModel):
    id: uuid.UUID
    category: OpportunityCategoryRead
    title: str
    organization: str | None = None
    description: str
    benefits: list[str]
    eligibility: list[str]
    required_documents: list[str]
    application_procedure: str | None = None
    application_url: str | None = None
    publication_date: date | None = None
    opening_date: date | None = None
    # `deadline` is the public API's closing-date field for backward compatibility.
    deadline: date | None = None
    status: OpportunityStatus
    verification_status: VerificationStatus
    verified_at: datetime | None = None
    last_verified_at: datetime | None = None
    location_ids: list[uuid.UUID]
    region_names: list[str]
    sources: list[OpportunitySourceRead]
    created_at: datetime
    updated_at: datetime


class OpportunityListResponse(BaseModel):
    items: list[OpportunityRead]
    total: int
    limit: int
    offset: int


class SavedOpportunityListResponse(BaseModel):
    items: list[OpportunityRead]


class VerificationRequest(BaseModel):
    verification_status: ResearchVerificationStatus
    notes: str | None = Field(default=None, max_length=5000)


class VerificationRead(BaseModel):
    id: uuid.UUID
    opportunity_id: uuid.UUID
    verification_status: ResearchVerificationStatus
    verified_by: uuid.UUID | None
    verified_at: datetime
    notes: str | None
    sources: list[OpportunitySourceRead]


class ResearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=1, max_length=300)
    max_results: int = Field(default=5, ge=1, le=10)

    @field_validator("query")
    @classmethod
    def normalize_query(cls, value: str) -> str:
        value = " ".join(value.split())
        if not value:
            raise ValueError("Search query cannot be blank")
        return value


class ResearchCandidateRead(BaseModel):
    title: str
    url: str
    domain: str
    content: str
    score: float
    source_classification: str
    official_domain_candidate: bool
    retrieved_at: datetime
    source_metadata: dict
    potential_conflicts: list[str] = Field(default_factory=list)
    review_status: str = "candidate"
    candidate_id: uuid.UUID | None = None


class ResearchResponse(BaseModel):
    query: str
    retrieved_at: datetime
    items: list[ResearchCandidateRead]


class ResearchCandidateListResponse(BaseModel):
    query: str
    retrieved_at: datetime
    items: list[ResearchCandidateRead]


class OpportunitySavedResponse(BaseModel):
    opportunity_id: uuid.UUID
    saved: bool
