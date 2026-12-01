"""Persisted, organization-scoped RBAC and explicit resource-grant enforcement."""

from dataclasses import dataclass
from datetime import UTC, datetime
import re
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from zentronic.infrastructure.database.models_security import (
    MembershipRole,
    SecurityPermission,
    SecurityRole,
    SecurityRolePermission,
    SubjectGrant,
)
from zentronic.subsystems.identity.service import IdentityService
from zentronic.subsystems.authorization.policy import (
    AuthorizationDenied,
    Principal,
)

_PERMISSION_KEY = re.compile(r"^[a-z][a-z0-9_-]{0,79}:[a-z][a-z0-9_-]{0,79}$")


@dataclass(frozen=True, slots=True)
class RoleProjection:
    """Organization-scoped role response without exposing ORM entities.

    Attributes:
        role_id: Role identifier.
        name: Role name.
        description: Human-readable role purpose.
        is_system: Whether the role is system-managed.
        permissions: Canonical permission keys assigned to the role.

    """

    role_id: UUID
    name: str
    description: str
    is_system: bool
    permissions: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class GrantProjection:
    """Direct-grant response without exposing persistence models.

    Attributes:
        grant_id: Direct-grant identifier.
        subject_id: Account receiving the grant.
        action: Permitted action.
        resource_type: Permitted resource category.
        resource_id: Optional resource restriction.
        expires_at: Optional expiry timestamp.
        revoked_at: Revocation timestamp, if revoked.

    """

    grant_id: UUID
    subject_id: UUID
    action: str
    resource_type: str
    resource_id: str | None
    expires_at: datetime | None
    revoked_at: datetime | None


