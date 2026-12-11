from datetime import datetime
from enum import Enum
import uuid

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class Role(str, Enum):
    citizen = "citizen"
    admin = "admin"
    super_admin = "super_admin"


class LanguageCode(str, Enum):
    ur = "ur"
    ps = "ps"
    en = "en"


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    supabase_user_id: uuid.UUID | None = None
    email: EmailStr | None = None
    role: Role
    display_name: str | None = None
    preferred_language: str = "ur"
    avatar_url: str | None = None
    location_id: uuid.UUID | None = None
    location_name: str | None = None


class ProfileUpdate(BaseModel):
    display_name: str | None = Field(default=None, max_length=120)
    preferred_language: LanguageCode | None = None


class LocationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    code: str
    kind: str
    parent_id: uuid.UUID | None = None


class LocationUpdate(BaseModel):
    location_id: uuid.UUID


class DocumentExtractionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    document_id: uuid.UUID
    raw_text: str | None = None
    reviewed_text: str | None = None
    effective_text: str | None = None
    is_user_edited: bool = False
    detected_language: str | None = None
    ocr_engine: str | None = None
    confidence: float | None = None
    low_confidence: bool = False
    page_count: int | None = None
    processing_status: str
    extraction_metadata: dict | None = None
    error_message: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class DocumentExtractionUpdate(BaseModel):
    reviewed_text: str = Field(min_length=1, max_length=50000)


class DocumentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    original_filename: str
    mime_type: str
    file_size: int
    processing_status: str
    detected_language: str | None = None
    extracted_text: str | None = None
    ocr_engine: str | None = None
    ocr_confidence: float | None = None
    low_confidence: bool = False
    ocr_metadata: dict | None = None
    error_message: str | None = None
    processed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class DocumentUploadResponse(BaseModel):
    document: DocumentRead
    extraction: DocumentExtractionRead


class DocumentSignedUrlResponse(BaseModel):
    document_id: uuid.UUID
    signed_url: str
    expires_in_seconds: int


class AskDastakStructuredResponse(BaseModel):
    document_type: str | None = None
    detected_language: str | None = None
    summary: str
    what_it_means: str
    department: str | None = None
    benefits: list[str] = Field(default_factory=list)
    eligibility: list[str] = Field(default_factory=list)
    geographic_scope: str | None = None
    required_documents: list[str] = Field(default_factory=list)
    application_method: str | None = None
    application_steps: list[str] = Field(default_factory=list)
    deadline: str | None = None
    official_links: list[str] = Field(default_factory=list)
    important_warnings: list[str] = Field(default_factory=list)
    uncertainties: list[str] = Field(default_factory=list)
    next_steps: list[str] = Field(default_factory=list)
    extracted_facts: list[str] = Field(default_factory=list)
    ai_inferred_notes: list[str] = Field(default_factory=list)


class AssistantChatRequest(BaseModel):
    conversation_id: uuid.UUID | None = None
    document_id: uuid.UUID | None = None
    question: str | None = Field(default=None, max_length=12000)
    pasted_text: str | None = Field(default=None, max_length=30000)
    input_source: str = Field(default="text", pattern="^(text|sms|document|document_plus_question)$")
    preferred_language: LanguageCode = LanguageCode.ur


class DocumentAnalysisRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    document_id: uuid.UUID | None = None
    conversation_id: uuid.UUID | None = None
    input_source: str
    response_language: str
    structured_response: AskDastakStructuredResponse | None = None
    model_name: str | None = None
    provider_name: str | None = None
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None
    estimated_cost_usd: float | None = None
    processing_status: str
    error_message: str | None = None
    created_at: datetime


class ChatMessageRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    conversation_id: uuid.UUID
    role: str
    content: str
    document_id: uuid.UUID | None = None
    analysis_id: uuid.UUID | None = None
    analysis: DocumentAnalysisRead | None = None
    created_at: datetime


class ChatConversationSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    preferred_language: str
    document_id: uuid.UUID | None = None
    created_at: datetime
    updated_at: datetime


class ChatConversationDetail(ChatConversationSummary):
    messages: list[ChatMessageRead] = Field(default_factory=list)


class AssistantChatResponse(BaseModel):
    conversation_id: uuid.UUID
    user_message: ChatMessageRead
    assistant_message: ChatMessageRead
    analysis: DocumentAnalysisRead
    pii_redacted_categories: list[str] = Field(default_factory=list)


class ReadinessCheckResponse(BaseModel):
    status: str
    service: str
    checks: dict[str, dict[str, str | bool | None]]
