"""HTTP acceptance coverage for tenant-scoped secret and artifact endpoints."""

import base64
import os
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import event
from sqlalchemy.orm import Session
from pydantic import SecretStr

from zentronic.bootstrap.application import create_app
from zentronic.core.config import Settings
from zentronic.infrastructure.database.models_identity import Membership, Organization
from zentronic.infrastructure.database.models_security import SubjectGrant


pytestmark = pytest.mark.skipif(
    not os.environ.get("ZENTRONIC_DATABASE_URL"),
    reason="Storage API acceptance tests require PostgreSQL",
)


@pytest.mark.asyncio
async def test_secret_and_artifact_http_contracts_enforce_tenant_authorization(
    tmp_path, monkeypatch
) -> None:
    """Exercise public secret/artifact routes, CSRF, versions, and cross-tenant denial."""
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
            organization = Organization(name=f"storage-api-{uuid4()}")
            other_organization = Organization(name=f"storage-api-other-{uuid4()}")
            user = await container.identity.create_user(
                session,
                email=f"storage-api-{uuid4()}@example.test",
                password="Correct-Horse-Battery-Staple-2026!",
            )
            peer = await container.identity.create_user(
                session,
                email=f"storage-api-peer-{uuid4()}@example.test",
                password="Correct-Horse-Battery-Staple-2026!",
            )
            session.add_all([organization, other_organization])
            await session.flush()
            session.add_all(
                [
                    Membership(organization_id=organization.id, user_id=user.id, role="member"),
                    Membership(organization_id=organization.id, user_id=peer.id, role="member"),
                    Membership(
                        organization_id=other_organization.id,
                        user_id=user.id,
                        role="member",
                    ),
                ]
            )
            session.add_all(
                SubjectGrant(
                    organization_id=organization.id,
                    subject_id=user.id,
                    action=action,
                    resource_type=resource_type,
                )
                for resource_type, actions in {
                    "secret": ("create", "read", "update", "delete"),
                    "artifact": ("create", "read", "update", "delete"),
                }.items()
                for action in actions
            )

            session.add_all(
                SubjectGrant(
                    organization_id=organization.id,
                    subject_id=peer.id,
                    action=action,
                    resource_type="secret",
                )
                for action in ("create", "read", "update", "delete")
            )

        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://zentronic.test",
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
            headers = {
                "X-CSRF-Token": csrf,
                "X-Organization-ID": str(organization.id),
            }

            created_secret = await client.post(
                "/api/v1/secrets",
                headers=headers,
                json={"name": "api-secret", "value": "secret-value"},
            )
            assert created_secret.status_code == 201
            secret_id = created_secret.json()["secret_id"]

            read_secret = await client.post(f"/api/v1/secrets/{secret_id}/read", headers=headers)
            assert read_secret.status_code == 200
            assert read_secret.json()["value"] == "secret-value"

            denied_secret = await client.post(
                f"/api/v1/secrets/{secret_id}/read",
                headers={**headers, "X-Organization-ID": str(other_organization.id)},
            )
            assert denied_secret.status_code == 404

            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://zentronic.test"
            ) as peer_client:
                peer_login = await peer_client.post(
                    "/api/v1/auth/login",
                    json={"email": peer.email, "password": "Correct-Horse-Battery-Staple-2026!"},
                )
                assert peer_login.status_code == 200
                peer_headers = {
                    **headers,
                    "X-CSRF-Token": peer_client.cookies["zentronic_csrf"],
                }
                private_path = f"/api/v1/secrets/{secret_id}"
                peer_read = await peer_client.post(f"{private_path}/read", headers=peer_headers)
                peer_update = await peer_client.put(
                    private_path, headers=peer_headers, json={"value": "unrelated"}
                )
                peer_delete = await peer_client.delete(private_path, headers=peer_headers)
                assert (
                    peer_read.status_code
                    == peer_update.status_code
                    == peer_delete.status_code
                    == 404
                )
                peer_create = await peer_client.post(
                    "/api/v1/secrets",
                    headers=peer_headers,
                    json={"name": "api-secret", "value": "unrelated"},
                )
                assert peer_create.status_code == 201
                assert peer_create.json()["secret_id"] != secret_id

            updated_secret = await client.put(
                f"/api/v1/secrets/{secret_id}",
                headers=headers,
                json={"value": "updated-secret"},
            )
            assert updated_secret.status_code == 200
            assert updated_secret.json()["version"] == 2

            created_artifact = await client.post(
                "/api/v1/artifacts",
                headers={**headers, "X-Artifact-Name": "api-artifact.bin"},
                content=b"first-content",
            )
            assert created_artifact.status_code == 201
            artifact_id = created_artifact.json()["artifact_id"]

            downloaded = await client.get(f"/api/v1/artifacts/{artifact_id}", headers=headers)
            assert downloaded.status_code == 200
            assert downloaded.content == b"first-content"
            assert "no-store" in downloaded.headers["cache-control"]

            denied_artifact = await client.get(
                f"/api/v1/artifacts/{artifact_id}",
                headers={**headers, "X-Organization-ID": str(other_organization.id)},
            )
            assert denied_artifact.status_code == 404

            new_version = await client.post(
                f"/api/v1/artifacts/{artifact_id}/versions",
                headers=headers,
                content=b"second-content",
            )
            assert new_version.status_code == 201
            assert new_version.json()["version"] == 2

            latest = await client.get(f"/api/v1/artifacts/{artifact_id}", headers=headers)
            assert latest.status_code == 200
            assert latest.content == b"second-content"

            existing_files = {path for path in tmp_path.rglob("*") if path.is_file()}
            original_create = container.artifact_service.create

            async def create_then_fail_commit(session, principal, *, name, chunks, media_type):
                result = await original_create(
                    session,
                    principal,
                    name=name,
                    chunks=chunks,
                    media_type=media_type,
                )
                session.sync_session.info["force_artifact_commit_failure"] = True
                return result

            def fail_marked_commit(session: Session) -> None:
                if session.info.pop("force_artifact_commit_failure", False):
                    raise RuntimeError("forced artifact metadata commit failure")

            event.listen(Session, "before_commit", fail_marked_commit)
            monkeypatch.setattr(container.artifact_service, "create", create_then_fail_commit)
            try:
                with pytest.raises(RuntimeError, match="forced artifact metadata commit failure"):
                    await client.post(
                        "/api/v1/artifacts",
                        headers={**headers, "X-Artifact-Name": "rolled-back-artifact.bin"},
                        content=b"must-be-compensated",
                    )
            finally:
                event.remove(Session, "before_commit", fail_marked_commit)

            remaining_files = {path for path in tmp_path.rglob("*") if path.is_file()}
            assert remaining_files == existing_files

            deleted_secret = await client.delete(f"/api/v1/secrets/{secret_id}", headers=headers)
            assert deleted_secret.status_code == 204

            deleted_artifact = await client.delete(
                f"/api/v1/artifacts/{artifact_id}", headers=headers
            )
            assert deleted_artifact.status_code == 204
