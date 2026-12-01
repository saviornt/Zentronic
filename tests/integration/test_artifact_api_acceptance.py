"""HTTP acceptance for artifact streaming, authorization, and tenant isolation."""

import asyncio
import base64
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
import os
from pathlib import Path
import shutil
import socket
import subprocess  # noqa: S404 - runs disposable reference Docker ingress
from uuid import UUID, uuid4

import httpx
import pytest
import uvicorn
from fastapi import FastAPI
from sqlalchemy import func, select
from pydantic import SecretStr

from zentronic.bootstrap.application import create_app
from zentronic.core.config import Settings
from zentronic.infrastructure.security.mfa import totp_code
from zentronic.infrastructure.database.models_identity import Membership, Organization
from zentronic.infrastructure.database.models_security import (
    ArtifactRecord,
    ArtifactShare,
    ArtifactVersion,
    SubjectGrant,
)


pytestmark = pytest.mark.skipif(
    not os.environ.get("ZENTRONIC_DATABASE_URL"),
    reason="Artifact API acceptance tests require PostgreSQL",
)


@asynccontextmanager
async def _artifact_client(
    app: FastAPI, tmp_path: Path, ingress: bool
) -> AsyncIterator[httpx.AsyncClient]:
    if not ingress:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://zentronic.test"
        ) as client:
            yield client
        return

    docker = shutil.which("docker")
    if docker is None:
        raise RuntimeError("Docker is required for the reference ingress check")

    async def run_docker(*args: str) -> str:
        result = await asyncio.to_thread(
            subprocess.run,  # noqa: S603 - fixed Docker commands and isolated test resources
            [docker, *args],
            check=True,
            capture_output=True,
            text=True,
            timeout=60,
        )
        return result.stdout.strip()

    with socket.socket() as upstream, socket.socket() as ingress_port:
        upstream.bind(("127.0.0.1", 0))
        ingress_port.bind(("127.0.0.1", 0))
        upstream_port = upstream.getsockname()[1]
        proxy_port = ingress_port.getsockname()[1]
        config_path = tmp_path / "reference-nginx.conf"
        config_path.write_text(
            f"server {{ listen 127.0.0.1:{proxy_port}; "
            "access_log off; "
            "location /api/v1/artifacts { client_max_body_size 32; "
            f"proxy_pass http://127.0.0.1:{upstream_port}; }} "
            f"location / {{ proxy_pass http://127.0.0.1:{upstream_port}; }} }}\n",
            encoding="ascii",
        )
        server = uvicorn.Server(uvicorn.Config(app, lifespan="off", access_log=False))
        serving = asyncio.create_task(server.serve(sockets=[upstream]))
        container_id = None
        try:
            container_id = await run_docker("create", "--network", "host", "nginx:stable-alpine")
            await run_docker(
                "cp", str(config_path), f"{container_id}:/etc/nginx/conf.d/default.conf"
            )
            ingress_port.close()
            await run_docker("start", container_id)
            async with httpx.AsyncClient(
                base_url=f"http://127.0.0.1:{proxy_port}", trust_env=False
            ) as client:
                async with asyncio.timeout(15):
                    while True:
                        try:
                            if (await client.get("/api/v1/health/ready")).status_code == 200:
                                break
                        except httpx.ConnectError:
                            pass
                        await asyncio.sleep(0.1)
                yield client
        finally:
            server.should_exit = True
            try:
                if container_id is not None:
                    await run_docker("rm", "-f", container_id)
            finally:
                await serving


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "ingress",
    [
        pytest.param(False, id="application"),
        pytest.param(
            True,
            id="nginx",
            marks=pytest.mark.skipif(
                os.environ.get("ZENTRONIC_REFERENCE_INGRESS") != "1",
                reason="Reference ingress runs with ZENTRONIC_REFERENCE_INGRESS=1 and Docker",
            ),
        ),
    ],
)
async def test_artifact_api_streams_versions_and_enforces_tenant_authorization(
    tmp_path: Path, ingress: bool
) -> None:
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

        async with _artifact_client(app, tmp_path, ingress) as client:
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
            if not ingress:
                container.storage._max_artifact_bytes = 4
            oversized_payload = b"x" * (33 if ingress else 5)

            oversized_create = await client.post(
                "/api/v1/artifacts",
                content=oversized_payload,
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
                content=oversized_payload,
                headers={
                    "X-Organization-ID": str(organization_id),
                    "X-CSRF-Token": csrf,
                    "Content-Type": "application/octet-stream",
                },
            )
            assert oversized_version.status_code == 413
            assert {path for path in tmp_path.rglob("*") if path.is_file()} == existing_files
            if ingress:
                for response in (oversized_create, oversized_version):
                    assert response.headers["server"].startswith("nginx")
                    assert "x-request-id" not in response.headers

            async with container.session_factory() as session:
                assert (
                    await session.scalar(
                        select(func.count(ArtifactRecord.id)).where(
                            ArtifactRecord.organization_id == organization_id
                        )
                    )
                    == 1
                )
                assert (
                    await session.scalar(
                        select(func.count(ArtifactVersion.id)).where(
                            ArtifactVersion.artifact_id == UUID(artifact_id)
                        )
                    )
                    == 2
                )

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


