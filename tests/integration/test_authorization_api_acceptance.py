"""HTTP acceptance coverage for role administration, immediate revocation, and audit."""

import base64
import os
from uuid import uuid4

import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy import select

from zentronic.bootstrap.application import create_app
from zentronic.core.config import Settings
from zentronic.infrastructure.database.models_identity import AuditEvent, Membership, Organization
from zentronic.infrastructure.database.models_security import SecurityPermission
from zentronic.infrastructure.security.mfa import totp_code


pytestmark = pytest.mark.skipif(
    not os.environ.get("ZENTRONIC_DATABASE_URL"),
    reason="Authorization API acceptance tests require PostgreSQL",
)


@pytest.mark.asyncio
async def test_role_assignment_revocation_takes_effect_and_is_audited(tmp_path) -> None:
    """A role grant authorizes a member until an admin revokes it through the API."""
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

    async with app.router.lifespan_context(app):
        container = app.state.container
        async with container.session_factory() as session, session.begin():
            organization = Organization(name=f"authorization-api-{uuid4()}")
            admin = await container.identity.create_user(
                session,
                email=f"authorization-admin-{uuid4()}@example.test",
                password="Admin-Authorization-2026!",
            )
            member = await container.identity.create_user(
                session,
                email=f"authorization-member-{uuid4()}@example.test",
                password="Member-Authorization-2026!",
            )
            session.add(organization)
            await session.flush()
            admin_membership = Membership(
                organization_id=organization.id,
                user_id=admin.id,
                role="admin",
            )
            member_membership = Membership(
                organization_id=organization.id,
                user_id=member.id,
                role="member",
            )
            session.add_all(
                [
                    admin_membership,
                    member_membership,
                    SecurityPermission(
                        permission_key="acceptance:read",
                        description="Acceptance-only authorization permission",
                    ),
                ]
            )
            await session.flush()

        async with (
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app),
                base_url="http://zentronic.test",
            ) as admin_client,
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app),
                base_url="http://zentronic.test",
            ) as member_client,
        ):
            admin_login = await admin_client.post(
                "/api/v1/auth/login",
                json={
                    "email": admin.email,
                    "password": "Admin-Authorization-2026!",
                },
            )
            assert admin_login.status_code == 200
            assert admin_login.json()["mfa_setup_required"] is True
            admin_csrf = admin_client.cookies.get("zentronic_csrf")
            assert admin_csrf is not None
            enrollment = await admin_client.post(
                "/api/v1/auth/mfa/totp/enroll",
                headers={"X-CSRF-Token": admin_csrf},
            )
            assert enrollment.status_code == 200
            confirmation = await admin_client.post(
                "/api/v1/auth/mfa/totp/confirm",
                json={"code": totp_code(enrollment.json()["secret"])},
                headers={"X-CSRF-Token": admin_csrf},
            )
            assert confirmation.status_code == 200
            admin_csrf = admin_client.cookies.get("zentronic_csrf")
            assert admin_csrf is not None

            member_login = await member_client.post(
                "/api/v1/auth/login",
                json={
                    "email": member.email,
                    "password": "Member-Authorization-2026!",
                },
            )
            assert member_login.status_code == 200
            member_csrf = member_client.cookies.get("zentronic_csrf")
            assert member_csrf is not None

            organization_headers = {
                "X-Organization-ID": str(organization.id),
                "X-CSRF-Token": admin_csrf,
            }
            created_role = await admin_client.post(
                "/api/v1/authorization/roles",
                headers=organization_headers,
                json={
                    "name": "acceptance-reader",
                    "description": "Temporary acceptance role",
                    "permissions": ["acceptance:read"],
                },
            )
            assert created_role.status_code == 201, created_role.text
            role_id = created_role.json()["role_id"]

            assigned = await admin_client.post(
                "/api/v1/authorization/role-assignments",
                headers=organization_headers,
                json={
                    "membership_id": str(member_membership.id),
                    "role_id": role_id,
                },
            )
            assert assigned.status_code == 201

            member_headers = {
                "X-Organization-ID": str(organization.id),
                "X-CSRF-Token": member_csrf,
            }
            allowed = await member_client.post(
                "/api/v1/authorization/check",
                headers=member_headers,
                json={"action": "read", "resource_type": "acceptance"},
            )
            assert allowed.status_code == 200
            assert allowed.json() == {"allowed": True}

            revoked = await admin_client.delete(
                f"/api/v1/authorization/role-assignments/{member_membership.id}/{role_id}",
                headers=organization_headers,
            )
            assert revoked.status_code == 204

            denied = await member_client.post(
                "/api/v1/authorization/check",
                headers=member_headers,
                json={"action": "read", "resource_type": "acceptance"},
            )
            assert denied.status_code == 200
            assert denied.json() == {"allowed": False}

        async with container.session_factory() as session:
            audit_events = list(
                (
                    await session.scalars(
                        select(AuditEvent).where(
                            AuditEvent.organization_id == organization.id,
                            AuditEvent.principal_id == admin.id,
                            AuditEvent.action.in_(
                                (
                                    "authorization.role.created",
                                    "authorization.role.assigned",
                                    "authorization.role.revoked",
                                )
                            ),
                        )
                    )
                ).all()
            )
            assert {event.action for event in audit_events} == {
                "authorization.role.created",
                "authorization.role.assigned",
                "authorization.role.revoked",
            }
