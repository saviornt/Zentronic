"""Test appending audit events with a restricted PostgreSQL login."""

import os
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from zentronic.core.config import get_settings
from zentronic.subsystems.audit.service import AuditService

pytestmark = pytest.mark.skipif(
    not os.environ.get("ZENTRONIC_DATABASE_URL"),
    reason="Audit role acceptance requires a disposable PostgreSQL database",
)


@pytest.mark.asyncio
async def test_audit_writer_can_append_without_ledger_access() -> None:
    """A restricted writer appends a valid link and cannot select the ledger."""
    admin_url = make_url(get_settings().database_url.get_secret_value())
    admin = create_async_engine(admin_url)
    role = f"zt_audit_test_{uuid4().hex}"
    password = uuid4().hex
    writer = create_async_engine(admin_url.set(username=role, password=password))
    role_ready = False
    try:
        async with admin.begin() as connection:
            await connection.execute(
                text(
                    f"CREATE ROLE {role} LOGIN NOSUPERUSER NOBYPASSRLS "
                    f"NOCREATEROLE NOINHERIT PASSWORD '{password}'"
                )
            )
            await connection.execute(text(f"GRANT INSERT ON security_audit_events TO {role}"))
            await connection.execute(
                text(f"GRANT EXECUTE ON FUNCTION public.zentronic_audit_chain_head() TO {role}")
            )
        role_ready = True
        service = AuditService()
        writer_session = async_sessionmaker(writer, expire_on_commit=False)
        async with writer_session.begin() as session:
            assert await session.scalar(text("SELECT current_user")) == role
            first = await service.record(
                session, action="test.audit_role.first", outcome="success", organization_id=uuid4()
            )
            second = await service.record(
                session, action="test.audit_role.second", outcome="success", organization_id=uuid4()
            )
            assert second.previous_hash == first.event_hash
        async with writer_session() as session:
            with pytest.raises(DBAPIError, match="permission denied"):
                await session.execute(text("SELECT * FROM security_audit_events"))
        async with async_sessionmaker(admin)() as session:
            assert await service.verify_integrity(session)
    finally:
        await writer.dispose()
        try:
            if role_ready:
                async with admin.begin() as connection:
                    await connection.execute(text(f"DROP OWNED BY {role}"))
                    await connection.execute(text(f"DROP ROLE {role}"))
        finally:
            await admin.dispose()
