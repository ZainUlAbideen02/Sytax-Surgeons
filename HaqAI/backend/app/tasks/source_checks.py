from app.celery_app import celery_app
from app.database import SessionLocal
from app.services.source_checks import check_due_opportunity_sources


@celery_app.task(name="app.tasks.source_checks.check_official_opportunity_sources")
def check_official_opportunity_sources() -> dict[str, int]:
    with SessionLocal() as db:
        return check_due_opportunity_sources(db)
