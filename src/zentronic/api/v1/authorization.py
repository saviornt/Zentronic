"""Organization-scoped authorization administration and policy-check API."""

from datetime import UTC, datetime
import re
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from zentronic.api.v1.auth import (
    get_container,
    get_database_session,
    require_csrf,
    resolve_session,
    SessionContext,
)
from zentronic.infrastructure.database.models_identity import Membership
from zentronic.infrastructure.database.models_security import (
    MembershipRole,
    SecurityPermission,
    SecurityRole,
    SecurityRolePermission,
    SubjectGrant,
)
from zentronic.subsystems.authorization.policy import Principal

router = APIRouter(prefix="/authorization", tags=["authorization"])
_PERMISSION_KEY = re.compile(r"^[a-z][a-z0-9_-]{0,79}:[a-z][a-z0-9_-]{0,79}$")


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
    """Require an active admin membership in the requested organization."""
    context = await resolve_session(request, session)
    async with session.begin():
        membership = await session.scalar(
            select(Membership).where(
                Membership.user_id == context.user.id,
                Membership.organization_id == organization_id,
                Membership.role.in_(("admin", "security_admin")),
            )
        )
    if membership is None:
        container = get_container(request)
        async with session.begin():
            await container.audit.record(
                session,
                action="authorization.organization_admin",
                outcome="denied",
                organization_id=organization_id,
                principal_id=context.user.id,
                request_id=getattr(request.state, "request_id", None),
            )
        raise HTTPException(status_code=403, detail="Organization administrator access required")
    return context


@router.get("/roles")
async def list_roles(
    request: Request,
    session: AsyncSession = Depends(get_database_session),
    organization_id: UUID = Header(alias="X-Organization-ID"),
) -> list[dict[str, object]]:
    """List organization roles and their registered permissions."""
    context = await require_organization_admin(request, session, organization_id=organization_id)
    del context
    async with session.begin():
        roles = list(
            (
                await session.scalars(
                    select(SecurityRole)
                    .where(SecurityRole.organization_id == organization_id)
                    .order_by(SecurityRole.name)
                )
            ).all()
        )
        result: list[dict[str, object]] = []
        for role in roles:
            permissions = list(
                (
                    await session.scalars(
                        select(SecurityPermission.permission_key)
                        .join(
                            SecurityRolePermission,
                            SecurityRolePermission.permission_id == SecurityPermission.id,
                        )
                        .where(SecurityRolePermission.role_id == role.id)
                        .order_by(SecurityPermission.permission_key)
                    )
                ).all()
            )
            result.append(
                {
                    "role_id": str(role.id),
                    "name": role.name,
                    "description": role.description,
                    "is_system": role.is_system,
                    "permissions": permissions,
                }
            )
    return result


@router.post("/roles", status_code=status.HTTP_201_CREATED)
async def create_role(
    payload: RoleCreateRequest,
    request: Request,
    session: AsyncSession = Depends(get_database_session),
    organization_id: UUID = Header(alias="X-Organization-ID"),
) -> dict[str, str]:
    """Create an organization-scoped role and its canonical permission links."""
    container = get_container(request)
    context = await require_organization_admin(request, session, organization_id=organization_id)
    require_csrf(request, context)
    if any(not _PERMISSION_KEY.fullmatch(key) for key in payload.permissions):
        raise HTTPException(status_code=422, detail="Invalid permission key")
    async with session.begin():
        duplicate = await session.scalar(
            select(SecurityRole.id).where(
                SecurityRole.organization_id == organization_id,
                SecurityRole.name == payload.name,
            )
        )
        if duplicate is not None:
            raise HTTPException(status_code=409, detail="Role already exists")
        role = SecurityRole(
            organization_id=organization_id,
            name=payload.name,
            description=payload.description,
            is_system=False,
        )
        session.add(role)
        await session.flush()
        for permission_key in sorted(set(payload.permissions)):
            permission = await session.scalar(
                select(SecurityPermission).where(
                    SecurityPermission.permission_key == permission_key
                )
            )
            if permission is None:
                raise HTTPException(
                    status_code=422,
                    detail=f"Permission is not registered: {permission_key}",
                )
            session.add(SecurityRolePermission(role_id=role.id, permission_id=permission.id))
        await container.audit.record(
            session,
            action="authorization.role.created",
            outcome="success",
            organization_id=organization_id,
            principal_id=context.user.id,
            request_id=getattr(request.state, "request_id", None),
        )
    return {"role_id": str(role.id), "name": role.name}


