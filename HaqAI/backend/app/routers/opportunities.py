from datetime import datetime, timedelta, timezone
import re
import uuid
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import String, exists, func, or_, select, union
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, aliased, selectinload

from app.dependencies import current_user, require_roles
from app.database import get_db
from app.models import Location, LocationKind, User, UserRole
from app.opportunity_models import (
    Opportunity,
    OpportunityCategory,
    OpportunitySource,
    OpportunityVerification,
    ResearchCandidate,
    SavedOpportunity,
    opportunity_locations,
)
from app.opportunity_schemas import (
    OpportunityCategoryRead,
    AdminOpportunityCategoryCreate,
    AdminOpportunityCategoryPatch,
    AdminOpportunityCategoryRead,
    OpportunityCreate,
    OpportunityListResponse,
    OpportunityPatch,
    OpportunityRead,
    OpportunitySavedResponse,
    OpportunitySourceInput,
    OpportunitySourceRead,
    ResearchCandidateListResponse,
    ResearchCandidateRead,
    ResearchRequest,
    ResearchResponse,
    SavedOpportunityListResponse,
    VerificationRead,
    VerificationRequest,
)
from app.services.audit import record_audit_event
from app.services.research import (
    SearchProvider,
    SearchProviderNotConfigured,
    SearchProviderUnavailable,
    SourceCandidate,
    TavilySearchProvider,
    identify_potential_conflicts,
    normalize_query_key,
    validate_https_source_url,
)

router = APIRouter(prefix="/opportunities", tags=["opportunities"])
saved_router = APIRouter(tags=["opportunities"])
admin_router = APIRouter(prefix="/admin/opportunities", tags=["admin opportunities"])
admin_categories_router = APIRouter(
    prefix="/admin/opportunity-categories", tags=["admin opportunity categories"]
)
admin_research_router = APIRouter(prefix="/admin/research", tags=["admin research"])
research_router = APIRouter(prefix="/research", tags=["research"])

admin_user = require_roles(UserRole.admin, UserRole.super_admin)


def get_search_provider() -> SearchProvider:
    return TavilySearchProvider()


def _source_read(source: OpportunitySource) -> OpportunitySourceRead:
    return OpportunitySourceRead(
        id=source.id,
        url=source.url,
        domain=source.domain,
        title=source.title,
        source_type=source.source_type,
        is_official=source.is_official,
        notes=source.notes,
        retrieved_at=source.retrieved_at,
        last_checked_at=source.last_checked_at,
        last_successful_check_at=source.last_successful_check_at,
        change_pending=source.change_pending,
    )


def _opportunity_read(opportunity: Opportunity) -> OpportunityRead:
    return OpportunityRead(
        id=opportunity.id,
        category=OpportunityCategoryRead.model_validate(opportunity.category),
        slug=opportunity.slug,
        title=opportunity.title,
        organization=opportunity.organization,
        description=opportunity.description,
        short_description=opportunity.short_description,
        government_level=opportunity.government_level,
        province=opportunity.province,
        eligible_regions=opportunity.eligible_regions or [],
        target_audience=opportunity.target_audience or [],
        keywords=opportunity.keywords or [],
        funding_type=opportunity.funding_type,
        amount_or_benefit=opportunity.amount_or_benefit,
        benefits=opportunity.benefits or [],
        eligibility=opportunity.eligibility or [],
        required_documents=opportunity.required_documents or [],
        application_procedure=opportunity.application_procedure,
        application_method=opportunity.application_method,
        application_steps=opportunity.application_steps or [],
        application_url=opportunity.application_url,
        information_url=opportunity.information_url,
        official_contact=opportunity.official_contact,
        publication_date=opportunity.publication_date,
        opening_date=opportunity.opening_date,
        deadline=opportunity.deadline,
        status=opportunity.status,
        closing_soon=(
            opportunity.status == "active"
            and opportunity.deadline is not None
            and datetime.now(timezone.utc).date() <= opportunity.deadline
            <= datetime.now(timezone.utc).date() + timedelta(days=7)
        ),
        deadline_passed=(
            opportunity.status == "active"
            and opportunity.deadline is not None
            and opportunity.deadline < datetime.now(timezone.utc).date()
        ),
        verification_status=opportunity.verification_status,
        verified_at=opportunity.verified_at,
        last_verified_at=opportunity.last_verified_at,
        source_review_pending=opportunity.source_review_pending,
        location_ids=sorted((location.id for location in opportunity.locations), key=str),
        region_names=sorted(location.name for location in opportunity.locations),
        sources=[_source_read(source) for source in opportunity.sources],
        created_at=opportunity.created_at,
        updated_at=opportunity.updated_at,
    )


