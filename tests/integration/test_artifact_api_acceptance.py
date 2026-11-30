"""HTTP acceptance for artifact streaming, authorization, and tenant isolation."""

import base64
import os
from uuid import uuid4

import httpx
import pytest
from pydantic import SecretStr

from zentronic.bootstrap.application import create_app
from zentronic.core.config import Settings
from zentronic.infrastructure.database.models_identity import Membership, Organization
from zentronic.infrastructure.database.models_security import SubjectGrant


pytestmark = pytest.mark.skipif(
    not os.environ.get("ZENTRONIC_DATABASE_URL"),
    reason="Artifact API acceptance tests require PostgreSQL",
)


@pytest.mark.asyncio
async def test_artifact_api_streams_versions_and_enforces_tenant_authorization(tmp_path) -> None:
    """The API streams artifacts, requires CSRF for mutations, and denies other tenants."""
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
    email = f"artifact-api-{uuid4()}@example.test"
    password = "Correct-Horse-Battery-Staple-2026!"  # noqa: S105 - deterministic test credential

    async with app.router.lifespan_context(app):
        container = app.state.container
        async with container.session_factory() as session, session.begin():
            organization = Organization(name=f"artifact-api-{uuid4()}")
            other_organization = Organization(name=f"artifact-api-other-{uuid4()}")
            user = await container.identity.create_user(
                session,
                email=email,
                password=password,
            )
            session.add_all((organization, other_organization))
            await session.flush()
            session.add_all(
                (
                    Membership(organization_id=organization.id, user_id=user.id, role="member"),
                    Membership(
                        organization_id=other_organization.id,
                        user_id=user.id,
                        role="member",
                    ),
                )
            )
            session.add_all(
                SubjectGrant(
                    organization_id=organization.id,
                    subject_id=user.id,
                    action=action,
                    resource_type="artifact",
                )
                for action in ("create", "read", "update", "delete")
            )
            organization_id = organization.id
            other_organization_id = other_organization.id

        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://zentronic.test",
        ) as client:
            login = await client.post(
                "/api/v1/auth/login",
                json={"email": email, "password": password},
            )
            assert login.status_code == 200
            csrf = client.cookies.get("zentronic_csrf")
            assert csrf is not None
            headers = {
                "X-Organization-ID": str(organization_id),
                "X-CSRF-Token": csrf,
                "X-Artifact-Name": "acceptance-api.bin",
                "Content-Type": "application/octet-stream",
            }

            created = await client.post(
                "/api/v1/artifacts",
                content=b"first-api-version",
                headers=headers,
            )
            assert created.status_code == 201
            artifact_id = created.json()["artifact_id"]
            assert created.json()["version"] == 1
            assert created.json()["size_bytes"] == len(b"first-api-version")

            downloaded = await client.get(
                f"/api/v1/artifacts/{artifact_id}",
                headers={"X-Organization-ID": str(organization_id)},
            )
            assert downloaded.status_code == 200
            assert downloaded.content == b"first-api-version"
            assert downloaded.headers["cache-control"] == "no-store"
            assert downloaded.headers["x-artifact-version"] == "1"
            assert downloaded.headers["etag"].startswith('"')

            denied = await client.get(
                f"/api/v1/artifacts/{artifact_id}",
                headers={"X-Organization-ID": str(other_organization_id)},
            )
            assert denied.status_code == 404

            versioned = await client.post(
                f"/api/v1/artifacts/{artifact_id}/versions",
                content=b"second-api-version",
                headers={
                    "X-Organization-ID": str(organization_id),
                    "X-CSRF-Token": csrf,
                    "Content-Type": "application/octet-stream",
                },
            )
            assert versioned.status_code == 201
            assert versioned.json()["version"] == 2

            latest = await client.get(
                f"/api/v1/artifacts/{artifact_id}",
                headers={"X-Organization-ID": str(organization_id)},
            )
            assert latest.status_code == 200
            assert latest.content == b"second-api-version"
            assert latest.headers["x-artifact-version"] == "2"

            # Exercise the HTTP boundary with a deliberately small storage limit so
            # the acceptance test does not need to allocate a large request body.
            existing_files = {path for path in tmp_path.rglob("*") if path.is_file()}
            container.storage._max_artifact_bytes = 4

            oversized_create = await client.post(
                "/api/v1/artifacts",
                content=b"12345",
                headers={
                    "X-Organization-ID": str(organization_id),
                    "X-CSRF-Token": csrf,
                    "X-Artifact-Name": "oversized-create.bin",
                    "Content-Type": "application/octet-stream",
                },
            )
            assert oversized_create.status_code == 413
            assert {path for path in tmp_path.rglob("*") if path.is_file()} == existing_files

            oversized_version = await client.post(
                f"/api/v1/artifacts/{artifact_id}/versions",
                content=b"12345",
                headers={
                    "X-Organization-ID": str(organization_id),
                    "X-CSRF-Token": csrf,
                    "Content-Type": "application/octet-stream",
                },
            )
            assert oversized_version.status_code == 413
            assert {path for path in tmp_path.rglob("*") if path.is_file()} == existing_files

            latest_after_rejection = await client.get(
                f"/api/v1/artifacts/{artifact_id}",
                headers={"X-Organization-ID": str(organization_id)},
            )
            assert latest_after_rejection.status_code == 200
            assert latest_after_rejection.content == b"second-api-version"
            assert latest_after_rejection.headers["x-artifact-version"] == "2"

            deleted = await client.delete(
                f"/api/v1/artifacts/{artifact_id}",
                headers={
                    "X-Organization-ID": str(organization_id),
                    "X-CSRF-Token": csrf,
                },
            )
            assert deleted.status_code == 204

            missing = await client.get(
                f"/api/v1/artifacts/{artifact_id}",
                headers={"X-Organization-ID": str(organization_id)},
            )
            assert missing.status_code == 404
