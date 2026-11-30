"""HTTP acceptance for auditing organization authorization denials."""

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
