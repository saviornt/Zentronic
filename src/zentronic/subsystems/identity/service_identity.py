"""Distinct service-principal lifecycle and short-lived scoped JWT issuance."""

from dataclasses import dataclass
import hashlib
import hmac
import re
import secrets
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from zentronic.infrastructure.database.models_security import (
    ServiceCredential,
    ServiceIdentity,
)
from zentronic.infrastructure.security.tokens import TokenPolicy, issue_access_token
from zentronic.subsystems.audit.service import AuditService
from zentronic.subsystems.authorization.policy import (
    AuthorizationDenied,
    Principal,
    ServicePrincipal,
)
from zentronic.subsystems.authorization.service import PersistentAuthorizationService


@dataclass(frozen=True, slots=True)
class ServiceIdentityProjection:
    """Tenant-scoped service identity response without credential material."""

    service_identity_id: UUID
    name: str
    is_active: bool
    created_at: datetime
    revoked_at: datetime | None


_SCOPE = re.compile(r"^[a-z][a-z0-9_-]{0,79}:[a-z][a-z0-9_-]{0,79}$")


class ServiceIdentityService:
    """Manage machine identities independently from human accounts and harness workers."""

    def __init__(
        self,
        authorization: PersistentAuthorizationService,
        audit: AuditService,
        token_policy: TokenPolicy | None,
    ) -> None:
        """Bind authorization, auditing, and the token policy for service identities."""

        self._authorization = authorization
        self._audit = audit
        self._token_policy = token_policy
        self._dummy_digest = hashlib.sha256(secrets.token_bytes(32)).hexdigest()

    @staticmethod
    def _digest(secret: str) -> str:
        return hashlib.sha256(secret.encode("utf-8")).hexdigest()

    async def create(
        self,
        session: AsyncSession,
        principal: Principal,
        *,
        name: str,
        scopes: list[str],
        credential_lifetime_days: int = 90,
    ) -> tuple[ServiceIdentity, str, str]:
        """Create a service identity and return one-time client credentials."""
        if self._token_policy is None:
            raise RuntimeError("Service JWT signing is not configured")
        if not name or not 2 <= len(name.strip()) <= 160 or name != name.strip():
            raise ValueError("Service identity name is invalid")
        if not 1 <= credential_lifetime_days <= 365:
            raise ValueError("Credential lifetime must be between 1 and 365 days")
        normalized_scopes = sorted(set(scopes))
        if (
            not normalized_scopes
            or len(normalized_scopes) > 100
            or any(not _SCOPE.fullmatch(scope) for scope in normalized_scopes)
        ):
            raise ValueError("Service scopes must be bounded resource:action keys")
        duplicate = await session.scalar(
            select(ServiceIdentity.id).where(
                ServiceIdentity.organization_id == principal.organization_id,
                ServiceIdentity.name == name,
            )
        )
        if duplicate is not None:
            raise ValueError("Service identity name already exists")
        await self._authorization.authorize(
            session,
            principal,
            action="create",
            resource_type="service_identity",
        )
        for scope in normalized_scopes:
            resource_type, action = scope.split(":", 1)
            await self._authorization.authorize(
                session,
                principal,
                action=action,
                resource_type=resource_type,
            )
        identity = ServiceIdentity(
            organization_id=principal.organization_id,
            name=name,
            created_by=principal.user_id,
        )
        session.add(identity)
        await session.flush()
        client_id = f"zsvc_{secrets.token_urlsafe(18)}"
        client_secret = secrets.token_urlsafe(48)
        session.add(
            ServiceCredential(
                service_identity_id=identity.id,
                client_id=client_id,
                secret_digest=self._digest(client_secret),
                scopes=normalized_scopes,
                expires_at=datetime.now(UTC) + timedelta(days=credential_lifetime_days),
            )
        )
        await session.flush()
        await self._audit.record(
            session,
            action="identity.service.created",
            outcome="success",
            organization_id=principal.organization_id,
            principal_id=principal.user_id,
        )
        return identity, client_id, client_secret

    async def rotate_credential(
        self,
        session: AsyncSession,
        principal: Principal,
        *,
        service_identity_id: UUID,
        credential_lifetime_days: int = 90,
    ) -> tuple[str, str]:
        """Revoke prior credentials and issue one replacement secret exactly once."""
        if self._token_policy is None:
            raise RuntimeError("Service JWT signing is not configured")
        if not 1 <= credential_lifetime_days <= 365:
            raise ValueError("Credential lifetime must be between 1 and 365 days")
        identity = await session.scalar(
            select(ServiceIdentity)
            .where(
                ServiceIdentity.id == service_identity_id,
                ServiceIdentity.organization_id == principal.organization_id,
                ServiceIdentity.is_active.is_(True),
                ServiceIdentity.revoked_at.is_(None),
            )
            .with_for_update()
        )
        if identity is None:
            raise KeyError("Service identity not found")
        await self._authorization.authorize(
            session,
            principal,
            action="rotate",
            resource_type="service_identity",
            resource_id=str(service_identity_id),
        )
        now = datetime.now(UTC)
        credentials = list(
            (
                await session.scalars(
                    select(ServiceCredential)
                    .where(
                        ServiceCredential.service_identity_id == identity.id,
                        ServiceCredential.revoked_at.is_(None),
                    )
                    .order_by(ServiceCredential.created_at.desc())
                    .with_for_update()
                )
            ).all()
        )
        if not credentials:
            raise ValueError("No active credential scope set is available to rotate")
        active_scopes = credentials[0].scopes
        for credential in credentials:
            credential.revoked_at = now
        client_id = f"zsvc_{secrets.token_urlsafe(18)}"
        client_secret = secrets.token_urlsafe(48)
        session.add(
            ServiceCredential(
                service_identity_id=identity.id,
                client_id=client_id,
                secret_digest=self._digest(client_secret),
                scopes=active_scopes,
                expires_at=now + timedelta(days=credential_lifetime_days),
            )
        )
        await self._audit.record(
            session,
            action="identity.service.credential_rotated",
            outcome="success",
            organization_id=principal.organization_id,
            principal_id=principal.user_id,
        )
        return client_id, client_secret

    async def revoke(
        self,
        session: AsyncSession,
        principal: Principal,
        *,
        service_identity_id: UUID,
    ) -> None:
        """Revoke a service principal and all credentials immediately."""
        identity = await session.scalar(
            select(ServiceIdentity)
            .where(
                ServiceIdentity.id == service_identity_id,
                ServiceIdentity.organization_id == principal.organization_id,
                ServiceIdentity.is_active.is_(True),
            )
            .with_for_update()
        )
        if identity is None:
            raise KeyError("Service identity not found")
        await self._authorization.authorize(
            session,
            principal,
            action="revoke",
            resource_type="service_identity",
            resource_id=str(service_identity_id),
        )
        now = datetime.now(UTC)
        identity.is_active = False
        identity.revoked_at = now
        credentials = list(
            (
                await session.scalars(
                    select(ServiceCredential).where(
                        ServiceCredential.service_identity_id == identity.id,
                        ServiceCredential.revoked_at.is_(None),
                    )
                )
            ).all()
        )
        for credential in credentials:
            credential.revoked_at = now
        await self._audit.record(
            session,
            action="identity.service.revoked",
            outcome="success",
            organization_id=principal.organization_id,
            principal_id=principal.user_id,
        )

    async def require_active(
        self,
        session: AsyncSession,
        *,
        service_identity_id: UUID,
        organization_id: UUID,
        lock: bool = False,
    ) -> None:
        """Verify a service identity is active within its owning organization."""
        query = select(ServiceIdentity.id).where(
            ServiceIdentity.id == service_identity_id,
            ServiceIdentity.organization_id == organization_id,
            ServiceIdentity.is_active.is_(True),
            ServiceIdentity.revoked_at.is_(None),
        )
        if lock:
            query = query.with_for_update()
        if await session.scalar(query) is None:
            raise AuthorizationDenied("The service identity is no longer active")

    async def list_for_principal(
        self, session: AsyncSession, principal: Principal
    ) -> list[ServiceIdentityProjection]:
        """List service identities only after tenant-scoped authorization."""
        await self._authorization.authorize(
            session, principal, action="read", resource_type="service_identity"
        )
        identities = list(
            (
                await session.scalars(
                    select(ServiceIdentity)
                    .where(ServiceIdentity.organization_id == principal.organization_id)
                    .order_by(ServiceIdentity.name)
                )
            ).all()
        )
        return [
            ServiceIdentityProjection(
                service_identity_id=identity.id,
                name=identity.name,
                is_active=identity.is_active,
                created_at=identity.created_at,
                revoked_at=identity.revoked_at,
            )
            for identity in identities
        ]

    async def resolve_active_principal(
        self,
        session: AsyncSession,
        *,
        service_identity_id: UUID,
        scopes: frozenset[str],
    ) -> ServicePrincipal | None:
        """Resolve a token subject only while its persisted service identity is active."""
        identity = await session.scalar(
            select(ServiceIdentity).where(
                ServiceIdentity.id == service_identity_id,
                ServiceIdentity.is_active.is_(True),
                ServiceIdentity.revoked_at.is_(None),
            )
        )
        if identity is None:
            return None
        return ServicePrincipal(
            service_identity_id=identity.id,
            organization_id=identity.organization_id,
            scopes=scopes,
        )

    async def issue_token(
        self,
        session: AsyncSession,
        *,
        client_id: str,
        client_secret: str,
    ) -> tuple[str, int] | None:
        """Exchange a confidential service credential for a short-lived scoped JWT."""
        if self._token_policy is None:
            raise RuntimeError("Service JWT signing is not configured")
        result = await session.execute(
            select(ServiceCredential, ServiceIdentity)
            .join(
                ServiceIdentity,
                ServiceIdentity.id == ServiceCredential.service_identity_id,
            )
            .where(
                ServiceCredential.client_id == client_id,
                ServiceCredential.revoked_at.is_(None),
                ServiceCredential.expires_at > datetime.now(UTC),
                ServiceIdentity.is_active.is_(True),
                ServiceIdentity.revoked_at.is_(None),
            )
            .with_for_update()
        )
        credential, identity = result.one_or_none() or (None, None)
        candidate_digest = self._digest(client_secret)
        expected_digest = credential.secret_digest if credential is not None else self._dummy_digest
        valid = hmac.compare_digest(candidate_digest, expected_digest)
        if not valid or credential is None or identity is None:
            return None
        credential.last_used_at = datetime.now(UTC)
        scopes = tuple(credential.scopes)
        token = issue_access_token(
            self._token_policy,
            subject=f"service:{identity.id}",
            scopes=scopes,
            principal_type="service",
        )
        await self._audit.record(
            session,
            action="identity.service.token_issued",
            outcome="success",
            organization_id=identity.organization_id,
            principal_id=identity.id,
        )
        return token, int(self._token_policy.access_ttl.total_seconds())
