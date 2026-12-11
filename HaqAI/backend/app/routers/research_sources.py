from datetime import datetime, timezone
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import require_roles
from app.ingestion_models import ResearchIngestionLog, ResearchSourceRegistry
from app.ingestion_schemas import (
    IngestionLogListResponse,
    IngestionLogRead,
    ResearchSourceCreate,
    ResearchSourceListResponse,
    ResearchSourcePatch,
    ResearchSourceRead,
)
from app.models import Location, User, UserRole
from app.opportunity_models import OpportunityCategory
from app.services.audit import record_audit_event
from app.services.ingestion import new_ingestion_log, record_queue_failure, utc_now
from app.services.research import normalize_search_domain


router = APIRouter(tags=["admin research sources"])
admin_user = require_roles(UserRole.admin, UserRole.super_admin)


def _source_or_404(db: Session, source_id: uuid.UUID) -> ResearchSourceRegistry:
    source = db.get(ResearchSourceRegistry, source_id)
    if source is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Research source not found")
    return source


def _validate_relations(
    db: Session,
    *,
    category_id: uuid.UUID | None,
    location_id: uuid.UUID | None,
) -> None:
    if category_id is not None:
        category = db.get(OpportunityCategory, category_id)
        if category is None or not category.is_active:
            raise HTTPException(status_code=422, detail="Opportunity category is unavailable")
    if location_id is not None and db.get(Location, location_id) is None:
        raise HTTPException(status_code=422, detail="Location is unavailable")


def _log_read(db: Session, log: ResearchIngestionLog) -> IngestionLogRead:
    return IngestionLogRead(
        id=log.id,
        source_id=log.source_id,
        requested_by=log.requested_by,
        task_id=log.task_id,
        query=log.query_snapshot,
        domain=log.domain_snapshot,
        max_results=log.max_results,
        trigger_type=log.trigger_type,
        status=log.status,
        attempt_count=log.attempt_count,
        scheduled_for=log.scheduled_for,
        started_at=log.started_at,
        finished_at=log.finished_at,
        results_found=log.results_found,
        candidates_created=log.candidates_created,
        duplicates_skipped=log.duplicates_skipped,
        out_of_scope_skipped=log.out_of_scope_skipped,
        error_summary=log.error_summary,
        error_code=log.error_code,
        created_at=log.created_at,
    )


@router.get("/admin/research-sources", response_model=ResearchSourceListResponse)
def list_research_sources(
    enabled: bool | None = None,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    _admin: User = Depends(admin_user),
    db: Session = Depends(get_db),
):
    filters = []
    if enabled is not None:
        filters.append(ResearchSourceRegistry.enabled.is_(enabled))
    total = db.scalar(select(func.count()).select_from(ResearchSourceRegistry).where(*filters)) or 0
    items = list(
        db.scalars(
            select(ResearchSourceRegistry)
            .where(*filters)
            .order_by(ResearchSourceRegistry.name, ResearchSourceRegistry.id)
            .limit(limit)
            .offset(offset)
        )
    )
    return ResearchSourceListResponse(items=items, total=total, limit=limit, offset=offset)


@router.post(
    "/admin/research-sources",
    response_model=ResearchSourceRead,
    status_code=status.HTTP_201_CREATED,
)
def create_research_source(
    payload: ResearchSourceCreate,
    _admin: User = Depends(admin_user),
    db: Session = Depends(get_db),
):
    _validate_relations(db, category_id=payload.category_id, location_id=payload.location_id)
    _base_url, domain = normalize_source_url(payload.base_url)
    now = utc_now()
    source = ResearchSourceRegistry(
        slug=payload.slug,
        name=payload.name,
        base_url=payload.base_url,
        domain=domain,
        query=payload.query,
        category_id=payload.category_id,
        location_id=payload.location_id,
        enabled=payload.enabled,
        interval_minutes=payload.interval_minutes,
        max_results=payload.max_results,
        next_run_at=now if payload.enabled else None,
        created_by=_admin.id,
        updated_by=_admin.id,
    )
    db.add(source)
    try:
        db.flush()
        record_audit_event(
            db,
            "research_source.created",
            user_id=_admin.id,
            resource_type="research_source",
            resource_id=source.id,
            metadata={"slug": source.slug, "enabled": source.enabled, "domain": source.domain},
        )
        db.commit()
        db.refresh(source)
        return source
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Research source slug already exists") from exc


@router.get("/admin/research-sources/{source_id}", response_model=ResearchSourceRead)
def get_research_source(
    source_id: uuid.UUID,
    _admin: User = Depends(admin_user),
    db: Session = Depends(get_db),
):
    return _source_or_404(db, source_id)


