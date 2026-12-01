"""HTTP acceptance tests for scoped service credentials and revocation."""

import hashlib
import os
from uuid import UUID, uuid4

import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy import select

from zentronic.bootstrap.application import create_app
from zentronic.core.config import Settings
from zentronic.infrastructure.database.models import TaskRecord
from zentronic.infrastructure.database.models_identity import AuditEvent, Membership, Organization
from zentronic.infrastructure.database.models_security import ServiceCredential, SubjectGrant
from zentronic.infrastructure.security.tokens import verify_access_token


pytestmark = pytest.mark.skipif(
    not os.environ.get("ZENTRONIC_DATABASE_URL"),
    reason="Service authentication acceptance tests require PostgreSQL",
)


@pytest.mark.asyncio
async def test_service_credentials_exchange_for_scoped_tokens_and_revoke(tmp_path) -> None:
    """Verify digest storage, scope enforcement, rotation, and immediate revocation.

    Exercise the service identity through its public HTTP contracts.
    """
    settings = Settings(
        environment="test",
        database_url=SecretStr(os.environ["ZENTRONIC_DATABASE_URL"]),
        storage_root=str(tmp_path),
        auth_throttle_key=SecretStr("test-throttle-key-with-more-than-32-bytes"),
        jwt_signing_key=SecretStr("test-jwt-signing-key-32-bytes-long!"),
        jwt_active_key_id="acceptance-key",
        metrics_enabled=False,
    )
    app = create_app(settings)

    async with app.router.lifespan_context(app):
        container = app.state.container
        async with container.session_factory() as session, session.begin():
            organization = Organization(name=f"service-auth-{uuid4()}")
            other_organization = Organization(name=f"service-auth-other-{uuid4()}")
            user = await container.identity.create_user(
                session,
                email=f"service-owner-{uuid4()}@example.test",
                password="Correct-Horse-Battery-Staple-2026!",
            )
            session.add_all((organization, other_organization))
            await session.flush()
            foreign_task = TaskRecord(
                organization_id=other_organization.id,
                task_type="service.foreign-tenant",
                payload={},
            )
            session.add(foreign_task)
            await session.flush()
            foreign_task_id = foreign_task.id
            session.add(
                Membership(
                    organization_id=organization.id,
                    user_id=user.id,
                    role="member",
                )
            )
            session.add_all(
                SubjectGrant(
                    organization_id=organization.id,
                    subject_id=user.id,
                    action=action,
                    resource_type="service_identity",
                )
                for action in ("create", "rotate", "revoke")
            )
            session.add(
                SubjectGrant(
                    organization_id=organization.id,
                    subject_id=user.id,
                    action="submit",
                    resource_type="task",
                )
            )
            session.add_all(
                (
                    SubjectGrant(
                        organization_id=organization.id,
                        subject_id=user.id,
                        action="read",
                        resource_type="task",
                    ),
                    SubjectGrant(
                        organization_id=organization.id,
                        subject_id=user.id,
                        action="read",
                        resource_type="artifact",
                    ),
                )
            )

        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://zentronic.test"
        ) as client:
            login = await client.post(
                "/api/v1/auth/login",
                json={
                    "email": user.email,
                    "password": "Correct-Horse-Battery-Staple-2026!",
                },
            )
            assert login.status_code == 200
            csrf = client.cookies.get("zentronic_csrf")
            assert csrf is not None
            admin_headers = {
                "X-CSRF-Token": csrf,
                "X-Organization-ID": str(organization.id),
            }

            created = await client.post(
                "/api/v1/service-identities",
                headers=admin_headers,
                json={"name": "acceptance-worker", "scopes": ["task:submit", "task:read"]},
            )
            assert created.status_code == 201
            assert created.headers["cache-control"] == "no-store"
            credentials = created.json()
            service_identity_id = credentials["service_identity_id"]
            client_id = credentials["client_id"]
            client_secret = credentials["client_secret"]

            async with container.session_factory() as session:
                credential = await session.scalar(
                    select(ServiceCredential).where(ServiceCredential.client_id == client_id)
                )
                assert credential is not None
                assert (
                    credential.secret_digest
                    == hashlib.sha256(client_secret.encode("utf-8")).hexdigest()
                )
                assert credential.secret_digest != client_secret

            invalid = await client.post(
                "/api/v1/auth/service-token",
                json={"client_id": client_id, "client_secret": "x" * 48},
            )
            assert invalid.status_code == 401
            async with container.session_factory() as session:
                invalid_exchange_audit = await session.scalar(
                    select(AuditEvent).where(
                        AuditEvent.action == "identity.service.token_exchange",
                        AuditEvent.outcome == "failure",
                        AuditEvent.request_id == invalid.headers["X-Request-ID"],
                    )
                )
                assert invalid_exchange_audit is not None

            token_response = await client.post(
                "/api/v1/auth/service-token",
                json={"client_id": client_id, "client_secret": client_secret},
            )
            assert token_response.status_code == 200
            assert token_response.headers["cache-control"] == "no-store"
            token = token_response.json()["access_token"]
            authorization_scheme = token_response.json()["token_type"]
            assert authorization_scheme.casefold() == "bearer"
            assert token_response.json()["expires_in"] <= 900

            assert container.token_policy is not None
            claims = verify_access_token(container.token_policy, token)
            assert claims["sub"] == f"service:{service_identity_id}"
            assert claims["scope"] == "task:read task:submit"

            submitted = await client.post(
                "/api/v1/tasks",
                headers={
                    "Authorization": f"Bearer {token}",
                    "X-Organization-ID": str(other_organization.id),
                },
                json={"task_type": "service.acceptance", "payload": {}},
            )
            assert submitted.status_code == 202
            foreign_read = await client.get(
                f"/api/v1/tasks/{foreign_task_id}",
                headers={"Authorization": f"Bearer {token}"},
            )
            assert foreign_read.status_code == 404
            async with container.session_factory() as session:
                task = await session.get(TaskRecord, UUID(submitted.json()["task_id"]))
                assert task is not None
                assert task.submitted_by_service_identity_id == UUID(service_identity_id)
                assert task.submitted_by_user_id is None
                assert task.organization_id == organization.id

            limited_identity = await client.post(
                "/api/v1/service-identities",
                headers=admin_headers,
                json={"name": "acceptance-read-only", "scopes": ["artifact:read"]},
            )
            assert limited_identity.status_code == 201
            limited_credentials = limited_identity.json()
            limited_exchange = await client.post(
                "/api/v1/auth/service-token",
                json={
                    "client_id": limited_credentials["client_id"],
                    "client_secret": limited_credentials["client_secret"],
                },
            )
            assert limited_exchange.status_code == 200
            limited_token = limited_exchange.json()["access_token"]
            wrong_scope = await client.post(
                "/api/v1/tasks",
                headers={"Authorization": f"Bearer {limited_token}"},
                json={"task_type": "service.wrong-scope", "payload": {}},
            )
            assert wrong_scope.status_code == 403

            foreign_rotation = await client.post(
                f"/api/v1/service-identities/{service_identity_id}/credentials/rotate",
                headers={
                    "X-CSRF-Token": csrf,
                    "X-Organization-ID": str(other_organization.id),
                },
                json={},
            )
            assert foreign_rotation.status_code == 404

            rotated = await client.post(
                f"/api/v1/service-identities/{service_identity_id}/credentials/rotate",
                headers=admin_headers,
                json={},
            )
            assert rotated.status_code == 200
            assert rotated.headers["cache-control"] == "no-store"
            new_credentials = rotated.json()

            old_token = await client.get(
                f"/api/v1/tasks/{submitted.json()['task_id']}",
                headers={"Authorization": f"Bearer {token}"},
            )
            assert old_token.status_code == 401

            old_credential = await client.post(
                "/api/v1/auth/service-token",
                json={"client_id": client_id, "client_secret": client_secret},
            )
            assert old_credential.status_code == 401
            async with container.session_factory() as session:
                rotated_credential_audit = await session.scalar(
                    select(AuditEvent).where(
                        AuditEvent.action == "identity.service.token_exchange",
                        AuditEvent.outcome == "failure",
                        AuditEvent.request_id == old_credential.headers["X-Request-ID"],
                    )
                )
                assert rotated_credential_audit is not None

            new_token_response = await client.post(
                "/api/v1/auth/service-token",
                json={
                    "client_id": new_credentials["client_id"],
                    "client_secret": new_credentials["client_secret"],
                },
            )
            assert new_token_response.status_code == 200
            new_token = new_token_response.json()["access_token"]

            replacement_read = await client.get(
                f"/api/v1/tasks/{submitted.json()['task_id']}",
                headers={"Authorization": f"Bearer {new_token}"},
            )
            assert replacement_read.status_code == 200

            revoked = await client.delete(
                f"/api/v1/service-identities/{service_identity_id}",
                headers=admin_headers,
            )
            assert revoked.status_code == 204

            rejected_after_revocation = await client.post(
                "/api/v1/tasks",
                headers={"Authorization": f"Bearer {new_token}"},
                json={"task_type": "service.after-revocation", "payload": {}},
            )
            assert rejected_after_revocation.status_code == 401
        async with container.session_factory() as session:
            audit_events = list(
                (
                    await session.scalars(
                        select(AuditEvent).where(AuditEvent.organization_id == organization.id)
                    )
                ).all()
            )
            actions = {event.action for event in audit_events}
            assert {
                "identity.service.created",
                "identity.service.token_issued",
                "identity.service.credential_rotated",
                "identity.service.revoked",
            }.issubset(actions)
            sensitive_values = (
                client_secret,
                credentials["client_secret"],
                limited_credentials["client_secret"],
                token,
                limited_token,
                new_credentials["client_secret"],
                new_token,
            )
            for event in audit_events:
                detail = event.detail or ""
                assert all(value not in detail for value in sensitive_values)
