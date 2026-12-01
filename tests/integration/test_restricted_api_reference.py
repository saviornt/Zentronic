"""Exercise the reference API through the documented restricted login grants."""

import base64
import os
from pathlib import Path
from uuid import uuid4

import httpx
from pydantic import SecretStr
import pytest
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from zentronic.bootstrap.application import create_app
from zentronic.core.config import Settings
from zentronic.infrastructure.database.models_identity import Membership, Organization
from zentronic.infrastructure.database.models_security import SubjectGrant
from zentronic.subsystems.identity.service import IdentityService

pytestmark = pytest.mark.skipif(
    not os.environ.get("ZENTRONIC_DATABASE_URL"),
    reason="Restricted API reference requires PostgreSQL",
)


@pytest.mark.asyncio
async def test_restricted_api_login_vault_and_harness_operations(tmp_path: Path) -> None:
    """Required API paths run with a login that cannot read the audit ledger."""
    admin_url = make_url(os.environ["ZENTRONIC_DATABASE_URL"])
    admin = create_async_engine(admin_url)
    role = f"zt_api_test_{uuid4().hex}"
    password = uuid4().hex
    runtime_url = admin_url.set(username=role, password=password)
    grant_file = Path(__file__).resolve().parents[2] / "deployment/postgres/grant_api_runtime.sql"
    sql = "\n".join(
        line for line in grant_file.read_text().splitlines() if not line.startswith("\\")
    ).replace(':"runtime_role"', role)
    fixture_ready = False
    try:
        async with admin.begin() as connection:
            await connection.execute(
                text(
                    f"CREATE ROLE {role} LOGIN NOSUPERUSER NOBYPASSRLS "
                    f"NOCREATEDB NOCREATEROLE NOINHERIT PASSWORD '{password}'"
                )
            )
            for command in sql.split(";"):
                if command.strip():
                    await connection.exec_driver_sql(command)
        fixture_ready = True
        login_password = "Correct-Horse-Battery-Staple-2026!"  # noqa: S105 - test fixture
        async with async_sessionmaker(admin, expire_on_commit=False).begin() as session:
            tenant = Organization(name=f"restricted-api-{uuid4()}")
            user = await IdentityService().create_user(
                session, email=f"{uuid4()}@example.test", password=login_password
            )
            session.add(tenant)
            await session.flush()
            session.add(Membership(organization_id=tenant.id, user_id=user.id, role="member"))
            for resource, actions in {"secret": ("create", "read"), "harness": ("create",)}.items():
                session.add_all(
                    SubjectGrant(
                        organization_id=tenant.id,
                        subject_id=user.id,
                        resource_type=resource,
                        action=action,
                    )
                    for action in actions
                )
        settings = Settings(
            environment="development",
            database_url=SecretStr(runtime_url.render_as_string(hide_password=False)),
            storage_root=str(tmp_path),
            secrets_master_key=SecretStr(base64.urlsafe_b64encode(os.urandom(32)).decode()),
            auth_throttle_key=SecretStr(uuid4().hex + uuid4().hex),
            metrics_enabled=False,
        )
        app = create_app(settings)
        async with (
            app.router.lifespan_context(app),
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://zentronic.test"
            ) as client,
        ):
            login = await client.post(
                "/api/v1/auth/login", json={"email": user.email, "password": login_password}
            )
            assert login.status_code == 200
            headers = {
                "X-CSRF-Token": client.cookies["zentronic_csrf"],
                "X-Organization-ID": str(tenant.id),
            }
            created = await client.post(
                "/api/v1/secrets",
                json={"name": "restricted", "value": "synthetic fixture"},
                headers=headers,
            )
            assert created.status_code == 201
            secret_id = created.json()["secret_id"]
            loaded = await client.post(f"/api/v1/secrets/{secret_id}/read", headers=headers)
            assert loaded.status_code == 200 and loaded.json()["value"] == "synthetic fixture"
            registered = await client.post(
                "/api/v1/harnesses",
                json={"name": "restricted-harness", "adapter_type": "external"},
                headers=headers,
            )
            assert registered.status_code == 201
            async with app.state.container.session_factory() as session:
                with pytest.raises(DBAPIError, match="permission denied"):
                    await session.execute(text("SELECT * FROM security_audit_events"))
    finally:
        try:
            if fixture_ready:
                async with admin.begin() as connection:
                    await connection.execute(text(f"DROP OWNED BY {role}"))
                    await connection.execute(text(f"DROP ROLE {role}"))
        finally:
            await admin.dispose()