def _source_from_input(
    source: OpportunitySourceInput,
    *,
    opportunity_id: uuid.UUID,
    user_id: uuid.UUID,
) -> OpportunitySource:
    url, domain = validate_https_source_url(source.url)
    return OpportunitySource(
        opportunity_id=opportunity_id,
        url=url,
        domain=domain,
        title=source.title.strip() if source.title else None,
        source_type=source.source_type,
        is_official=source.is_official,
        notes=source.notes.strip() if source.notes else None,
        added_by=user_id,
    )


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return slug[:200] or f"opportunity-{uuid.uuid4().hex[:12]}"


def _set_locations(
    db: Session,
    opportunity: Opportunity,
    location_ids: list[uuid.UUID],
) -> None:
    if not location_ids:
        opportunity.locations = []
        return
    locations = list(
        db.scalars(select(Location).where(Location.id.in_(set(location_ids))))
    )
    found = {location.id for location in locations}
    if found != set(location_ids):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="One or more locations are invalid")
    opportunity.locations = locations


def _category_or_404(db: Session, category_id: uuid.UUID) -> OpportunityCategory:
    category = db.get(OpportunityCategory, category_id)
    if category is None or not category.is_active:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Category is unavailable")
    return category


def _public_opportunities_query():
    return (
        select(Opportunity)
        .join(OpportunityCategory)
        .options(
            selectinload(Opportunity.category),
            selectinload(Opportunity.locations),
            selectinload(Opportunity.sources),
        )
        .where(
            Opportunity.verification_status == "verified",
            OpportunityCategory.is_active.is_(True),
        )
    )


