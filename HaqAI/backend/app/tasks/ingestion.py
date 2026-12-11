from uuid import UUID

from app.celery_app import celery_app
from app.database import SessionLocal
from app.services.ingestion import (
    MAX_INGESTION_ATTEMPTS,
    process_ingestion_log,
    queue_due_research_sources,
    requeue_transient_ingestion_failure,
    record_queue_failure,
    record_task_id,
)


def _dispatch(log_id: UUID) -> str | None:
    result = process_research_ingestion.delay(str(log_id))
    return getattr(result, "id", None)


@celery_app.task(
    bind=True,
    name="app.tasks.ingestion.process_research_ingestion",
    max_retries=MAX_INGESTION_ATTEMPTS - 1,
)
def process_research_ingestion(self, log_id: str) -> dict[str, str | int]:
    with SessionLocal() as db:
        log = process_ingestion_log(db, UUID(log_id))
        if (
            log is not None
            and log.status == "failed"
            and log.error_code == "provider_unavailable"
            and log.attempt_count < MAX_INGESTION_ATTEMPTS
            and requeue_transient_ingestion_failure(db, UUID(log_id))
        ):
            delay = min(60 * (2 ** max(log.attempt_count - 1, 0)), 300)
            raise self.retry(
                exc=RuntimeError("Research provider temporarily unavailable"),
                countdown=delay,
            )
        return {
            "log_id": log_id,
            "status": log.status if log is not None else "missing",
            "attempt_count": log.attempt_count if log is not None else 0,
        }


@celery_app.task(name="app.tasks.ingestion.enqueue_due_research_sources")
def enqueue_due_research_sources() -> dict[str, int]:
    with SessionLocal() as db:
        log_ids = queue_due_research_sources(db)

    queued = 0
    failed = 0
    for log_id in log_ids:
        try:
            task_id = _dispatch(log_id)
        except Exception:  # noqa: BLE001
            failed += 1
            with SessionLocal() as db:
                record_queue_failure(db, log_id)
            continue
        queued += 1
        with SessionLocal() as db:
            record_task_id(db, log_id, task_id)
    return {"queued": queued, "failed": failed}
