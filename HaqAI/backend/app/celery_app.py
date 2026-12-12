from celery import Celery

from app.config import get_settings

settings = get_settings()

celery_app = Celery(
    "dastak",
    broker=settings.redis_url,
    include=[
        "app.tasks.ingestion",
        "app.tasks.account_deletion",
        "app.tasks.source_checks",
    ],
)
celery_app.conf.update(
    accept_content=["json"],
    task_serializer="json",
    result_serializer="json",
    task_ignore_result=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    timezone="UTC",
    enable_utc=True,
    broker_connection_retry_on_startup=True,
    beat_schedule={
        "enqueue-due-research-sources": {
            "task": "app.tasks.ingestion.enqueue_due_research_sources",
            "schedule": 60.0,
        },
        "sweep-pending-account-deletions": {
            "task": "app.tasks.account_deletion.sweep_pending_account_deletions",
            "schedule": 60.0,
        },
        "check-official-opportunity-sources": {
            "task": "app.tasks.source_checks.check_official_opportunity_sources",
            "schedule": 3600.0,
        },
    },
)
