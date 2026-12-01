"""Liveness, readiness, and subsystem health routes."""

from typing import Any

from fastapi import APIRouter, Request, Response, status
from sqlalchemy import text

router = APIRouter(tags=["health"])


@router.get("/health/live")
async def liveness() -> dict[str, str]:
    """Report process liveness without depending on external services.

    Returns:
        A mapping with the process liveness status.

    """

    return {"status": "alive"}


@router.get("/health/ready")
async def readiness(request: Request, response: Response) -> dict[str, Any]:
    """Report readiness only after required infrastructure has initialized.

    Probe the database and subsystem registry without exposing connection details.
    Set HTTP 503 when startup is incomplete or any required check fails.

    Args:
        request: Request providing the application container.
        response: Response whose status is set on readiness failure.

    Returns:
        Readiness status and available database and subsystem health summaries.

    """

    container = getattr(request.app.state, "container", None)
    if container is None or not container.ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {"status": "not_ready"}
    try:
        async with container.database_engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
    except Exception:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {"status": "not_ready", "checks": {"database": "unavailable"}}
    try:
        subsystems = await container.registry.health()
    except Exception:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {
            "status": "not_ready",
            "checks": {"database": "available", "subsystems": "unavailable"},
        }
    if any(check.get("healthy") is not True for check in subsystems.values()):
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {
            "status": "not_ready",
            "checks": {"database": "available", "subsystems": "unhealthy"},
            "subsystems": subsystems,
        }
    return {
        "status": "ready",
        "checks": {"database": "available", "subsystems": "healthy"},
        "subsystems": subsystems,
    }
