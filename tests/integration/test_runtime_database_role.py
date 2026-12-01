"""Verify deployed application engines reject privileged database connections."""

import os
from uuid import uuid4

from pydantic import SecretStr
import pytest
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine

from zentronic.core.config import Settings
from zentronic.infrastructure.database.engine import create_database_engine

pytestmark = pytest.mark.skipif(
    not os.environ.get("ZENTRONIC_DATABASE_URL"),
    reason="Runtime role enforcement requires disposable PostgreSQL",
)


@pytest.mark.asyncio
async def test_runtime_connection_rejects_initializer_and_accepts_restricted_login() -> None:
    """A physical connection checks the installed login and its ownership privileges."""
    admin_dsn = os.environ["ZENTRONIC_DATABASE_URL"]
    admin_url = make_url(admin_dsn)
    admin = create_async_engine(admin_url)
    role = f"zt_runtime_test_{uuid4().hex}"
    password = uuid4().hex
    runtime_dsn = admin_url.set(username=role, password=password).render_as_string(
        hide_password=False
    )
    privileged = create_database_engine(
        Settings(environment="development", database_url=SecretStr(admin_dsn))
    )
    runtime = create_database_engine(
        Settings(environment="development", database_url=SecretStr(runtime_dsn))
    )
    initialized = False
    try:
        async with admin.begin() as conn:
            await conn.execute(
                text(
                    f"CREATE ROLE {role} LOGIN NOSUPERUSER NOBYPASSRLS "
                    f"NOCREATEDB NOCREATEROLE NOINHERIT PASSWORD '{password}'"
                )
            )
        initialized = True
        with pytest.raises(RuntimeError, match="restricted runtime role"):
            async with privileged.connect():
                pytest.fail("Accepted the PostgreSQL initialization role")
        async with runtime.connect() as conn:
            assert await conn.scalar(text("SELECT current_user")) == role
    finally:
        await privileged.dispose()
        await runtime.dispose()
        try:
            if initialized:
                async with admin.begin() as conn:
                    await conn.execute(text(f"DROP ROLE {role}"))
        finally:
            await admin.dispose()
