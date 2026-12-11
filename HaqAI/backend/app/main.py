import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.routers import assistant, auth, documents, health, locations, opportunities, profile, research_sources

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
settings = get_settings()
app = FastAPI(title=settings.app_name, version="0.2.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Account-Deletion-Token"],
)
app.include_router(health.router, prefix="/api/v1")
app.include_router(auth.router, prefix="/api/v1")
app.include_router(profile.router, prefix="/api/v1")
app.include_router(locations.router, prefix="/api/v1")
app.include_router(documents.router, prefix="/api/v1")
app.include_router(assistant.router, prefix="/api/v1")
app.include_router(opportunities.router, prefix="/api/v1")
app.include_router(opportunities.saved_router, prefix="/api/v1")
app.include_router(opportunities.admin_router, prefix="/api/v1")
app.include_router(opportunities.admin_categories_router, prefix="/api/v1")
app.include_router(opportunities.admin_research_router, prefix="/api/v1")
app.include_router(opportunities.research_router, prefix="/api/v1")
app.include_router(research_sources.router, prefix="/api/v1")
