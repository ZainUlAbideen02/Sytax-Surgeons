from datetime import datetime, timezone
import logging
import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.dependencies import current_user, is_account_deletion_blocked
from app.models import Document, DocumentExtraction, User
from app.schemas import (
    DocumentExtractionRead,
    DocumentExtractionUpdate,
    DocumentRead,
    DocumentSignedUrlResponse,
    DocumentUploadResponse,
)
from app.services.audit import record_audit_event
from app.services.ocr import OCRProcessingError, extract_document_text
from app.services.rate_limit import enforce_daily_quota, enforce_rate_limit
from app.services.storage import (
    FileValidationError,
    StorageError,
    SupabaseStorageService,
    generate_storage_path,
    validate_upload_file,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/documents", tags=["documents"])


def _to_document_read(doc: Document) -> DocumentRead:
    meta = doc.ocr_metadata or {}
    return DocumentRead(
        id=doc.id,
        original_filename=doc.original_filename,
        mime_type=doc.mime_type,
        file_size=doc.file_size,
        processing_status=doc.processing_status,
        detected_language=doc.detected_language,
        extracted_text=doc.extracted_text,
        ocr_engine=doc.ocr_engine,
        ocr_confidence=doc.ocr_confidence,
        low_confidence=bool(meta.get("low_confidence", False)),
        ocr_metadata=doc.ocr_metadata,
        error_message=doc.error_message,
        processed_at=doc.processed_at,
        created_at=doc.created_at,
        updated_at=doc.updated_at,
    )


def _to_extraction_read(ext: DocumentExtraction) -> DocumentExtractionRead:
    meta = ext.extraction_metadata or {}
    effective = ext.reviewed_text if ext.reviewed_text is not None else ext.raw_text
    return DocumentExtractionRead(
        id=ext.id,
        document_id=ext.document_id,
        raw_text=ext.raw_text,
        reviewed_text=ext.reviewed_text,
        effective_text=effective,
        is_user_edited=ext.is_user_edited,
        detected_language=ext.detected_language,
        ocr_engine=ext.ocr_engine,
        confidence=ext.confidence,
        low_confidence=bool(meta.get("low_confidence", False)),
        page_count=ext.page_count,
        processing_status=ext.processing_status,
        extraction_metadata=ext.extraction_metadata,
        error_message=ext.error_message,
        started_at=ext.started_at,
        completed_at=ext.completed_at,
        created_at=ext.created_at,
        updated_at=ext.updated_at,
    )


def _get_owned_document(db: Session, document_id: uuid.UUID, user_id: uuid.UUID) -> Document:
    doc = db.scalar(
        select(Document).where(Document.id == document_id, Document.user_id == user_id)
    )
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    return doc


@router.post("/upload", response_model=DocumentUploadResponse, status_code=status.HTTP_201_CREATED)
async def upload_document(
    file: UploadFile = File(...),
    language_hint: str | None = Form(default=None),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> DocumentUploadResponse:
    settings = get_settings()
    enforce_rate_limit("upload", str(user.id), limit=settings.rate_limit_requests_per_minute)
    enforce_daily_quota("upload", str(user.id), limit=settings.upload_daily_limit)

    raw_bytes = await file.read(settings.max_upload_bytes + 1)
    if len(raw_bytes) > settings.max_upload_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds the maximum limit of {settings.max_upload_size_mb} MB.",
        )

    try:
        validated = validate_upload_file(
            filename=file.filename,
            declared_content_type=file.content_type,
            data=raw_bytes,
            settings=settings,
        )
    except FileValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    # Recheck after the potentially slow upload-body read/validation. A request that
    # authenticated just before account deletion began must not start a late Storage write.
    if user.supabase_user_id and is_account_deletion_blocked(db, user.supabase_user_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account deletion is in progress or this account has been deleted.",
        )

    storage = SupabaseStorageService(settings)
    storage_path = generate_storage_path(user.id, validated.extension)

    try:
        storage.upload_bytes(storage_path, validated.data, validated.mime_type)
    except StorageError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc

    started_at = datetime.now(timezone.utc)
    doc = Document(
        user_id=user.id,
        original_filename=validated.original_filename,
        storage_bucket=storage.bucket,
        storage_path=storage_path,
        mime_type=validated.mime_type,
        file_size=validated.file_size,
        sha256_checksum=validated.sha256_checksum,
        processing_status="extracting",
    )
    db.add(doc)
    db.flush()

    extraction = DocumentExtraction(
        document_id=doc.id,
        user_id=user.id,
        page_count=validated.page_count,
        processing_status="extracting",
        started_at=started_at,
    )
    db.add(extraction)
    record_audit_event(
        db,
        "document.uploaded",
        user_id=user.id,
        resource_type="document",
        resource_id=str(doc.id),
        metadata={"mime_type": validated.mime_type, "file_size": validated.file_size},
    )
    db.commit()

    try:
        ocr_result = extract_document_text(
            data=validated.data,
            mime_type=validated.mime_type,
            language_hint=language_hint,
            settings=settings,
        )
        completed_at = datetime.now(timezone.utc)

        doc.processing_status = "completed"
        doc.detected_language = ocr_result.detected_language
        doc.extracted_text = ocr_result.text
        doc.ocr_engine = ocr_result.ocr_engine
        doc.ocr_confidence = ocr_result.confidence
        doc.ocr_metadata = ocr_result.metadata
        doc.error_message = None
        doc.processed_at = completed_at

        extraction.raw_text = ocr_result.text
        extraction.detected_language = ocr_result.detected_language
        extraction.ocr_engine = ocr_result.ocr_engine
        extraction.confidence = ocr_result.confidence
        extraction.page_count = ocr_result.page_count
        extraction.processing_status = "completed"
        extraction.extraction_metadata = ocr_result.metadata
        extraction.error_message = None
        extraction.completed_at = completed_at

        record_audit_event(
            db,
            "document.extracted",
            user_id=user.id,
            resource_type="document",
            resource_id=str(doc.id),
            metadata={
                "ocr_engine": ocr_result.ocr_engine,
                "detected_language": ocr_result.detected_language,
                "low_confidence": ocr_result.low_confidence,
                "page_count": ocr_result.page_count,
            },
        )
        db.commit()
        db.refresh(doc)
        db.refresh(extraction)
    except OCRProcessingError as exc:
        logger.warning("OCR processing error for document %s: %s", doc.id, exc)
        failed_at = datetime.now(timezone.utc)
        doc.processing_status = "failed"
        doc.error_message = str(exc)[:500]
        doc.processed_at = failed_at
        extraction.processing_status = "failed"
        extraction.error_message = str(exc)[:500]
        extraction.completed_at = failed_at
        db.commit()
        db.refresh(doc)
        db.refresh(extraction)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Unexpected extraction error for document %s: %s", doc.id, type(exc).__name__)
        failed_at = datetime.now(timezone.utc)
        safe_msg = "Document text extraction failed. You can retry or paste the text manually."
        doc.processing_status = "failed"
        doc.error_message = safe_msg
        doc.processed_at = failed_at
        extraction.processing_status = "failed"
        extraction.error_message = safe_msg
        extraction.completed_at = failed_at
        db.commit()
        db.refresh(doc)
        db.refresh(extraction)

    return DocumentUploadResponse(
        document=_to_document_read(doc),
        extraction=_to_extraction_read(extraction),
    )


@router.get("", response_model=list[DocumentRead])
def list_documents(
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[DocumentRead]:
    docs = list(
        db.scalars(
            select(Document)
            .where(Document.user_id == user.id)
            .order_by(Document.created_at.desc())
            .limit(50)
        )
    )
    return [_to_document_read(d) for d in docs]


@router.get("/{document_id}", response_model=DocumentRead)
def get_document(
    document_id: uuid.UUID,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> DocumentRead:
    doc = _get_owned_document(db, document_id, user.id)
    return _to_document_read(doc)


@router.get("/{document_id}/download-url", response_model=DocumentSignedUrlResponse)
def get_document_download_url(
    document_id: uuid.UUID,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> DocumentSignedUrlResponse:
    doc = _get_owned_document(db, document_id, user.id)
    settings = get_settings()
    storage = SupabaseStorageService(settings)
    try:
        signed_url = storage.create_signed_url(doc.storage_path)
    except StorageError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    return DocumentSignedUrlResponse(
        document_id=doc.id,
        signed_url=signed_url,
        expires_in_seconds=settings.supabase_signed_url_ttl_seconds,
    )


@router.get("/{document_id}/content")
def get_document_content(
    document_id: uuid.UUID,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> Response:
    doc = _get_owned_document(db, document_id, user.id)
    storage = SupabaseStorageService()
    try:
        content = storage.download_bytes(doc.storage_path)
    except StorageError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc

    return Response(
        content=content,
        media_type=doc.mime_type,
        headers={
            "Content-Disposition": f'inline; filename="{doc.original_filename}"',
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/{document_id}/extraction", response_model=DocumentExtractionRead)
def get_document_extraction(
    document_id: uuid.UUID,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> DocumentExtractionRead:
    doc = _get_owned_document(db, document_id, user.id)
    if not doc.extractions:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Extraction not found")
    return _to_extraction_read(doc.extractions[0])


@router.put("/{document_id}/extraction", response_model=DocumentExtractionRead)
def update_document_extraction(
    document_id: uuid.UUID,
    payload: DocumentExtractionUpdate,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> DocumentExtractionRead:
    doc = _get_owned_document(db, document_id, user.id)
    if not doc.extractions:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Extraction not found")

    ext = doc.extractions[0]
    cleaned_text = payload.reviewed_text.strip()
    ext.reviewed_text = cleaned_text
    ext.is_user_edited = True
    doc.extracted_text = cleaned_text
    if doc.processing_status == "failed" and cleaned_text:
        doc.processing_status = "completed"
        ext.processing_status = "completed"
        doc.error_message = None
        ext.error_message = None

    record_audit_event(
        db,
        "document.extraction_edited",
        user_id=user.id,
        resource_type="document",
        resource_id=str(doc.id),
        metadata={"text_length": len(cleaned_text)},
    )
    db.commit()
    db.refresh(ext)
    return _to_extraction_read(ext)


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(
    document_id: uuid.UUID,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> Response:
    doc = _get_owned_document(db, document_id, user.id)
    storage = SupabaseStorageService()
    try:
        storage.delete_object(doc.storage_path)
    except StorageError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc

    doc_id_str = str(doc.id)
    db.delete(doc)
    record_audit_event(
        db,
        "document.deleted",
        user_id=user.id,
        resource_type="document",
        resource_id=doc_id_str,
        metadata={},
    )
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