def _with_region_filter(query, db: Session, region_id: uuid.UUID | None):
    if region_id is None:
        return query
    if db.get(Location, region_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Region not found")

    parent_location = aliased(Location)
    ancestors = (
        select(Location.id.label("id"), Location.parent_id.label("parent_id"))
        .where(Location.id == region_id)
        .cte(name="region_ancestors", recursive=True)
    )
    ancestors = ancestors.union_all(
        select(parent_location.id, parent_location.parent_id).join(
            ancestors, parent_location.id == ancestors.c.parent_id
        )
    )
    child_location = aliased(Location)
    descendants = (
        select(Location.id.label("id"), Location.parent_id.label("parent_id"))
        .where(Location.id == region_id)
        .cte(name="region_descendants", recursive=True)
    )
    descendants = descendants.union_all(
        select(child_location.id, child_location.parent_id).join(
            descendants, child_location.parent_id == descendants.c.id
        )
    )
    applicable_location_ids = union(
        select(ancestors.c.id),
        select(descendants.c.id),
        select(Location.id).where(Location.kind == LocationKind.federal),
    )
    has_matching_coverage = exists(
        select(1)
        .select_from(opportunity_locations)
        .where(
            opportunity_locations.c.opportunity_id == Opportunity.id,
            opportunity_locations.c.location_id.in_(applicable_location_ids),
        )
    )
    return query.where(has_matching_coverage)


def _search_or_503(provider: SearchProvider, query: str, max_results: int) -> list[SourceCandidate]:
    try:
        return identify_potential_conflicts(
            provider.search(query, max_results=max_results)
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    except SearchProviderNotConfigured as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Web research is not configured") from exc
    except SearchProviderUnavailable as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc


def _candidate_read(candidate: SourceCandidate, candidate_id: uuid.UUID | None = None) -> ResearchCandidateRead:
    return ResearchCandidateRead(
        candidate_id=candidate_id,
        title=candidate.title,
        url=candidate.url,
        domain=candidate.domain,
        content=candidate.content,
        score=candidate.score,
        source_classification=candidate.source_classification,
        official_domain_candidate=candidate.official_domain_candidate,
        retrieved_at=candidate.retrieved_at,
        source_metadata=candidate.source_metadata,
        potential_conflicts=list(candidate.potential_conflicts),
    )


@router.get("/categories", response_model=list[OpportunityCategoryRead])
def list_opportunity_categories(db: Session = Depends(get_db)) -> list[OpportunityCategory]:
    return list(
        db.scalars(
            select(OpportunityCategory)
            .where(OpportunityCategory.is_active.is_(True))
            .order_by(OpportunityCategory.sort_order, OpportunityCategory.name)
        )
    )


@router.get("", response_model=OpportunityListResponse)
def list_opportunities(
    query: str | None = Query(default=None, max_length=200),
    category: str | None = Query(default=None, max_length=80),
    region_id: uuid.UUID | None = None,
    status_filter: Literal["active", "closed", "expired", "unknown", "upcoming", "ongoing", "paused", "closing_soon", "all"] = Query(
        default="active", alias="status"
    ),
    government_level: Literal["federal", "provincial", "district"] | None = None,
    province: str | None = Query(default=None, max_length=80),
    funding_type: Literal["grant", "scholarship", "loan", "subsidy", "training", "service", "other"] | None = None,
    audience: str | None = Query(default=None, max_length=80),
    sort: Literal["deadline", "recently_verified", "title"] = "deadline",
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=100000),
    db: Session = Depends(get_db),
) -> OpportunityListResponse:
    statement = _public_opportunities_query()
    if query and query.strip():
        search = f"%{query.strip()}%"
        statement = statement.where(
            or_(Opportunity.title.ilike(search), Opportunity.description.ilike(search),
                Opportunity.short_description.ilike(search),
                func.cast(Opportunity.keywords, String).ilike(search))
        )
    if category:
        try:
            category_id = uuid.UUID(category)
        except ValueError:
            category_id = None
        if category_id is not None:
            statement = statement.where(Opportunity.category_id == category_id)
        else:
            statement = statement.where(OpportunityCategory.slug == category.strip().lower())
    if status_filter == "closing_soon":
        today = datetime.now(timezone.utc).date()
        statement = statement.where(
            Opportunity.status == "active",
            Opportunity.deadline.is_not(None),
            Opportunity.deadline >= today,
            Opportunity.deadline <= today + timedelta(days=7),
        )
    elif status_filter != "all":
        statement = statement.where(Opportunity.status == status_filter)
    if government_level:
        statement = statement.where(Opportunity.government_level == government_level)
    if province:
        statement = statement.where(
            or_(func.lower(Opportunity.province) == province.strip().lower(), Opportunity.government_level == "federal")
        )
    if funding_type:
        statement = statement.where(Opportunity.funding_type == funding_type)
    if audience and audience.strip():
        statement = statement.where(func.cast(Opportunity.target_audience, String).ilike(f"%{audience.strip()}%"))
    statement = _with_region_filter(statement, db, region_id)
    count_statement = select(func.count()).select_from(statement.order_by(None).subquery())
    total = int(db.scalar(count_statement) or 0)
    rows = list(
        db.scalars(
            statement.order_by(
                (Opportunity.deadline.asc().nulls_last() if sort == "deadline" else
                 Opportunity.last_verified_at.desc().nulls_last() if sort == "recently_verified" else
                 Opportunity.title.asc()),
                Opportunity.title.asc(),
            )
            .offset(offset)
            .limit(limit)
        ).unique()
    )
    return OpportunityListResponse(
        items=[_opportunity_read(row) for row in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@admin_router.get("", response_model=OpportunityListResponse)
def admin_list_opportunities(
    query: str | None = Query(default=None, max_length=200),
    category: str | None = Query(default=None, max_length=80),
    region_id: uuid.UUID | None = None,
    status_filter: Literal["active", "closed", "expired", "unknown", "upcoming", "ongoing", "paused", "all"] = Query(
        default="all", alias="status"
    ),
    verification_status_filter: Literal[
        "unverified", "verified", "needs_review", "conflicting", "rejected", "all"
    ] = Query(default="all", alias="verification_status"),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=100000),
    _user: User = Depends(admin_user),
    db: Session = Depends(get_db),
) -> OpportunityListResponse:
    statement = (
        select(Opportunity)
        .join(OpportunityCategory)
        .options(
            selectinload(Opportunity.category),
            selectinload(Opportunity.locations),
            selectinload(Opportunity.sources),
        )
    )
    if query and query.strip():
        search = f"%{query.strip()}%"
        statement = statement.where(
            or_(Opportunity.title.ilike(search), Opportunity.description.ilike(search))
        )
    if category:
        try:
            category_id = uuid.UUID(category)
        except ValueError:
            category_id = None
        if category_id is not None:
            statement = statement.where(Opportunity.category_id == category_id)
        else:
            statement = statement.where(OpportunityCategory.slug == category.strip().lower())
    if status_filter != "all":
        statement = statement.where(Opportunity.status == status_filter)
    if verification_status_filter != "all":
        statement = statement.where(Opportunity.verification_status == verification_status_filter)
    statement = _with_region_filter(statement, db, region_id)
    total = int(db.scalar(select(func.count()).select_from(statement.order_by(None).subquery())) or 0)
    rows = list(
        db.scalars(
            statement.order_by(Opportunity.updated_at.desc(), Opportunity.title.asc())
            .offset(offset)
            .limit(limit)
        ).unique()
    )
    return OpportunityListResponse(
        items=[_opportunity_read(row) for row in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@admin_categories_router.get("", response_model=list[AdminOpportunityCategoryRead])
def admin_list_categories(
    _user: User = Depends(admin_user),
    db: Session = Depends(get_db),
) -> list[OpportunityCategory]:
    return list(
        db.scalars(
            select(OpportunityCategory).order_by(
                OpportunityCategory.sort_order, OpportunityCategory.name
            )
        )
    )


@admin_categories_router.post(
    "", response_model=AdminOpportunityCategoryRead, status_code=status.HTTP_201_CREATED
)
def admin_create_category(
    payload: AdminOpportunityCategoryCreate,
    user: User = Depends(admin_user),
    db: Session = Depends(get_db),
) -> OpportunityCategory:
    category = OpportunityCategory(
        slug=payload.slug,
        name=payload.name,
        description=payload.description,
        sort_order=payload.sort_order,
        is_active=payload.is_active,
    )
    db.add(category)
    try:
        record_audit_event(
            db,
            "opportunity_category.created",
            user_id=user.id,
            resource_type="opportunity_category",
            metadata={"slug": payload.slug},
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A category with this slug already exists",
        ) from exc
    db.refresh(category)
    return category


@admin_categories_router.patch(
    "/{category_id}", response_model=AdminOpportunityCategoryRead
)
def admin_update_category(
    category_id: uuid.UUID,
    payload: AdminOpportunityCategoryPatch,
    user: User = Depends(admin_user),
    db: Session = Depends(get_db),
) -> OpportunityCategory:
    category = db.get(OpportunityCategory, category_id)
    if category is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Category not found")
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        return category
    for field_name, value in updates.items():
        setattr(category, field_name, value)
    record_audit_event(
        db,
        "opportunity_category.updated",
        user_id=user.id,
        resource_type="opportunity_category",
        resource_id=category.id,
        metadata={"fields": sorted(updates)},
    )
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A category with this slug already exists",
        ) from exc
    db.refresh(category)
    return category


@router.get("/{opportunity_id}", response_model=OpportunityRead)
def get_opportunity(opportunity_id: uuid.UUID, db: Session = Depends(get_db)) -> OpportunityRead:
    opportunity = db.scalar(
        _public_opportunities_query().where(Opportunity.id == opportunity_id)
    )
    if opportunity is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Opportunity not found")
    return _opportunity_read(opportunity)


@saved_router.get("/saved-opportunities", response_model=SavedOpportunityListResponse)
def list_saved_opportunities(
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> SavedOpportunityListResponse:
    rows = list(
        db.scalars(
            select(Opportunity)
            .join(SavedOpportunity, SavedOpportunity.opportunity_id == Opportunity.id)
            .join(OpportunityCategory)
            .options(
                selectinload(Opportunity.category),
                selectinload(Opportunity.locations),
                selectinload(Opportunity.sources),
            )
            .where(
                SavedOpportunity.user_id == user.id,
                Opportunity.verification_status == "verified",
                OpportunityCategory.is_active.is_(True),
            )
            .order_by(SavedOpportunity.created_at.desc())
        ).unique()
    )
    return SavedOpportunityListResponse(items=[_opportunity_read(row) for row in rows])


@router.put("/{opportunity_id}/saved", response_model=OpportunitySavedResponse)
def save_opportunity(
    opportunity_id: uuid.UUID,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> OpportunitySavedResponse:
    opportunity = db.scalar(
        select(Opportunity).where(
            Opportunity.id == opportunity_id,
            Opportunity.verification_status == "verified",
        )
    )
    if opportunity is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Opportunity not found")
    saved = db.get(SavedOpportunity, (user.id, opportunity_id))
    if saved is None:
        db.add(SavedOpportunity(user_id=user.id, opportunity_id=opportunity_id))
        record_audit_event(
            db,
            "opportunity.saved",
            user_id=user.id,
            resource_type="opportunity",
            resource_id=opportunity_id,
        )
        db.commit()
    return OpportunitySavedResponse(opportunity_id=opportunity_id, saved=True)


@router.delete("/{opportunity_id}/saved", status_code=status.HTTP_204_NO_CONTENT)
def unsave_opportunity(
    opportunity_id: uuid.UUID,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> Response:
    saved = db.get(SavedOpportunity, (user.id, opportunity_id))
    if saved is not None:
        db.delete(saved)
        record_audit_event(
            db,
            "opportunity.unsaved",
            user_id=user.id,
            resource_type="opportunity",
            resource_id=opportunity_id,
        )
        db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@admin_router.post("", response_model=OpportunityRead, status_code=status.HTTP_201_CREATED)
def create_opportunity(
    payload: OpportunityCreate,
    user: User = Depends(admin_user),
    db: Session = Depends(get_db),
) -> OpportunityRead:
    _category_or_404(db, payload.category_id)
    opportunity = Opportunity(
        category_id=payload.category_id,
        slug=payload.slug or _slugify(payload.title),
        title=payload.title.strip(),
        organization=payload.organization,
        description=payload.description.strip(),
        short_description=payload.short_description,
        government_level=payload.government_level,
        province=payload.province,
        eligible_regions=payload.eligible_regions,
        target_audience=payload.target_audience,
        keywords=payload.keywords,
        funding_type=payload.funding_type,
        amount_or_benefit=payload.amount_or_benefit,
        benefits=payload.benefits,
        eligibility=payload.eligibility,
        required_documents=payload.required_documents,
        application_procedure=payload.application_procedure,
        application_method=payload.application_method,
        application_steps=payload.application_steps,
        application_url=payload.application_url,
        information_url=payload.information_url,
        official_contact=payload.official_contact,
        publication_date=payload.publication_date,
        opening_date=payload.opening_date,
        deadline=payload.deadline,
        status=payload.status,
        verification_status="unverified",
        created_by=user.id,
        updated_by=user.id,
    )
    db.add(opportunity)
    db.flush()
    _set_locations(db, opportunity, payload.location_ids)
    opportunity.sources.extend(
        _source_from_input(source, opportunity_id=opportunity.id, user_id=user.id)
        for source in payload.sources
    )
    record_audit_event(
        db,
        "opportunity.created",
        user_id=user.id,
        resource_type="opportunity",
        resource_id=opportunity.id,
        metadata={"verification_status": "unverified"},
    )
    db.commit()
    db.refresh(opportunity)
    return _opportunity_read(opportunity)


@admin_router.patch("/{opportunity_id}", response_model=OpportunityRead)
def update_opportunity(
    opportunity_id: uuid.UUID,
    payload: OpportunityPatch,
    user: User = Depends(admin_user),
    db: Session = Depends(get_db),
) -> OpportunityRead:
    opportunity = db.scalar(
        select(Opportunity)
        .options(
            selectinload(Opportunity.category),
            selectinload(Opportunity.locations),
            selectinload(Opportunity.sources),
        )
        .where(Opportunity.id == opportunity_id)
    )
    if opportunity is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Opportunity not found")
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        return _opportunity_read(opportunity)

    if "category_id" in updates:
        _category_or_404(db, updates["category_id"])
    if "slug" in updates and updates["slug"] is None:
        updates.pop("slug")
    if "location_ids" in updates:
        _set_locations(db, opportunity, updates.pop("location_ids"))

    updates.pop("sources", None)
    replacement_sources = payload.sources
    if "sources" in payload.model_fields_set and replacement_sources is not None:
        opportunity.sources.clear()
        db.flush()
        opportunity.sources.extend(
            _source_from_input(source, opportunity_id=opportunity.id, user_id=user.id)
            for source in replacement_sources
        )
    elif "sources" in payload.model_fields_set:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Sources cannot be null")

    for field_name, value in updates.items():
        setattr(opportunity, field_name, value)

    if opportunity.verification_status == "verified":
        opportunity.verification_status = "needs_review"
        opportunity.verified_at = None
        opportunity.verified_by = None
        db.add(
            OpportunityVerification(
                opportunity_id=opportunity.id,
                verified_by=user.id,
                verification_status="needs_review",
                notes="Opportunity details changed; re-verification is required.",
                source_snapshot=[
                    {"url": source.url, "title": source.title, "domain": source.domain}
                    for source in opportunity.sources
                ],
            )
        )
    opportunity.updated_by = user.id
    record_audit_event(
        db,
        "opportunity.updated",
        user_id=user.id,
        resource_type="opportunity",
        resource_id=opportunity.id,
        metadata={"fields": sorted(payload.model_fields_set), "requires_reverification": True},
    )
    db.commit()
    db.refresh(opportunity)
    return _opportunity_read(opportunity)


@admin_router.post(
    "/{opportunity_id}/verification",
    response_model=VerificationRead,
    status_code=status.HTTP_201_CREATED,
)
def verify_opportunity(
    opportunity_id: uuid.UUID,
    payload: VerificationRequest,
    user: User = Depends(admin_user),
    db: Session = Depends(get_db),
) -> VerificationRead:
    opportunity = db.scalar(
        select(Opportunity)
        .options(selectinload(Opportunity.sources))
        .where(Opportunity.id == opportunity_id)
    )
    if opportunity is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Opportunity not found")
    if payload.verification_status == "verified" and not any(
        source.url.startswith("https://")
        and source.source_type == "official"
        and source.is_official
        for source in opportunity.sources
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="At least one HTTPS source explicitly marked official is required before publication",
        )

    verified_at = datetime.now(timezone.utc)
    source_snapshot = [
        {
            "url": source.url,
            "domain": source.domain,
            "title": source.title,
            "source_type": source.source_type,
            "is_official": source.is_official,
        }
        for source in opportunity.sources
    ]
    record = OpportunityVerification(
        opportunity_id=opportunity.id,
        verified_by=user.id,
        verification_status=payload.verification_status,
        notes=payload.notes,
        verified_at=verified_at,
        source_snapshot=source_snapshot,
    )
    opportunity.verification_status = payload.verification_status
    opportunity.verified_by = user.id if payload.verification_status == "verified" else None
    opportunity.verified_at = verified_at if payload.verification_status == "verified" else None
    if payload.verification_status == "verified":
        opportunity.last_verified_at = verified_at
        opportunity.source_review_pending = False
        for source in opportunity.sources:
            source.change_pending = False
    opportunity.updated_by = user.id
    db.add(record)
    record_audit_event(
        db,
        "opportunity.verification_recorded",
        user_id=user.id,
        resource_type="opportunity",
        resource_id=opportunity.id,
        metadata={"verification_status": payload.verification_status, "source_count": len(source_snapshot)},
    )
    db.commit()
    db.refresh(record)
    return VerificationRead(
        id=record.id,
        opportunity_id=record.opportunity_id,
        verification_status=record.verification_status,
        verified_by=record.verified_by,
        verified_at=record.verified_at,
        notes=record.notes,
        sources=[_source_read(source) for source in opportunity.sources],
    )


@admin_research_router.post("", response_model=ResearchCandidateListResponse)
def admin_research(
    payload: ResearchRequest,
    user: User = Depends(admin_user),
    provider: SearchProvider = Depends(get_search_provider),
    db: Session = Depends(get_db),
) -> ResearchCandidateListResponse:
    candidates = _search_or_503(provider, payload.query, payload.max_results)
    retrieved_at = max(
        (candidate.retrieved_at for candidate in candidates),
        default=datetime.now(timezone.utc),
    )
    persisted: list[ResearchCandidate] = []
    query_key = normalize_query_key(payload.query)
    for candidate in candidates:
        row = ResearchCandidate(
            requested_by=user.id,
            query=payload.query,
            query_key=query_key,
            title=candidate.title,
            url=candidate.url,
            domain=candidate.domain,
            content=candidate.content,
            score=candidate.score,
            source_classification=candidate.source_classification,
            official_domain_candidate=candidate.official_domain_candidate,
            retrieved_at=candidate.retrieved_at,
            review_status="conflicting" if candidate.potential_conflicts else "candidate",
            conflict_group_key=normalize_query_key(candidate.title) if candidate.potential_conflicts else None,
            potential_conflicts=list(candidate.potential_conflicts),
        )
        db.add(row)
        persisted.append(row)
    record_audit_event(
        db,
        "opportunity.research_candidates_retrieved",
        user_id=user.id,
        resource_type="research_query",
        metadata={"result_count": len(candidates)},
    )
    db.commit()
    return ResearchCandidateListResponse(
        query=payload.query,
        retrieved_at=retrieved_at,
        items=[
            ResearchCandidateRead(
                candidate_id=row.id,
                title=candidate.title,
                url=candidate.url,
                domain=candidate.domain,
                content=candidate.content,
                score=candidate.score,
                source_classification=candidate.source_classification,
                official_domain_candidate=candidate.official_domain_candidate,
                retrieved_at=candidate.retrieved_at,
                source_metadata=candidate.source_metadata,
                potential_conflicts=list(candidate.potential_conflicts),
                review_status=row.review_status,
            )
            for row, candidate in zip(persisted, candidates, strict=True)
        ],
    )


@research_router.post("/search", response_model=ResearchResponse)
def citizen_research_search(
    payload: ResearchRequest,
    user: User = Depends(current_user),
    provider: SearchProvider = Depends(get_search_provider),
) -> ResearchResponse:
    # The contract accepts only a search query; uploaded documents/text are never
    # forwarded to the public search provider through this endpoint.
    candidates = _search_or_503(provider, payload.query, payload.max_results)
    retrieved_at = max(
        (candidate.retrieved_at for candidate in candidates),
        default=datetime.now(timezone.utc),
    )
    return ResearchResponse(
        query=payload.query,
        retrieved_at=retrieved_at,
        items=[_candidate_read(candidate) for candidate in candidates],
    )
