"""Composition root for versioned platform API routes."""

from fastapi import APIRouter

from zentronic.api.v1.auth import router as auth_router
from zentronic.api.v1.authorization import router as authorization_router
from zentronic.api.v1.artifacts import router as artifacts_router
from zentronic.api.v1.secrets import router as secrets_router
from zentronic.api.v1.service_identities import router as service_identities_router
from zentronic.api.v1.service_tokens import router as service_tokens_router
from zentronic.api.v1.tasks import router as tasks_router
from zentronic.api.v1.harnesses import router as harnesses_router
from zentronic.api.v1.health import router as health_router

api_router = APIRouter()
api_router.include_router(health_router, prefix="/api/v1")
api_router.include_router(auth_router, prefix="/api/v1")
api_router.include_router(authorization_router, prefix="/api/v1")
api_router.include_router(secrets_router, prefix="/api/v1")
api_router.include_router(artifacts_router, prefix="/api/v1")
api_router.include_router(service_identities_router, prefix="/api/v1")
api_router.include_router(service_tokens_router, prefix="/api/v1")
api_router.include_router(tasks_router, prefix="/api/v1")
api_router.include_router(harnesses_router, prefix="/api/v1")
