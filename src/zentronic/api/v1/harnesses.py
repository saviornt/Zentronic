"""Platform API for the external harness registry; runtime execution stays external."""

from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from zentronic.api.v1.auth import (
    get_container,
    get_database_session,
    require_csrf,
    resolve_session,
)
from zentronic.subsystems.authorization.policy import AuthorizationDenied, Principal

router = APIRouter(prefix="/harnesses", tags=["harness registry"])


class HarnessCreateRequest(BaseModel):
    """Register a harness adapter without moving its internal orchestration to Zentronic."""

    name: str = Field(min_length=2, max_length=160)
    adapter_type: str = Field(min_length=2, max_length=120, pattern=r"^[a-zA-Z0-9._-]+$")


@router.post("", status_code=status.HTTP_201_CREATED)
async def register_harness(
    payload: HarnessCreateRequest,
    request: Request,
    session: AsyncSession = Depends(get_database_session),
    organization_id: UUID = Header(alias="X-Organization-ID"),
) -> dict[str, str]:
    """Register an external harness boundary through the owning application service.

    Require browser authentication, CSRF and creation permission. Commit registration and
    audit without provisioning a runtime.

    Args:
        payload: Validated request body.
        request: Incoming request carrying authentication and correlation context.
        session: Request-scoped database session; the route owns transaction boundaries.
        organization_id: Organization selected by the X-Organization-ID header.

    Returns:
        New harness identifier and name.

    Raises:
        HTTPException: 401, 403 or 409 for authentication, authorization or invalid
            registration.

    """
    container = get_container(request)
    context = await resolve_session(request, session)
    require_csrf(request, context)
    principal = Principal(context.user.id, organization_id)
    try:
        async with session.begin():
            harness = await container.harness_registry.register(
                session,
                principal,
                name=payload.name,
                adapter_type=payload.adapter_type,
                request_id=getattr(request.state, "request_id", None),
            )
    except AuthorizationDenied as exc:
        raise HTTPException(status_code=403, detail="Operation not authorized") from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail="Harness could not be registered") from exc
    return {"harness_id": str(harness.harness_id), "name": harness.name}


@router.get("")
async def list_harnesses(
    request: Request,
    session: AsyncSession = Depends(get_database_session),
    organization_id: UUID = Header(alias="X-Organization-ID"),
) -> list[dict[str, str | bool]]:
    """List tenant-scoped harness registrations through the owning application service.

    Require browser authentication and organization read permission.

    Args:
        request: Incoming request carrying authentication and correlation context.
        session: Request-scoped database session; the route owns transaction boundaries.
        organization_id: Organization selected by the X-Organization-ID header.

    Returns:
        Unrevoked harness registration projections.

    Raises:
        HTTPException: 401 or 403 for authentication or authorization failure.

    """
    container = get_container(request)
    context = await resolve_session(request, session)
    principal = Principal(context.user.id, organization_id)
    try:
        async with session.begin():
            harnesses = await container.harness_registry.list_for_principal(session, principal)
    except AuthorizationDenied as exc:
        raise HTTPException(status_code=403, detail="Operation not authorized") from exc
    return [
        {
            "harness_id": str(harness.harness_id),
            "name": harness.name,
            "adapter_type": harness.adapter_type,
            "is_active": harness.is_active,
        }
        for harness in harnesses
    ]


@router.delete("/{harness_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_harness(
    harness_id: UUID,
    request: Request,
    session: AsyncSession = Depends(get_database_session),
    organization_id: UUID = Header(alias="X-Organization-ID"),
) -> None:
    """Revoke a registration through the owning application service.

    Require browser authentication, CSRF and revoke permission; commit revocation and audit.

    Args:
        harness_id: Harness registration identifier.
        request: Incoming request carrying authentication and correlation context.
        session: Request-scoped database session; the route owns transaction boundaries.
        organization_id: Organization selected by the X-Organization-ID header.

    Raises:
        HTTPException: 401, 403 or 404 for authentication, authorization or missing
            registration.

    """
    container = get_container(request)
    context = await resolve_session(request, session)
    require_csrf(request, context)
    principal = Principal(context.user.id, organization_id)
    try:
        async with session.begin():
            await container.harness_registry.revoke(
                session,
                principal,
                harness_id=harness_id,
                request_id=getattr(request.state, "request_id", None),
            )
    except AuthorizationDenied as exc:
        raise HTTPException(status_code=403, detail="Operation not authorized") from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Harness not found") from exc
