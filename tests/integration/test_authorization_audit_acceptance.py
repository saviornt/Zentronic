"""HTTP acceptance for auditing organization authorization denials."""

import base64
import os
import time
from uuid import uuid4

import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy import select

from zentronic.bootstrap.application import create_app
from zentronic.core.config import Settings
from zentronic.infrastructure.database.models_identity import AuditEvent, Membership, Organization
from zentronic.infrastructure.database.models_security import (
    MembershipRole,
    SecurityRole,
    SubjectGrant,
)
from zentronic.infrastructure.security.mfa import totp_code


pytestmark = pytest.mark.skipif(
    not os.environ.get("ZENTRONIC_DATABASE_URL"),
    reason="Authorization audit acceptance requires PostgreSQL",
)


@pytest.mark.asyncio
async def test_non_admin_organization_access_is_denied_and_audited(tmp_path) -> None:
    """A member cannot list organization roles and the denial is durably audited."""
    settings = Settings(
        environment="test",
        database_url=SecretStr(os.environ["ZENTRONIC_DATABASE_URL"]),
        storage_root=str(tmp_path),
        secrets_master_key=SecretStr(
            base64.urlsafe_b64encode(b"zentronic-test-encryption-key!!!").decode("ascii")
        ),
        auth_throttle_key=SecretStr("test-throttle-key-with-more-than-32-bytes"),
        metrics_enabled=False,
    )
    app = create_app(settings)
    password = "Correct-Horse-Battery-Staple-2026!"  # noqa: S105 - deterministic test credential

    async with app.router.lifespan_context(app):
        container = app.state.container
        async with container.session_factory() as session, session.begin():
            organization = Organization(name=f"authorization-audit-{uuid4()}")
            user = await container.identity.create_user(
                session,
                email=f"authorization-audit-{uuid4()}@example.test",
                password=password,
            )
            session.add(organization)
            await session.flush()
            session.add(
                Membership(
                    organization_id=organization.id,
                    user_id=user.id,
                    role="member",
                )
            )
            organization_id = organization.id

        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://zentronic.test",
        ) as client:
            login = await client.post(
                "/api/v1/auth/login",
                json={
                    "email": user.email,
                    "password": password,
                },
            )
            assert login.status_code == 200

            denied = await client.get(
                "/api/v1/authorization/roles",
                headers={"X-Organization-ID": str(organization_id)},
            )
            assert denied.status_code == 403
            request_id = denied.headers["X-Request-ID"]

        async with container.session_factory() as session:
            event = await session.scalar(
                select(AuditEvent).where(
                    AuditEvent.action == "authorization.organization_admin",
                    AuditEvent.outcome == "denied",
                    AuditEvent.organization_id == organization_id,
                    AuditEvent.principal_id == user.id,
                    AuditEvent.request_id == request_id,
                )
            )
            assert event is not None


