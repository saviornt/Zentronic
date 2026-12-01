"""Organization-scoped authorization administration through its owning service."""

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from zentronic.api.v1.auth import (
    get_container,
    get_database_session,
    require_csrf,
    resolve_session,
    SessionContext,
)
from zentronic.subsystems.authorization.policy import AuthorizationDenied, Principal

router = APIRouter(prefix="/authorization", tags=["authorization"])


class RoleCreateRequest(BaseModel):
    """Organization role definition with canonical permission keys."""

    name: str = Field(min_length=2, max_length=80, pattern=r"^[a-z][a-z0-9_-]*$")
    description: str = Field(default="", max_length=500)
    permissions: list[str] = Field(min_length=1, max_length=100)


class RoleAssignmentRequest(BaseModel):
    """Assign an existing organization role to an organization membership."""

    membership_id: UUID
    role_id: UUID


class GrantCreateRequest(BaseModel):
    """Create a direct resource/action grant for a member of the organization."""

    subject_id: UUID
    action: str = Field(min_length=1, max_length=80, pattern=r"^[a-z][a-z0-9_-]*$")
    resource_type: str = Field(min_length=1, max_length=80, pattern=r"^[a-z][a-z0-9_-]*$")
    resource_id: str | None = Field(default=None, max_length=160)
    expires_at: datetime | None = None


class AuthorizationCheckRequest(BaseModel):
    """Ask the policy engine to evaluate one explicit operation."""

    action: str = Field(min_length=1, max_length=80, pattern=r"^[a-z][a-z0-9_-]*$")
    resource_type: str = Field(min_length=1, max_length=80, pattern=r"^[a-z][a-z0-9_-]*$")
    resource_id: str | None = Field(default=None, max_length=160)


async def require_organization_admin(
    request: Request,
    session: AsyncSession,
    *,
    organization_id: UUID,
) -> SessionContext:
    """Require an active admin membership through the authorization service.

    Resolve browser authentication and commit the denial audit before raising.

    Args:
        request: Incoming request carrying authentication and correlation context.
        session: Request-scoped database session; the route owns transaction boundaries.
        organization_id: Organization selected by the X-Organization-ID header.

    Returns:
        Authenticated session context.

    Raises:
        HTTPException: 401 or 403 for authentication or administrator authority failure.

    """
    context = await resolve_session(request, session)
    container = get_container(request)
    principal = Principal(context.user.id, organization_id)
    denied = False
    async with session.begin():
        try:
            await container.authorization.require_organization_admin(session, principal)
        except AuthorizationDenied:
            denied = True
            await container.audit.record(
                session,
                action="authorization.organization_admin",
                outcome="denied",
                organization_id=organization_id,
                principal_id=context.user.id,
                request_id=getattr(request.state, "request_id", None),
            )
    if denied:
        raise HTTPException(status_code=403, detail="Organization administrator access required")
    return context


@router.get("/roles")
async def list_roles(
    request: Request,
    session: AsyncSession = Depends(get_database_session),
    organization_id: UUID = Header(alias="X-Organization-ID"),
) -> list[dict[str, object]]:
    """List organization roles and registered permissions.

    Require organization administrator authority.

    Args:
        request: Incoming request carrying authentication and correlation context.
        session: Request-scoped database session; the route owns transaction boundaries.
        organization_id: Organization selected by the X-Organization-ID header.

    Returns:
        Role metadata and canonical permission keys.

    Raises:
        HTTPException: 401 or 403 for authentication or authorization failure.

    """
    context = await require_organization_admin(request, session, organization_id=organization_id)
    container = get_container(request)
    try:
        async with session.begin():
            roles = await container.authorization.list_roles(
                session, Principal(context.user.id, organization_id)
            )
    except AuthorizationDenied as exc:
        raise HTTPException(status_code=403, detail="Operation not authorized") from exc
    return [
        {
            "role_id": str(role.role_id),
            "name": role.name,
            "description": role.description,
            "is_system": role.is_system,
            "permissions": list(role.permissions),
        }
        for role in roles
    ]