@router.post("/role-assignments", status_code=status.HTTP_201_CREATED)
async def assign_role(
    payload: RoleAssignmentRequest,
    request: Request,
    session: AsyncSession = Depends(get_database_session),
    organization_id: UUID = Header(alias="X-Organization-ID"),
) -> dict[str, bool]:
    """Assign a role only when both membership and role belong to the same organization."""
    container = get_container(request)
    context = await require_organization_admin(request, session, organization_id=organization_id)
    require_csrf(request, context)
    async with session.begin():
        membership = await session.scalar(
            select(Membership).where(
                Membership.id == payload.membership_id,
                Membership.organization_id == organization_id,
            )
        )
        role = await session.scalar(
            select(SecurityRole).where(
                SecurityRole.id == payload.role_id,
                SecurityRole.organization_id == organization_id,
                SecurityRole.is_system.is_(False),
            )
        )
        if membership is None or role is None:
            raise HTTPException(status_code=404, detail="Role or membership not found")
        existing = await session.scalar(
            select(MembershipRole.id).where(
                MembershipRole.membership_id == membership.id,
                MembershipRole.role_id == role.id,
            )
        )
        if existing is None:
            session.add(MembershipRole(membership_id=membership.id, role_id=role.id))
        await container.audit.record(
            session,
            action="authorization.role.assigned",
            outcome="success",
            organization_id=organization_id,
            principal_id=context.user.id,
            request_id=getattr(request.state, "request_id", None),
        )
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
    """Revoke an organization role assignment without affecting other tenants."""
    container = get_container(request)
    context = await require_organization_admin(request, session, organization_id=organization_id)
    require_csrf(request, context)
    async with session.begin():
        assignment = await session.scalar(
            select(MembershipRole)
            .join(Membership, Membership.id == MembershipRole.membership_id)
            .join(SecurityRole, SecurityRole.id == MembershipRole.role_id)
            .where(
                MembershipRole.membership_id == membership_id,
                MembershipRole.role_id == role_id,
                Membership.organization_id == organization_id,
                SecurityRole.organization_id == organization_id,
                SecurityRole.is_system.is_(False),
            )
            .with_for_update()
        )
        if assignment is None:
            raise HTTPException(status_code=404, detail="Role assignment not found")
        await session.delete(assignment)
        await container.audit.record(
            session,
            action="authorization.role.revoked",
            outcome="success",
            organization_id=organization_id,
            principal_id=context.user.id,
            request_id=getattr(request.state, "request_id", None),
        )


@router.get("/grants")
async def list_grants(
    request: Request,
    session: AsyncSession = Depends(get_database_session),
    organization_id: UUID = Header(alias="X-Organization-ID"),
) -> list[dict[str, object]]:
    """List active and revoked direct grants for the selected organization."""
    context = await require_organization_admin(request, session, organization_id=organization_id)
    del context
    async with session.begin():
        grants = list(
            (
                await session.scalars(
                    select(SubjectGrant)
                    .where(SubjectGrant.organization_id == organization_id)
                    .order_by(SubjectGrant.created_at.desc())
                    .limit(1000)
                )
            ).all()
        )
    return [
        {
            "grant_id": str(grant.id),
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
    """Create a bounded direct grant for a subject in the current organization."""
    container = get_container(request)
    context = await require_organization_admin(request, session, organization_id=organization_id)
    require_csrf(request, context)
    if payload.expires_at is not None and payload.expires_at.tzinfo is None:
        raise HTTPException(status_code=422, detail="Grant expiry must include a timezone")
    async with session.begin():
        member = await session.scalar(
            select(Membership.id).where(
                Membership.organization_id == organization_id,
                Membership.user_id == payload.subject_id,
            )
        )
        if member is None:
            raise HTTPException(status_code=404, detail="Organization member not found")
        permission = await session.scalar(
            select(SecurityPermission.id).where(
                SecurityPermission.permission_key == f"{payload.resource_type}:{payload.action}"
            )
        )
        if permission is None:
            raise HTTPException(status_code=422, detail="Permission is not registered")
        grant = SubjectGrant(
            organization_id=organization_id,
            subject_id=payload.subject_id,
            action=payload.action,
            resource_type=payload.resource_type,
            resource_id=payload.resource_id,
            expires_at=payload.expires_at,
        )
        session.add(grant)
        await session.flush()
        await container.audit.record(
            session,
            action="authorization.grant.created",
            outcome="success",
            organization_id=organization_id,
            principal_id=context.user.id,
            request_id=getattr(request.state, "request_id", None),
        )
    return {"grant_id": str(grant.id)}


@router.delete("/grants/{grant_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_grant(
    grant_id: UUID,
    request: Request,
    session: AsyncSession = Depends(get_database_session),
    organization_id: UUID = Header(alias="X-Organization-ID"),
) -> None:
    """Revoke a direct grant without deleting its audit history."""
    container = get_container(request)
    context = await require_organization_admin(request, session, organization_id=organization_id)
    require_csrf(request, context)
    async with session.begin():
        grant = await session.scalar(
            select(SubjectGrant).where(
                SubjectGrant.id == grant_id,
                SubjectGrant.organization_id == organization_id,
                SubjectGrant.revoked_at.is_(None),
            )
        )
        if grant is None:
            raise HTTPException(status_code=404, detail="Grant not found")
        grant.revoked_at = datetime.now(UTC)
        await container.audit.record(
            session,
            action="authorization.grant.revoked",
            outcome="success",
            organization_id=organization_id,
            principal_id=context.user.id,
            request_id=getattr(request.state, "request_id", None),
        )


@router.post("/check")
async def check_authorization(
    payload: AuthorizationCheckRequest,
    request: Request,
    session: AsyncSession = Depends(get_database_session),
    organization_id: UUID = Header(alias="X-Organization-ID"),
) -> dict[str, bool]:
    """Evaluate a policy decision using the authenticated human and selected organization."""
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