class PersistentAuthorizationService:
    """Evaluate role permissions and grants through explicit identity contracts.

    Callers authenticate the principal, own transaction boundaries, and record
    audit events as appropriate. Decisions do not replace checks of resource
    ownership at the application-service boundary.

    """

    def __init__(self, identity: IdentityService | None = None) -> None:
        """Use the supplied identity service or create the default implementation.

        Args:
            identity: Membership lookup service, or None to construct the default.

        """

        self._identity = identity or IdentityService()

    async def require_organization_admin(self, session: AsyncSession, principal: Principal) -> None:
        """Require an administrator membership in the selected organization.

        Args:
            session: Active database session.
            principal: Authenticated principal whose organization is being checked.

        Raises:
            AuthorizationDenied: If the principal lacks administrator membership.
        """
        if not await self._identity.is_organization_admin(
            session,
            user_id=principal.user_id,
            organization_id=principal.organization_id,
        ):
            raise AuthorizationDenied("Organization administrator access required")

    async def list_roles(self, session: AsyncSession, principal: Principal) -> list[RoleProjection]:
        """List organization-owned roles and their registered permissions.

        Args:
            session: Active database session.
            principal: Authenticated organization administrator.

        Returns:
            Role projections ordered by role name, with canonical permission keys.

        Raises:
            AuthorizationDenied: If the principal is not an organization administrator.
        """
        await self.require_organization_admin(session, principal)
        roles = list(
            (
                await session.scalars(
                    select(SecurityRole)
                    .where(SecurityRole.organization_id == principal.organization_id)
                    .order_by(SecurityRole.name)
                )
            ).all()
        )
        result: list[RoleProjection] = []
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
                RoleProjection(
                    role_id=role.id,
                    name=role.name,
                    description=role.description,
                    is_system=role.is_system,
                    permissions=tuple(permissions),
                )
            )
        return result

    async def create_role(
        self,
        session: AsyncSession,
        principal: Principal,
        *,
        name: str,
        description: str,
        permissions: list[str],
    ) -> RoleProjection:
        """Create a tenant-owned role only from registered canonical permissions.

        Args:
            session: Active database session.
            principal: Authenticated organization administrator.
            name: Role name, unique within the selected organization.
            description: Human-readable role description.
            permissions: Registered permission keys to grant to the role.

        Returns:
            A safe projection of the newly created role.

        Raises:
            AuthorizationDenied: If the principal is not an organization administrator.
            ValueError: If a permission key is invalid or the role already exists.
            KeyError: If a requested permission is not registered.
        """
        await self.require_organization_admin(session, principal)
        if any(not _PERMISSION_KEY.fullmatch(key) for key in permissions):
            raise ValueError("Invalid permission key")
        duplicate = await session.scalar(
            select(SecurityRole.id).where(
                SecurityRole.organization_id == principal.organization_id,
                SecurityRole.name == name,
            )
        )
        if duplicate is not None:
            raise ValueError("Role already exists")
        role = SecurityRole(
            organization_id=principal.organization_id,
            name=name,
            description=description,
            is_system=False,
        )
        session.add(role)
        await session.flush()
        normalized_permissions = tuple(sorted(set(permissions)))
        for permission_key in normalized_permissions:
            permission = await session.scalar(
                select(SecurityPermission).where(
                    SecurityPermission.permission_key == permission_key
                )
            )
            if permission is None:
                raise KeyError(f"Permission is not registered: {permission_key}")
            session.add(SecurityRolePermission(role_id=role.id, permission_id=permission.id))
        await session.flush()
        return RoleProjection(
            role_id=role.id,
            name=role.name,
            description=role.description,
            is_system=role.is_system,
            permissions=normalized_permissions,
        )

    async def assign_role(
        self,
        session: AsyncSession,
        principal: Principal,
        *,
        membership_id: UUID,
        role_id: UUID,
    ) -> None:
        """Assign a non-system role only within the selected organization.

        An existing assignment is a no-op. The caller commits the assignment.

        Args:
            session: Active database session.
            principal: Authenticated organization administrator.
            membership_id: Membership that will receive the role.
            role_id: Organization-owned, non-system role to assign.

        Raises:
            AuthorizationDenied: If the principal is not an organization administrator.
            KeyError: If the membership or eligible role does not exist in the organization.
        """
        await self.require_organization_admin(session, principal)
        membership_exists = await self._identity.membership_belongs_to_organization(
            session,
            membership_id=membership_id,
            organization_id=principal.organization_id,
        )
        role = await session.scalar(
            select(SecurityRole).where(
                SecurityRole.id == role_id,
                SecurityRole.organization_id == principal.organization_id,
                SecurityRole.is_system.is_(False),
            )
        )
        if not membership_exists or role is None:
            raise KeyError("Role or membership not found")
        existing = await session.scalar(
            select(MembershipRole.id).where(
                MembershipRole.membership_id == membership_id,
                MembershipRole.role_id == role.id,
            )
        )
        if existing is None:
            session.add(MembershipRole(membership_id=membership_id, role_id=role.id))
            await session.flush()

    async def revoke_role_assignment(
        self,
        session: AsyncSession,
        principal: Principal,
        *,
        membership_id: UUID,
        role_id: UUID,
    ) -> None:
        """Remove a tenant-owned role assignment without touching other organizations.

        Args:
            session: Active database session.
            principal: Authenticated organization administrator.
            membership_id: Membership whose role assignment will be removed.
            role_id: Organization-owned, non-system role to revoke.

        Raises:
            AuthorizationDenied: If the principal is not an organization administrator.
            KeyError: If the membership or role assignment does not exist in the organization.
        """
        await self.require_organization_admin(session, principal)
        membership_exists = await self._identity.membership_belongs_to_organization(
            session,
            membership_id=membership_id,
            organization_id=principal.organization_id,
        )
        assignment = (
            await session.scalar(
                select(MembershipRole)
                .join(SecurityRole, SecurityRole.id == MembershipRole.role_id)
                .where(
                    MembershipRole.membership_id == membership_id,
                    MembershipRole.role_id == role_id,
                    SecurityRole.organization_id == principal.organization_id,
                    SecurityRole.is_system.is_(False),
                )
                .with_for_update()
            )
            if membership_exists
            else None
        )
        if assignment is None:
            raise KeyError("Role assignment not found")
        await session.delete(assignment)

    async def list_grants(
        self, session: AsyncSession, principal: Principal
    ) -> list[GrantProjection]:
        """List bounded direct-grant history for the selected organization.

        Args:
            session: Active database session.
            principal: Authenticated organization administrator.

        Returns:
            Up to 1,000 grant projections, newest first, including revoked grants.

        Raises:
            AuthorizationDenied: If the principal is not an organization administrator.
        """
        await self.require_organization_admin(session, principal)
        grants = list(
            (
                await session.scalars(
                    select(SubjectGrant)
                    .where(SubjectGrant.organization_id == principal.organization_id)
                    .order_by(SubjectGrant.created_at.desc())
                    .limit(1000)
                )
            ).all()
        )
        return [
            GrantProjection(
                grant_id=grant.id,
                subject_id=grant.subject_id,
                action=grant.action,
                resource_type=grant.resource_type,
                resource_id=grant.resource_id,
                expires_at=grant.expires_at,
                revoked_at=grant.revoked_at,
            )
            for grant in grants
        ]

    async def create_grant(
        self,
        session: AsyncSession,
        principal: Principal,
        *,
        subject_id: UUID,
        action: str,
        resource_type: str,
        resource_id: str | None,
        expires_at: datetime | None,
    ) -> UUID:
        """Create a direct grant only for a tenant member and registered permission.

        Args:
            session: Active database session.
            principal: Authenticated organization administrator.
            subject_id: Organization member receiving the grant.
            action: Registered action to authorize.
            resource_type: Resource category associated with the action.
            resource_id: Optional identifier restricting the grant to one resource.
            expires_at: Optional timezone-aware expiration timestamp.

        Returns:
            Identifier of the persisted grant.

        Raises:
            AuthorizationDenied: If the principal is not an organization administrator.
            ValueError: If expiry is naive or the permission is not valid.
            KeyError: If the subject is not a member of the organization.
        """
        await self.require_organization_admin(session, principal)
        if expires_at is not None and expires_at.tzinfo is None:
            raise ValueError("Grant expiry must include a timezone")
        member = await self._identity.membership_id(
            session,
            user_id=subject_id,
            organization_id=principal.organization_id,
        )
        if member is None:
            raise KeyError("Organization member not found")
        permission = await session.scalar(
            select(SecurityPermission.id).where(
                SecurityPermission.permission_key == f"{resource_type}:{action}"
            )
        )
        if permission is None:
            raise ValueError("Permission is not registered")
        grant = SubjectGrant(
            organization_id=principal.organization_id,
            subject_id=subject_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            expires_at=expires_at,
        )
        session.add(grant)
        await session.flush()
        return grant.id

    async def revoke_grant(
        self,
        session: AsyncSession,
        principal: Principal,
        *,
        grant_id: UUID,
    ) -> None:
        """Revoke an unrevoked grant within the selected organization.

        Args:
            session: Active database session.
            principal: Authenticated organization administrator.
            grant_id: Grant identifier to revoke.

        Raises:
            AuthorizationDenied: If the principal is not an organization administrator.
            KeyError: If the grant is missing, already revoked, or outside the organization.
        """
        await self.require_organization_admin(session, principal)
        grant = await session.scalar(
            select(SubjectGrant).where(
                SubjectGrant.id == grant_id,
                SubjectGrant.organization_id == principal.organization_id,
                SubjectGrant.revoked_at.is_(None),
            )
        )
        if grant is None:
            raise KeyError("Grant not found")
        grant.revoked_at = datetime.now(UTC)

    async def authorize(
        self,
        session: AsyncSession,
        principal: Principal,
        *,
        action: str,
        resource_type: str,
        resource_id: str | None = None,
    ) -> None:
        """Require organization membership and an applicable direct grant or role permission.

        Accept unrevoked, unexpired direct grants with a matching resource scope,
        or matching permissions from assigned organization or global roles.

        Args:
            session: Active database session.
            principal: Principal whose current authority is evaluated.
            action: Action requested by the caller.
            resource_type: Resource category on which the action is requested.
            resource_id: Optional resource identifier for a resource-scoped grant.

        Raises:
            AuthorizationDenied: If membership is absent or neither permission path matches.
        """
        if not action or not resource_type:
            raise AuthorizationDenied("The requested operation is not authorized")
        membership_id = await self._identity.membership_id(
            session,
            user_id=principal.user_id,
            organization_id=principal.organization_id,
        )
        if membership_id is None:
            raise AuthorizationDenied("The requested operation is not authorized")

        now = datetime.now(UTC)
        direct_grant = await session.scalar(
            select(SubjectGrant.id)
            .where(
                SubjectGrant.organization_id == principal.organization_id,
                SubjectGrant.subject_id == principal.user_id,
                SubjectGrant.action == action,
                SubjectGrant.resource_type == resource_type,
                or_(
                    SubjectGrant.resource_id.is_(None),
                    SubjectGrant.resource_id == resource_id,
                ),
                SubjectGrant.revoked_at.is_(None),
                or_(SubjectGrant.expires_at.is_(None), SubjectGrant.expires_at > now),
            )
            .limit(1)
        )
        if direct_grant is not None:
            return

        permission_key = f"{resource_type}:{action}"
        role_permission = await session.scalar(
            select(SecurityPermission.id)
            .join(
                SecurityRolePermission,
                SecurityRolePermission.permission_id == SecurityPermission.id,
            )
            .join(SecurityRole, SecurityRole.id == SecurityRolePermission.role_id)
            .join(MembershipRole, MembershipRole.role_id == SecurityRole.id)
            .where(
                MembershipRole.membership_id == membership_id,
                SecurityPermission.permission_key == permission_key,
                or_(
                    SecurityRole.organization_id == principal.organization_id,
                    SecurityRole.organization_id.is_(None),
                ),
            )
            .limit(1)
        )
        if role_permission is None:
            raise AuthorizationDenied("The requested operation is not authorized")

    async def is_authorized(
        self,
        session: AsyncSession,
        principal: Principal,
        *,
        action: str,
        resource_type: str,
        resource_id: str | None = None,
    ) -> bool:
        """Return whether the principal is authorized without exposing denial details.

        Args:
            session: Active database session.
            principal: Principal whose current authority is evaluated.
            action: Action requested by the caller.
            resource_type: Resource category on which the action is requested.
            resource_id: Optional resource identifier for a resource-scoped grant.

        Returns:
            True when authorization succeeds; otherwise False.
        """
        try:
            await self.authorize(
                session,
                principal,
                action=action,
                resource_type=resource_type,
                resource_id=resource_id,
            )
        except AuthorizationDenied:
            return False
        return True