@router.post("/roles", status_code=status.HTTP_201_CREATED)
async def create_role(
    payload: RoleCreateRequest,
    request: Request,
    session: AsyncSession = Depends(get_database_session),
    organization_id: UUID = Header(alias="X-Organization-ID"),
) -> dict[str, str]:
    """Create an organization role through the authorization application service.

    Require administrator authority and CSRF; commit role and success audit together.

    Args:
        payload: Validated request body.
        request: Incoming request carrying authentication and correlation context.
        session: Request-scoped database session; the route owns transaction boundaries.
        organization_id: Organization selected by the X-Organization-ID header.

    Returns:
        New role identifier and name.

    Raises:
        HTTPException: 401, 403, 409 or 422 for authentication, authorization, duplicate or
            invalid permissions.

    """
    context = await require_organization_admin(request, session, organization_id=organization_id)
    require_csrf(request, context)
    container = get_container(request)
    try:
        async with session.begin():
            role = await container.authorization.create_role(
                session,
                Principal(context.user.id, organization_id),
                name=payload.name,
                description=payload.description,
                permissions=payload.permissions,
            )
            await container.audit.record(
                session,
                action="authorization.role.created",
                outcome="success",
                organization_id=organization_id,
                principal_id=context.user.id,
                request_id=getattr(request.state, "request_id", None),
            )
    except AuthorizationDenied as exc:
        raise HTTPException(status_code=403, detail="Operation not authorized") from exc
    except KeyError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except ValueError as exc:
        code = 409 if str(exc) == "Role already exists" else 422
        raise HTTPException(status_code=code, detail="Role could not be created") from exc
    return {"role_id": str(role.role_id), "name": role.name}


@router.post("/role-assignments", status_code=status.HTTP_201_CREATED)
async def assign_role(
    payload: RoleAssignmentRequest,
    request: Request,
    session: AsyncSession = Depends(get_database_session),
    organization_id: UUID = Header(alias="X-Organization-ID"),
) -> dict[str, bool]:
    """Assign a role only when both membership and role belong to the organization.

    Require administrator authority and CSRF; commit assignment and audit.

    Args:
        payload: Validated request body.
        request: Incoming request carrying authentication and correlation context.
        session: Request-scoped database session; the route owns transaction boundaries.
        organization_id: Organization selected by the X-Organization-ID header.

    Returns:
        Assignment success flag.

    Raises:
        HTTPException: 401, 403 or 404 for authentication, authorization or unavailable
            membership or role.

    """
    context = await require_organization_admin(request, session, organization_id=organization_id)
    require_csrf(request, context)
    container = get_container(request)
    try:
        async with session.begin():
            await container.authorization.assign_role(
                session,
                Principal(context.user.id, organization_id),
                membership_id=payload.membership_id,
                role_id=payload.role_id,
            )
            await container.audit.record(
                session,
                action="authorization.role.assigned",
                outcome="success",
                organization_id=organization_id,
                principal_id=context.user.id,
                request_id=getattr(request.state, "request_id", None),
            )
    except AuthorizationDenied as exc:
        raise HTTPException(status_code=403, detail="Operation not authorized") from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Role or membership not found") from exc
    return {"assigned": True}


@router.delete(
    "/role-assignments/{membership_id}/{role_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def revoke_role_assignment(
    membership_id: UUID,
    role_id: UUID,
    request: Request,
    session: AsyncSession = Depends(get_database_session),
    organization_id: UUID = Header(alias="X-Organization-ID"),
) -> None:
    """Revoke a role assignment through the authorization application service.

    Require administrator authority and CSRF; commit removal and audit.

    Args:
        membership_id: Organization membership identifier.
        role_id: Organization role identifier.
        request: Incoming request carrying authentication and correlation context.
        session: Request-scoped database session; the route owns transaction boundaries.
        organization_id: Organization selected by the X-Organization-ID header.

    Raises:
        HTTPException: 401, 403 or 404 for authentication, authorization or missing
            assignment.

    """
    context = await require_organization_admin(request, session, organization_id=organization_id)
    require_csrf(request, context)
    container = get_container(request)
    try:
        async with session.begin():
            await container.authorization.revoke_role_assignment(
                session,
                Principal(context.user.id, organization_id),
                membership_id=membership_id,
                role_id=role_id,
            )
            await container.audit.record(
                session,
                action="authorization.role.revoked",
                outcome="success",
                organization_id=organization_id,
                principal_id=context.user.id,
                request_id=getattr(request.state, "request_id", None),
            )
    except AuthorizationDenied as exc:
        raise HTTPException(status_code=403, detail="Operation not authorized") from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Role assignment not found") from exc


@router.get("/grants")
async def list_grants(
    request: Request,
    session: AsyncSession = Depends(get_database_session),
    organization_id: UUID = Header(alias="X-Organization-ID"),
) -> list[dict[str, object]]:
    """List direct-grant history for the selected organization.

    Require administrator authority; include revoked grants in the bounded history.

    Args:
        request: Incoming request carrying authentication and correlation context.
        session: Request-scoped database session; the route owns transaction boundaries.
        organization_id: Organization selected by the X-Organization-ID header.

    Returns:
        Up to 1000 grant projections, newest first.

    Raises:
        HTTPException: 401 or 403 for authentication or authorization failure.

    """
    context = await require_organization_admin(request, session, organization_id=organization_id)
    container = get_container(request)
    try:
        async with session.begin():
            grants = await container.authorization.list_grants(
                session, Principal(context.user.id, organization_id)
            )
    except AuthorizationDenied as exc:
        raise HTTPException(status_code=403, detail="Operation not authorized") from exc
    return [
        {
            "grant_id": str(grant.grant_id),
            "subject_id": str(grant.subject_id),
            "action": grant.action,
            "resource_type": grant.resource_type,
            "resource_id": grant.resource_id,
            "expires_at": grant.expires_at.isoformat() if grant.expires_at else None,
            "revoked_at": grant.revoked_at.isoformat() if grant.revoked_at else None,
        }
        for grant in grants
    ]


