"""Application service for the platform-owned external harness registry."""

from dataclasses import dataclass
import re
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from zentronic.infrastructure.database.models_security import HarnessIdentity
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
    """Own harness identity and registration state, not harness runtime execution."""

    def __init__(
        self,
        authorization: PersistentAuthorizationService,
        audit: AuditService,
    ) -> None:
        """Bind authorization and auditing for harness identity changes."""

        self._authorization = authorization
        self._audit = audit

    async def require_active(
        self,
        session: AsyncSession,
        *,
        organization_id: UUID,
        harness_id: UUID,
    ) -> None:
        """Verify an external harness registration is active within its owner tenant."""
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
        """Register one external harness boundary within the principal's organization."""
        if not 2 <= len(name.strip()) <= 160 or name != name.strip():
            raise ValueError("Harness name is invalid")
        if not 2 <= len(adapter_type) <= 120 or not re.fullmatch(r"[a-zA-Z0-9._-]+", adapter_type):
            raise ValueError("Harness adapter type is invalid")
        await self._authorization.authorize(
            session, principal, action="create", resource_type="harness"
        )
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
        """List active registrations after tenant-scoped authorization."""
        await self._authorization.authorize(
            session, principal, action="read", resource_type="harness"
        )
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
        """Revoke a tenant-owned registration so new tasks cannot target it."""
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
        await self._authorization.authorize(
            session,
            principal,
            action="revoke",
            resource_type="harness",
            resource_id=str(harness_id),
        )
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
