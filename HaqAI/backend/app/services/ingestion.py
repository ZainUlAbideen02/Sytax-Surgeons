from datetime import datetime, timedelta, timezone
import logging
import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.ingestion_models import ResearchCandidateUrlKey, ResearchIngestionLog, ResearchSourceRegistry
from app.opportunity_models import ResearchCandidate
from app.services.research import (
    SearchProvider,
    SearchProviderError,
    SearchProviderUnavailable,
    TavilySearchProvider,
    canonicalize_candidate_url,
    identify_potential_conflicts,
    normalize_query_key,
    normalize_search_domain,
)

logger = logging.getLogger(__name__)
MAX_INGESTION_ATTEMPTS = 4


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def new_ingestion_log(
    source: ResearchSourceRegistry,
    *,
    trigger_type: str,
    requested_by: uuid.UUID | None,
    scheduled_for: datetime | None = None,
) -> ResearchIngestionLog:
    return ResearchIngestionLog(
        source_id=source.id,
        requested_by=requested_by,
        query_snapshot=source.query,
        domain_snapshot=normalize_search_domain(source.domain),
        max_results=source.max_results,
        trigger_type=trigger_type,
        status="queued",
        scheduled_for=scheduled_for,
    )


def queue_due_research_sources(db: Session, now: datetime | None = None, batch_size: int = 100) -> list[uuid.UUID]:
    """Create durable scheduled logs and advance due times under row locks."""
    due_at = now or utc_now()
    sources = list(
        db.scalars(
            select(ResearchSourceRegistry)
            .where(
                ResearchSourceRegistry.enabled.is_(True),
                ResearchSourceRegistry.next_run_at.is_not(None),
                ResearchSourceRegistry.next_run_at <= due_at,
            )
            .order_by(ResearchSourceRegistry.next_run_at, ResearchSourceRegistry.id)
            .limit(max(1, min(batch_size, 500)))
            .with_for_update(skip_locked=True)
        )
    )
    logs: list[ResearchIngestionLog] = []
    for source in sources:
        log = new_ingestion_log(
            source,
            trigger_type="scheduled",
            requested_by=None,
            scheduled_for=due_at,
        )
        source.next_run_at = due_at + timedelta(minutes=source.interval_minutes)
        db.add(log)
        logs.append(log)
    if logs:
        db.commit()
        for log in logs:
            db.refresh(log)
    return [log.id for log in logs]


def record_queue_failure(db: Session, log_id: uuid.UUID, *, error_summary: str = "Could not queue worker task") -> None:
    log = db.get(ResearchIngestionLog, log_id)
    if log is None:
        return
    log.status = "failed"
    log.error_summary = error_summary[:500]
    log.error_code = "worker_unavailable"
    log.finished_at = utc_now()
    db.commit()


def record_task_id(db: Session, log_id: uuid.UUID, task_id: str | None) -> None:
    if not task_id:
        return
    log = db.get(ResearchIngestionLog, log_id)
    if log is not None and log.status == "queued":
        log.task_id = task_id[:255]
        db.commit()


def requeue_transient_ingestion_failure(db: Session, log_id: uuid.UUID) -> bool:
    """Reset a transiently failed durable log before its bounded Celery retry."""
    log = db.get(ResearchIngestionLog, log_id)
    if (
        log is None
        or log.status != "failed"
        or log.error_code != "provider_unavailable"
        or log.attempt_count >= MAX_INGESTION_ATTEMPTS
    ):
        return False
    log.status = "queued"
    log.finished_at = None
    db.commit()
    return True


def _error_summary(exc: Exception) -> str:
    if isinstance(exc, SearchProviderError):
        return str(exc)[:500]
    return f"Ingestion failed ({type(exc).__name__})"


def _error_code(exc: Exception) -> str:
    if isinstance(exc, SearchProviderUnavailable):
        return "provider_unavailable"
    if isinstance(exc, SearchProviderError):
        return "provider_not_configured"
    return "ingestion_failed"


def _candidate_is_in_domain(candidate_domain: str, registered_domain: str) -> bool:
    candidate = candidate_domain.casefold().removeprefix("www.").rstrip(".")
    target = registered_domain.casefold().removeprefix("www.").rstrip(".")
    return candidate == target or candidate.endswith(f".{target}")


def process_ingestion_log(
    db: Session,
    log_id: uuid.UUID,
    provider: SearchProvider | None = None,
) -> ResearchIngestionLog | None:
    """Run a single durable ingestion log; every result remains unverified."""
    log = db.get(ResearchIngestionLog, log_id)
    if log is None or log.status in {"succeeded", "failed"}:
        return log

    log.status = "running"
    log.attempt_count += 1
    log.started_at = utc_now()
    log.error_summary = None
    log.error_code = None
    db.commit()

    try:
        search_provider = provider or TavilySearchProvider()
        results = search_provider.search(
            log.query_snapshot,
            max_results=log.max_results,
            include_domains=[log.domain_snapshot],
        )
        results = identify_potential_conflicts(results)
        log.results_found = len(results)
        query_key = normalize_query_key(log.query_snapshot)

        for result in results:
            try:
                normalized_url, result_domain = canonicalize_candidate_url(result.url)
            except ValueError:
                log.out_of_scope_skipped += 1
                continue
            if not _candidate_is_in_domain(result_domain, log.domain_snapshot):
                log.out_of_scope_skipped += 1
                continue
            if db.get(ResearchCandidateUrlKey, normalized_url) is not None:
                log.duplicates_skipped += 1
                continue

            candidate = ResearchCandidate(
                requested_by=log.requested_by,
                source_registry_id=log.source_id,
                ingestion_log_id=log.id,
                query=log.query_snapshot,
                query_key=query_key,
                title=result.title[:500],
                url=result.url[:2048],
                domain=result_domain[:255],
                content=result.content[:12000],
                score=min(max(float(result.score), 0.0), 1.0),
                source_classification=result.source_classification[:64],
                official_domain_candidate=result.official_domain_candidate,
                retrieved_at=result.retrieved_at,
                review_status="conflicting" if result.potential_conflicts else "candidate",
                conflict_group_key=query_key if result.potential_conflicts else None,
                potential_conflicts=list(result.potential_conflicts),
            )
            try:
                # A unique normalized-url key is the cross-worker idempotency guard.
                with db.begin_nested():
                    db.add(candidate)
                    db.flush()
                    db.add(
                        ResearchCandidateUrlKey(
                            normalized_url=normalized_url,
                            candidate_id=candidate.id,
                        )
                    )
                    db.flush()
                log.candidates_created += 1
            except IntegrityError:
                db.expire_all()
                log.duplicates_skipped += 1

        log.status = "succeeded"
        log.finished_at = utc_now()
        log.error_summary = None
        log.error_code = None
        source = db.get(ResearchSourceRegistry, log.source_id) if log.source_id else None
        if source is not None:
            source.last_run_at = log.finished_at
        db.commit()
        db.refresh(log)
        return log
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        log = db.get(ResearchIngestionLog, log_id)
        if log is None:
            logger.warning("Research ingestion log disappeared during processing")
            return None
        log.status = "failed"
        log.finished_at = utc_now()
        log.error_summary = _error_summary(exc)
        log.error_code = _error_code(exc)
        source = db.get(ResearchSourceRegistry, log.source_id) if log.source_id else None
        if source is not None:
            source.last_run_at = log.finished_at
        db.commit()
        logger.warning("Research ingestion failed for log %s: %s", log.id, type(exc).__name__)
        return log
