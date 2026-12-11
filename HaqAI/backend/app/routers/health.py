from fastapi import APIRouter, Response, status

from app.config import get_settings
from app.database import check_database_health
from app.schemas import ReadinessCheckResponse
from app.services.storage import SupabaseStorageService

router = APIRouter(tags=["health"])


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "dastak-api"}


@router.get("/health/ready", response_model=ReadinessCheckResponse)
def readiness(response: Response) -> ReadinessCheckResponse:
    settings = get_settings()
    db_ok, db_detail = check_database_health()
    storage_service = SupabaseStorageService(settings)
    if storage_service.is_configured:
        storage_ok, storage_detail = storage_service.check_health()
    else:
        storage_ok, storage_detail = False, "Not configured"

    supabase_auth_configured = bool(settings.supabase_auth_issuer and settings.supabase_secret_key.strip())
    openrouter_configured = bool(settings.openrouter_api_key.strip())

    # Database must be healthy for readiness; if storage is configured it must also be reachable & private.
    ready = db_ok and supabase_auth_configured and (storage_ok if storage_service.is_configured else True)
    if not ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return ReadinessCheckResponse(
        status="ready" if ready else "degraded",
        service="dastak-api",
        checks={
            "database": {"ok": db_ok, "detail": db_detail},
            "storage": {
                "ok": storage_ok,
                "configured": storage_service.is_configured,
                "detail": storage_detail,
            },
            "supabase_auth": {"ok": supabase_auth_configured, "configured": supabase_auth_configured},
            "openrouter": {"ok": openrouter_configured, "configured": openrouter_configured},
        },
    )
