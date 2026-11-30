"""Persisted, organization-scoped RBAC and explicit resource-grant enforcement."""

from datetime import UTC, datetime

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from zentronic.infrastructure.database.models_identity import Membership
from zentronic.infrastructure.database.models_security import (
    MembershipRole,
    SecurityPermission,
    SecurityRole,
    SecurityRolePermission,
    SubjectGrant,
)
from zentronic.subsystems.authorization.policy import (
    AuthorizationDenied,
    Principal,
)


class PersistentAuthorizationService:
    """Evaluate membership, role permissions, and explicit contextual grants."""

    async def authorize(
        self,
        session: AsyncSession,
        principal: Principal,
        *,
        action: str,
        resource_type: str,
        resource_id: str | None = None,
    ) -> None:
        """Raise unless an active organization membership and matching grant exist."""
        if not action or not resource_type:
            raise AuthorizationDenied("The requested operation is not authorized")
        membership_id = await session.scalar(
            select(Membership.id).where(
                Membership.user_id == principal.user_id,
                Membership.organization_id == principal.organization_id,
            )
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
        """Boolean adapter for policy decisions that must not leak denial details."""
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