@pytest.mark.asyncio
async def test_authorization_admin_routes_cannot_mutate_another_organization(
    tmp_path,
) -> None:
    """Role assignment and direct-grant administration remain tenant-scoped."""
    settings = Settings(
        environment="test",
        database_url=SecretStr(os.environ["ZENTRONIC_DATABASE_URL"]),
        storage_root=str(tmp_path),
        secrets_master_key=SecretStr(
            base64.urlsafe_b64encode(b"zentronic-test-encryption-key!!!").decode("ascii")
        ),
        auth_throttle_key=SecretStr("test-throttle-key-with-more-than-32-bytes"),
        metrics_enabled=False,
    )
    app = create_app(settings)
    password = "Correct-Horse-Battery-Staple-2026!"  # noqa: S105 - deterministic test credential

    async with app.router.lifespan_context(app):
        container = app.state.container
        async with container.session_factory() as session, session.begin():
            organization_a = Organization(name=f"authorization-admin-a-{uuid4()}")
            organization_b = Organization(name=f"authorization-admin-b-{uuid4()}")
            admin = await container.identity.create_user(
                session,
                email=f"authorization-admin-{uuid4()}@example.test",
                password=password,
            )
            foreign_member = await container.identity.create_user(
                session,
                email=f"authorization-foreign-{uuid4()}@example.test",
                password=password,
            )
            session.add_all((organization_a, organization_b))
            await session.flush()
            admin_membership = Membership(
                organization_id=organization_a.id,
                user_id=admin.id,
                role="admin",
            )
            foreign_membership = Membership(
                organization_id=organization_b.id,
                user_id=foreign_member.id,
                role="member",
            )
            foreign_role = SecurityRole(
                organization_id=organization_b.id,
                name=f"foreign-role-{uuid4().hex[:8]}",
                is_system=False,
            )
            foreign_grant = SubjectGrant(
                organization_id=organization_b.id,
                subject_id=foreign_member.id,
                action="read",
                resource_type="artifact",
            )
            session.add_all((admin_membership, foreign_membership, foreign_role, foreign_grant))
            await session.flush()
            foreign_member_id = foreign_member.id
            foreign_membership_id = foreign_membership.id
            foreign_role_id = foreign_role.id
            foreign_grant_id = foreign_grant.id
            organization_a_id = organization_a.id

        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://zentronic.test",
        ) as client:
            login = await client.post(
                "/api/v1/auth/login",
                json={"email": admin.email, "password": password},
            )
            assert login.status_code == 200
            assert login.json()["mfa_setup_required"] is True
            csrf = client.cookies.get("zentronic_csrf")
            assert csrf is not None

            enrollment = await client.post(
                "/api/v1/auth/mfa/totp/enroll",
                headers={"X-CSRF-Token": csrf},
            )
            assert enrollment.status_code == 200
            secret = enrollment.json()["secret"]
            confirmation = await client.post(
                "/api/v1/auth/mfa/totp/confirm",
                json={"code": totp_code(secret)},
                headers={"X-CSRF-Token": csrf},
            )
            assert confirmation.status_code == 200
            csrf = client.cookies.get("zentronic_csrf")
            assert csrf is not None
            logout = await client.post(
                "/api/v1/auth/logout",
                headers={"X-CSRF-Token": csrf},
            )
            assert logout.status_code == 204

            login_with_mfa = await client.post(
                "/api/v1/auth/login",
                json={
                    "email": admin.email,
                    "password": password,
                    "totp_code": totp_code(secret, timestamp=int(time.time()) + 30),
                },
            )
            assert login_with_mfa.status_code == 200
            csrf = client.cookies.get("zentronic_csrf")
            assert csrf is not None
            headers = {
                "X-Organization-ID": str(organization_a_id),
                "X-CSRF-Token": csrf,
            }
            admin_access = await client.get(
                "/api/v1/authorization/roles",
                headers={"X-Organization-ID": str(organization_a_id)},
            )
            assert admin_access.status_code == 200

            cross_tenant_assignment = await client.post(
                "/api/v1/authorization/role-assignments",
                headers=headers,
                cookies={"zentronic_csrf": csrf},
                json={
                    "membership_id": str(foreign_membership_id),
                    "role_id": str(foreign_role_id),
                },
            )
            assert cross_tenant_assignment.status_code == 404

            cross_tenant_grant = await client.post(
                "/api/v1/authorization/grants",
                headers=headers,
                cookies={"zentronic_csrf": csrf},
                json={
                    "subject_id": str(foreign_member_id),
                    "action": "read",
                    "resource_type": "artifact",
                },
            )
            assert cross_tenant_grant.status_code == 404

            cross_tenant_revoke = await client.delete(
                f"/api/v1/authorization/grants/{foreign_grant_id}",
                headers=headers,
                cookies={"zentronic_csrf": csrf},
            )
            assert cross_tenant_revoke.status_code == 404

        async with container.session_factory() as session:
            persisted_membership = await session.get(Membership, foreign_membership_id)
            persisted_role = await session.get(SecurityRole, foreign_role_id)
            persisted_grant = await session.get(SubjectGrant, foreign_grant_id)
            assignment = await session.scalar(
                select(MembershipRole).where(
                    MembershipRole.membership_id == foreign_membership_id,
                    MembershipRole.role_id == foreign_role_id,
                )
            )
            assert persisted_membership is not None
            assert persisted_role is not None
            assert persisted_grant is not None
            assert persisted_grant.revoked_at is None
            assert assignment is None
