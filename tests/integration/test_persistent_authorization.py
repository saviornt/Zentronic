"""PostgreSQL integration coverage for persisted organization authorization."""

import os
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from zentronic.core.config import get_settings
from zentronic.infrastructure.database.engine import create_database_engine
from zentronic.infrastructure.database.models_identity import Membership, Organization, User
from zentronic.infrastructure.database.models_security import (
    MembershipRole,
    SecurityPermission,
    SecurityRole,
    SecurityRolePermission,
    SubjectGrant,
)
from zentronic.subsystems.authorization.policy import AuthorizationDenied, Principal
from zentronic.subsystems.authorization.service import PersistentAuthorizationService


pytestmark = pytest.mark.skipif(
    not os.environ.get("ZENTRONIC_DATABASE_URL"),
    reason="PostgreSQL integration tests require ZENTRONIC_DATABASE_URL",
)


async def _assert_denied(
    service: PersistentAuthorizationService,
    session: AsyncSession,
    principal: Principal,
    *,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
) -> None:
    """Assert denial without retaining a pytest exception traceback and session."""
    try:
        await service.authorize(
            session,
            principal,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
        )
    except AuthorizationDenied:
        return
    pytest.fail("Expected authorization to be denied")


@pytest.mark.asyncio
async def test_persisted_roles_and_grants_are_organization_scoped() -> None:
    """Role membership and direct grants cannot authorize a different tenant."""
    engine = create_database_engine(get_settings())
    factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    try:
        async with factory() as session:
            await session.begin()
            organization_a = Organization(name=f"authz-a-{uuid4()}")
            organization_b = Organization(name=f"authz-b-{uuid4()}")
            user = User(
                email=f"authz-{uuid4()}@example.test",
                password_hash="test-only-not-used",
            )
            session.add_all([organization_a, organization_b, user])
            await session.flush()
            membership_a = Membership(
                organization_id=organization_a.id,
                user_id=user.id,
                role="member",
            )
            membership_b = Membership(
                organization_id=organization_b.id,
                user_id=user.id,
                role="member",
            )
            permission = SecurityPermission(
                permission_key=f"test_{uuid4().hex[:12]}:read",
                description="Integration-test permission",
            )
            role = SecurityRole(
                organization_id=organization_a.id,
                name=f"test-role-{uuid4().hex[:8]}",
                is_system=False,
            )
            session.add_all([membership_a, membership_b, permission, role])
            await session.flush()
            session.add_all(
                [
                    SecurityRolePermission(role_id=role.id, permission_id=permission.id),
                    MembershipRole(membership_id=membership_a.id, role_id=role.id),
                ]
            )
            await session.flush()
            service = PersistentAuthorizationService()
            principal_a = Principal(user.id, organization_a.id)
            principal_b = Principal(user.id, organization_b.id)
            resource_type, action = permission.permission_key.split(":", 1)
            await service.authorize(
                session,
                principal_a,
                action=action,
                resource_type=resource_type,
            )
            await _assert_denied(
                service,
                session,
                principal_b,
                action=action,
                resource_type=resource_type,
            )
            assignment = await session.scalar(
                select(MembershipRole).where(
                    MembershipRole.membership_id == membership_a.id,
                    MembershipRole.role_id == role.id,
                )
            )
            assert assignment is not None
            await session.delete(assignment)
            await session.flush()
            await _assert_denied(
                service,
                session,
                principal_a,
                action=action,
                resource_type=resource_type,
            )
            session.add(
                SubjectGrant(
                    organization_id=organization_b.id,
                    subject_id=user.id,
                    action=action,
                    resource_type=resource_type,
                )
            )
            await session.flush()
            await service.authorize(
                session,
                principal_b,
                action=action,
                resource_type=resource_type,
            )
            await _assert_denied(
                service,
                session,
                principal_a,
                action=action,
                resource_type=resource_type,
            )
            await session.rollback()
            await session.close()
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_direct_grants_enforce_resource_expiry_revocation_and_tenant_scope() -> None:
    """Direct grants apply only to their resource, tenant, and active time window."""
    engine = create_database_engine(get_settings())
    factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    try:
        async with factory() as session, session.begin():
            organization_a = Organization(name=f"grant-scope-a-{uuid4()}")
            organization_b = Organization(name=f"grant-scope-b-{uuid4()}")
            user = User(
                email=f"grant-scope-{uuid4()}@example.test",
                password_hash="test-only-not-used",
            )
            session.add_all((organization_a, organization_b, user))
            await session.flush()
            session.add_all(
                (
                    Membership(
                        organization_id=organization_a.id,
                        user_id=user.id,
                        role="member",
                    ),
                    Membership(
                        organization_id=organization_b.id,
                        user_id=user.id,
                        role="member",
                    ),
                )
            )
            await session.flush()
            now = datetime.now(UTC)
            grant = SubjectGrant(
                organization_id=organization_a.id,
                subject_id=user.id,
                action="read",
                resource_type="artifact",
                resource_id="artifact:owned",
                expires_at=now + timedelta(minutes=5),
            )
            session.add(grant)
            await session.flush()

            service = PersistentAuthorizationService()
            principal_a = Principal(user.id, organization_a.id)
            principal_b = Principal(user.id, organization_b.id)

            await service.authorize(
                session,
                principal_a,
                action="read",
                resource_type="artifact",
                resource_id="artifact:owned",
            )
            await _assert_denied(
                service,
                session,
                principal_a,
                action="read",
                resource_type="artifact",
                resource_id="artifact:other",
            )
            await _assert_denied(
                service,
                session,
                principal_a,
                action="read",
                resource_type="artifact",
            )
            await _assert_denied(
                service,
                session,
                principal_b,
                action="read",
                resource_type="artifact",
                resource_id="artifact:owned",
            )

            grant.expires_at = now - timedelta(seconds=1)
            await session.flush()
            await _assert_denied(
                service,
                session,
                principal_a,
                action="read",
                resource_type="artifact",
                resource_id="artifact:owned",
            )

            grant.expires_at = now + timedelta(minutes=5)
            grant.revoked_at = datetime.now(UTC)
            await session.flush()
            await _assert_denied(
                service,
                session,
                principal_a,
                action="read",
                resource_type="artifact",
                resource_id="artifact:owned",
            )
    finally:
        await engine.dispose()
