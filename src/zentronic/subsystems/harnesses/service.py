"""Application service for the platform-owned external harness registry."""

from dataclasses import dataclass
import re
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from zentronic.infrastructure.database.models_security import HarnessIdentity
from zentronic.infrastructure.database.tenant_scope import bind_tenant_scope
from zentronic.subsystems.audit.service import AuditService
from zentronic.subsystems.authorization.policy import Principal
from zentronic.subsystems.authorization.service import PersistentAuthorizationService


@dataclass(frozen=True, slots=True)
class HarnessRegistration:
    """Public registry projection without exposing the persistence model."""

    harness_id: UUID
    name: str
    adapter_type: str
    is_active: bool


class HarnessRegistryService:
    """Own harness identity and registration state, not harness runtime execution.

    Callers own database transactions. Registration and revocation audit events
    participate in those transactions; this service does not launch workloads.

    """

    def __init__(
        self,
        authorization: PersistentAuthorizationService,
        audit: AuditService,
    ) -> None:
        """Bind authorization and auditing for harness identity changes.

        Args:
            authorization: Service enforcing organization-scoped harness permissions.
            audit: Audit writer participating in registration transactions.

        """

        self._authorization = authorization
        self._audit = audit

    async def require_active(
        self,
        session: AsyncSession,
        *,
        organization_id: UUID,
        harness_id: UUID,
    ) -> None:
        """Verify an external harness registration is active within its owner tenant.

        Hold a row lock until the caller ends its transaction, preventing concurrent
        revocation from racing with the protected registration lookup.

        Args:
            session: Active session in the caller's transaction.
            organization_id: Tenant obtained from an authorized request or current lease.
            harness_id: Registered harness identifier.

        Raises:
            KeyError: If no active, unrevoked registration matches the organization.

        """
        await bind_tenant_scope(session, organization_id)
        harness = await session.scalar(
            select(HarnessIdentity.id)
            .where(
                HarnessIdentity.id == harness_id,
                HarnessIdentity.organization_id == organization_id,
                HarnessIdentity.is_active.is_(True),
                HarnessIdentity.revoked_at.is_(None),
            )
            .with_for_update()
        )
        if harness is None:
            raise KeyError("Harness not found")

    async def register(
        self,
        session: AsyncSession,
        principal: Principal,
        *,
        name: str,
        adapter_type: str,
        request_id: str | None = None,
    ) -> HarnessRegistration:
        """Register one external harness boundary within the principal's organization.

        Require harness creation permission and record the successful registration
        in the caller's transaction. Registration does not provision a runtime.

        Args:
            session: Active session in the caller's registration transaction.
            principal: Authenticated principal requesting registration.
            name: Unique trimmed harness name, between 2 and 160 characters.
            adapter_type: Adapter identifier using letters, digits, dots, underscores,
                or hyphens, between 2 and 120 characters.
            request_id: Optional audit correlation identifier.

        Returns:
            Safe projection of the newly registered harness.

        Raises:
            ValueError: If the name or adapter type is invalid or the name is taken.
            AuthorizationDenied: If harness creation is unauthorized.

        """
        if not 2 <= len(name.strip()) <= 160 or name != name.strip():
            raise ValueError("Harness name is invalid")
        if not 2 <= len(adapter_type) <= 120 or not re.fullmatch(r"[a-zA-Z0-9._-]+", adapter_type):
            raise ValueError("Harness adapter type is invalid")
        await self._authorization.authorize(
            session, principal, action="create", resource_type="harness"
        )
        await bind_tenant_scope(session, principal.organization_id)
        duplicate = await session.scalar(
            select(HarnessIdentity.id).where(
                HarnessIdentity.organization_id == principal.organization_id,
                HarnessIdentity.name == name,
            )
        )
        if duplicate is not None:
            raise ValueError("Harness name already exists")
        harness = HarnessIdentity(
            organization_id=principal.organization_id,
            name=name,
            adapter_type=adapter_type,
            created_by=principal.user_id,
        )
        session.add(harness)
        await session.flush()
        await self._audit.record(
            session,
            action="harness.registered",
            outcome="success",
            organization_id=principal.organization_id,
            principal_id=principal.user_id,
            request_id=request_id,
        )
        return HarnessRegistration(
            harness_id=harness.id,
            name=harness.name,
            adapter_type=harness.adapter_type,
            is_active=harness.is_active,
        )

    async def list_for_principal(
        self,
        session: AsyncSession,
        principal: Principal,
    ) -> list[HarnessRegistration]:
        """List unrevoked registrations after tenant-scoped authorization.

        Args:
            session: Caller-owned database session.
            principal: Authenticated principal requesting its organization's registry.

        Returns:
            Unrevoked registration projections ordered by name.

        Raises:
            AuthorizationDenied: If harness read access is unauthorized.

        """
        await self._authorization.authorize(
            session, principal, action="read", resource_type="harness"
        )
        await bind_tenant_scope(session, principal.organization_id)
        harnesses = list(
            (
                await session.scalars(
                    select(HarnessIdentity)
                    .where(
                        HarnessIdentity.organization_id == principal.organization_id,
                        HarnessIdentity.revoked_at.is_(None),
                    )
                    .order_by(HarnessIdentity.name)
                )
            ).all()
        )
        return [
            HarnessRegistration(
                harness_id=harness.id,
                name=harness.name,
                adapter_type=harness.adapter_type,
                is_active=harness.is_active,
            )
            for harness in harnesses
        ]

    async def revoke(
        self,
        session: AsyncSession,
        principal: Principal,
        *,
        harness_id: UUID,
        request_id: str | None = None,
    ) -> None:
        """Revoke a tenant-owned registration so new tasks cannot target it.

        Lock the registration and persist revocation and audit in the caller's
        transaction. This operation does not stop already running workloads.

        Args:
            session: Active session in the caller's revocation transaction.
            principal: Authenticated principal requesting revocation.
            harness_id: Registration to revoke within the principal's organization.
            request_id: Optional audit correlation identifier.

        Raises:
            KeyError: If no matching unrevoked registration exists.
            AuthorizationDenied: If harness revocation is unauthorized.

        """
        await self._authorization.authorize(
            session,
            principal,
            action="revoke",
            resource_type="harness",
            resource_id=str(harness_id),
        )
        await bind_tenant_scope(session, principal.organization_id)
        harness = await session.scalar(
            select(HarnessIdentity)
            .where(
                HarnessIdentity.id == harness_id,
                HarnessIdentity.organization_id == principal.organization_id,
                HarnessIdentity.revoked_at.is_(None),
            )
            .with_for_update()
        )
        if harness is None:
            raise KeyError("Harness not found")
        harness.is_active = False
        harness.revoked_at = datetime.now(UTC)
        await self._audit.record(
            session,
            action="harness.revoked",
            outcome="success",
            organization_id=principal.organization_id,
            principal_id=principal.user_id,
            request_id=request_id,
        )