@pytest.mark.asyncio
async def test_private_artifact_sharing_requires_owner_and_expires_or_revokes(
    tmp_path: Path,
) -> None:
    """Broad tenant grants never share artifacts and specific owner grants are revocable."""
    settings = Settings(
        environment="test",
        database_url=SecretStr(os.environ["ZENTRONIC_DATABASE_URL"]),
        storage_root=str(tmp_path),
        secrets_master_key=SecretStr(base64.urlsafe_b64encode(os.urandom(32)).decode("ascii")),
        auth_throttle_key=SecretStr("artifact-share-test-key-more-than-32-bytes"),
        metrics_enabled=False,
    )
    app = create_app(settings)
    owner_email = f"artifact-owner-{uuid4()}@example.test"
    peer_email = f"artifact-peer-{uuid4()}@example.test"
    outsider_email = f"artifact-outsider-{uuid4()}@example.test"
    password = "Correct-Horse-Battery-Staple-2026!"  # noqa: S105 - test fixture

    async with app.router.lifespan_context(app):
        container = app.state.container
        async with container.session_factory() as session, session.begin():
            tenant = Organization(name=f"artifact-share-{uuid4()}")
            foreign_tenant = Organization(name=f"artifact-share-{uuid4()}")
            owner = await container.identity.create_user(
                session, email=owner_email, password=password
            )
            peer = await container.identity.create_user(
                session, email=peer_email, password=password
            )
            outsider = await container.identity.create_user(
                session, email=outsider_email, password=password
            )
            assert container.mfa is not None
            seed = await container.mfa.begin_totp_enrollment(session, user_id=peer.id)
            recovery_codes = await container.mfa.confirm_totp_enrollment(
                session, user_id=peer.id, code=totp_code(seed)
            )
            session.add_all((tenant, foreign_tenant))
            await session.flush()
            peer_membership = Membership(organization_id=tenant.id, user_id=peer.id, role="admin")
            session.add_all(
                (
                    Membership(organization_id=tenant.id, user_id=owner.id, role="member"),
                    peer_membership,
                    Membership(
                        organization_id=foreign_tenant.id, user_id=outsider.id, role="member"
                    ),
                )
            )
            session.add_all(
                SubjectGrant(
                    organization_id=tenant.id,
                    subject_id=user.id,
                    action=action,
                    resource_type="artifact",
                )
                for user in (owner, peer)
                for action in ("create", "read", "update", "delete")
            )

        async with (
            _artifact_client(app, tmp_path, False) as owner_client,
            _artifact_client(app, tmp_path, False) as peer_client,
        ):
            owner_login = await owner_client.post(
                "/api/v1/auth/login", json={"email": owner_email, "password": password}
            )
            peer_login = await peer_client.post(
                "/api/v1/auth/login",
                json={
                    "email": peer_email,
                    "password": password,
                    "recovery_code": recovery_codes[0],
                },
            )
            assert owner_login.status_code == peer_login.status_code == 200
            owner_headers = {
                "X-Organization-ID": str(tenant.id),
                "X-CSRF-Token": owner_client.cookies["zentronic_csrf"],
            }
            peer_headers = {
                "X-Organization-ID": str(tenant.id),
                "X-CSRF-Token": peer_client.cookies["zentronic_csrf"],
            }
            created = await owner_client.post(
                "/api/v1/artifacts",
                content=b"owner-only data",
                headers={**owner_headers, "X-Artifact-Name": "private.bin"},
            )
            assert created.status_code == 201
            url = f"/api/v1/artifacts/{created.json()['artifact_id']}"
            assert (await peer_client.get(url, headers=peer_headers)).status_code == 404
            assert (await peer_client.delete(url, headers=peer_headers)).status_code == 404
            assert (
                await peer_client.post(f"{url}/versions", content=b"test", headers=peer_headers)
            ).status_code == 404

            share_body = {
                "recipient_id": str(peer.id),
                "action": "read",
                "expires_at": (datetime.now(UTC) + timedelta(hours=1)).isoformat(),
            }
            expired = await owner_client.post(
                f"{url}/shares",
                headers=owner_headers,
                json={**share_body, "expires_at": datetime.now(UTC).isoformat()},
            )
            assert expired.status_code == 422
            foreign_share = await owner_client.post(
                f"{url}/shares",
                headers=owner_headers,
                json={**share_body, "recipient_id": str(outsider.id)},
            )
            assert foreign_share.status_code == 404
            shared = await owner_client.post(
                f"{url}/shares", headers=owner_headers, json=share_body
            )
            assert shared.status_code == 201
            downloaded = await peer_client.get(url, headers=peer_headers)
            assert downloaded.status_code == 200
            assert downloaded.content == b"owner-only data"
            assert (
                await peer_client.post(f"{url}/versions", content=b"test", headers=peer_headers)
            ).status_code == 404

            share_url = f"{url}/shares/{shared.json()['share_id']}"
            assert (await peer_client.delete(share_url, headers=peer_headers)).status_code == 404
            assert (await owner_client.delete(share_url, headers=owner_headers)).status_code == 204
            assert (await peer_client.get(url, headers=peer_headers)).status_code == 404

            update_share = await owner_client.post(
                f"{url}/shares", headers=owner_headers, json={**share_body, "action": "update"}
            )
            assert update_share.status_code == 201
            updated = await peer_client.post(
                f"{url}/versions", content=b"updated data", headers=peer_headers
            )
            assert updated.status_code == 201
            assert (await peer_client.get(url, headers=peer_headers)).status_code == 404

            shared = await owner_client.post(
                f"{url}/shares", headers=owner_headers, json=share_body
            )
            assert shared.status_code == 201
            async with container.session_factory() as session, session.begin():
                share = await session.get(ArtifactShare, UUID(shared.json()["share_id"]))
                assert share is not None
                share.expires_at = datetime.now(UTC) - timedelta(seconds=1)
            assert (await peer_client.get(url, headers=peer_headers)).status_code == 404

            shared = await owner_client.post(
                f"{url}/shares", headers=owner_headers, json=share_body
            )
            assert shared.status_code == 201
            async with container.session_factory() as session, session.begin():
                member = await session.get(Membership, peer_membership.id)
                assert member is not None
                await session.delete(member)
                await session.flush()
                session.add(Membership(organization_id=tenant.id, user_id=peer.id, role="admin"))
            assert (await peer_client.get(url, headers=peer_headers)).status_code == 404