@router.post("/grants", status_code=status.HTTP_201_CREATED)
async def create_grant(
    payload: GrantCreateRequest,
    request: Request,
    session: AsyncSession = Depends(get_database_session),
    organization_id: UUID = Header(alias="X-Organization-ID"),
) -> dict[str, str]:
    """Create a bounded direct grant through the authorization application service.

    Require administrator authority and CSRF; commit grant and audit.

    Args:
        payload: Validated request body.
        request: Incoming request carrying authentication and correlation context.
        session: Request-scoped database session; the route owns transaction boundaries.
        organization_id: Organization selected by the X-Organization-ID header.

    Returns:
        New grant identifier.

    Raises:
        HTTPException: 401, 403, 404 or 422 for authentication, authorization, missing
            member or invalid grant.

    """
    context = await require_organization_admin(request, session, organization_id=organization_id)
    require_csrf(request, context)
    container = get_container(request)
    try:
        async with session.begin():
            grant_id = await container.authorization.create_grant(
                session,
                Principal(context.user.id, organization_id),
                subject_id=payload.subject_id,
                action=payload.action,
                resource_type=payload.resource_type,
                resource_id=payload.resource_id,
                expires_at=payload.expires_at,
            )
            await container.audit.record(
                session,
                action="authorization.grant.created",
                outcome="success",
                organization_id=organization_id,
                principal_id=context.user.id,
                request_id=getattr(request.state, "request_id", None),
            )
    except AuthorizationDenied as exc:
        raise HTTPException(status_code=403, detail="Operation not authorized") from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Organization member not found") from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Grant could not be created") from exc
    return {"grant_id": str(grant_id)}


@router.delete("/grants/{grant_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_grant(
    grant_id: UUID,
    request: Request,
    session: AsyncSession = Depends(get_database_session),
    organization_id: UUID = Header(alias="X-Organization-ID"),
) -> None:
    """Revoke a direct grant through the authorization application service.

    Require administrator authority and CSRF; commit revocation and audit.

    Args:
        grant_id: Direct grant identifier.
        request: Incoming request carrying authentication and correlation context.
        session: Request-scoped database session; the route owns transaction boundaries.
        organization_id: Organization selected by the X-Organization-ID header.

    Raises:
        HTTPException: 401, 403 or 404 for authentication, authorization or missing grant.

    """
    context = await require_organization_admin(request, session, organization_id=organization_id)
    require_csrf(request, context)
    container = get_container(request)
    try:
        async with session.begin():
            await container.authorization.revoke_grant(
                session,
                Principal(context.user.id, organization_id),
                grant_id=grant_id,
            )
            await container.audit.record(
                session,
                action="authorization.grant.revoked",
                outcome="success",
                organization_id=organization_id,
                principal_id=context.user.id,
                request_id=getattr(request.state, "request_id", None),
            )
    except AuthorizationDenied as exc:
        raise HTTPException(status_code=403, detail="Operation not authorized") from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Grant not found") from exc


@router.post("/check")
async def check_authorization(
    payload: AuthorizationCheckRequest,
    request: Request,
    session: AsyncSession = Depends(get_database_session),
    organization_id: UUID = Header(alias="X-Organization-ID"),
) -> dict[str, bool]:
    """Evaluate a policy decision using the authenticated human and selected organization.

    Require browser authentication and CSRF; evaluate and audit a decision without
    performing the operation.

    Args:
        payload: Validated request body.
        request: Incoming request carrying authentication and correlation context.
        session: Request-scoped database session; the route owns transaction boundaries.
        organization_id: Organization selected by the X-Organization-ID header.

    Returns:
        Boolean authorization decision.

    Raises:
        HTTPException: 401 or 403 for authentication or CSRF failure.

    """
    container = get_container(request)
    context = await resolve_session(request, session)
    require_csrf(request, context)
    async with session.begin():
        principal = Principal(
            user_id=context.user.id,
            organization_id=organization_id,
        )
        allowed = await container.authorization.is_authorized(
            session,
            principal,
            action=payload.action,
            resource_type=payload.resource_type,
            resource_id=payload.resource_id,
        )
        await container.audit.record(
            session,
            action="authorization.check",
            outcome="success" if allowed else "denied",
            organization_id=organization_id,
            principal_id=context.user.id,
            request_id=getattr(request.state, "request_id", None),
        )
    return {"allowed": allowed}