@router.patch("/admin/research-sources/{source_id}", response_model=ResearchSourceRead)
def update_research_source(
    source_id: uuid.UUID,
    payload: ResearchSourcePatch,
    _admin: User = Depends(admin_user),
    db: Session = Depends(get_db),
):
    source = _source_or_404(db, source_id)
    changes = payload.model_dump(exclude_unset=True)
    if "base_url" in changes:
        _normalized, domain = normalize_source_url(changes["base_url"])
        source.domain = domain
    _validate_relations(
        db,
        category_id=changes.get("category_id", source.category_id),
        location_id=changes.get("location_id", source.location_id),
    )
    for field, value in changes.items():
        setattr(source, field, value)
    if "enabled" in changes:
        source.next_run_at = utc_now() if source.enabled else None
    elif source.enabled and any(key in changes for key in ("query", "base_url", "interval_minutes", "max_results")):
        source.next_run_at = utc_now()
    source.updated_by = _admin.id
    source.updated_at = datetime.now(timezone.utc)
    try:
        record_audit_event(
            db,
            "research_source.updated",
            user_id=_admin.id,
            resource_type="research_source",
            resource_id=source.id,
            metadata={"fields": sorted(changes)},
        )
        db.commit()
        db.refresh(source)
        return source
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Research source slug already exists") from exc


@router.delete("/admin/research-sources/{source_id}", response_model=ResearchSourceRead)
def disable_research_source(
    source_id: uuid.UUID,
    _admin: User = Depends(admin_user),
    db: Session = Depends(get_db),
):
    source = _source_or_404(db, source_id)
    source.enabled = False
    source.next_run_at = None
    source.updated_by = _admin.id
    source.updated_at = datetime.now(timezone.utc)
    record_audit_event(
        db,
        "research_source.disabled",
        user_id=_admin.id,
        resource_type="research_source",
        resource_id=source.id,
        metadata={"slug": source.slug},
    )
    db.commit()
    db.refresh(source)
    return source


@router.post(
    "/admin/research-sources/{source_id}/refresh",
    response_model=IngestionLogRead,
    status_code=status.HTTP_202_ACCEPTED,
)
def refresh_research_source(
    source_id: uuid.UUID,
    _admin: User = Depends(admin_user),
    db: Session = Depends(get_db),
):
    source = _source_or_404(db, source_id)
    log = new_ingestion_log(source, trigger_type="manual", requested_by=_admin.id)
    db.add(log)
    db.flush()
    record_audit_event(
        db,
        "research_source.refresh_requested",
        user_id=_admin.id,
        resource_type="research_ingestion_log",
        resource_id=log.id,
        metadata={"source_id": str(source.id), "domain": source.domain},
    )
    db.commit()
    db.refresh(log)
    try:
        from app.tasks.ingestion import process_research_ingestion

        result = process_research_ingestion.delay(str(log.id))
        log.task_id = (getattr(result, "id", None) or "")[:255] or None
        db.commit()
        db.refresh(log)
    except Exception as exc:  # noqa: BLE001
        record_queue_failure(db, log.id)
        db.refresh(log)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"message": "Ingestion worker is unavailable", "log": _log_read(db, log).model_dump(mode="json")},
        ) from exc
    return _log_read(db, log)


@router.get(
    "/admin/research-sources/{source_id}/logs",
    response_model=IngestionLogListResponse,
)
def list_research_source_logs(
    source_id: uuid.UUID,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    _admin: User = Depends(admin_user),
    db: Session = Depends(get_db),
):
    _source_or_404(db, source_id)
    count_filter = ResearchIngestionLog.source_id == source_id
    total = db.scalar(
        select(func.count()).select_from(ResearchIngestionLog).where(count_filter)
    ) or 0
    logs = list(
        db.scalars(
            select(ResearchIngestionLog)
            .where(count_filter)
            .order_by(ResearchIngestionLog.created_at.desc(), ResearchIngestionLog.id.desc())
            .limit(limit)
            .offset(offset)
        )
    )
    return IngestionLogListResponse(
        items=[_log_read(db, log) for log in logs], total=total, limit=limit, offset=offset
    )


@router.get("/admin/research-ingestion-logs/{log_id}", response_model=IngestionLogRead)
def get_research_ingestion_log(
    log_id: uuid.UUID,
    _admin: User = Depends(admin_user),
    db: Session = Depends(get_db),
):
    log = db.get(ResearchIngestionLog, log_id)
    if log is None:
        raise HTTPException(status_code=404, detail="Research ingestion log not found")
    return _log_read(db, log)


def normalize_source_url(value: str) -> tuple[str, str]:
    from app.services.research import validate_https_source_url

    normalized, host = validate_https_source_url(value)
    return normalized, normalize_search_domain(host)
