"""Verify outbox policy with a separate PostgreSQL delivery login."""

import os
from uuid import uuid4

import pytest
from sqlalchemy import delete, insert, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from zentronic.core.config import get_settings
from zentronic.infrastructure.database.models import OutboxEvent
from zentronic.infrastructure.database.models_identity import Organization
from zentronic.infrastructure.events.outbox import Outbox, OutboxDispatcher

pytestmark = pytest.mark.skipif(
    not os.environ.get("ZENTRONIC_DATABASE_URL"), reason="Requires disposable PostgreSQL"
)


class _RecordingTransport:
    """Record event IDs delivered through the scoped dispatcher."""

    def __init__(self) -> None:
        self.delivered: list[object] = []

    async def publish(
        self, *, event_id: object, event_type: str, payload: dict[str, object]
    ) -> None:
        """Capture the identifier returned by the dispatcher."""
        self.delivered.append(event_id)


@pytest.mark.asyncio
async def test_outbox_scope_cannot_read_peer_or_platform_events() -> None:
    """Scoped tenant writes and settlement work without unrestricted event access."""
    url = make_url(get_settings().database_url.get_secret_value())
    admin = create_async_engine(url)
    tenant_a, tenant_b = uuid4(), uuid4()
    role = f"zt_outbox_test_{uuid4().hex}"
    password = uuid4().hex
    runtime = create_async_engine(url.set(username=role, password=password), pool_size=1)
    admin_session = async_sessionmaker(admin, expire_on_commit=False)
    runtime_session = async_sessionmaker(runtime, expire_on_commit=False)
    fixture_ready = False
    try:
        async with admin.begin() as connection:
            await connection.execute(
                text(
                    f"CREATE ROLE {role} LOGIN NOSUPERUSER NOBYPASSRLS "
                    f"NOCREATEROLE NOINHERIT PASSWORD '{password}'"
                )
            )
            await connection.execute(
                text(f"GRANT SELECT, INSERT, UPDATE ON platform_outbox_events TO {role}")
            )
            await connection.execute(
                insert(Organization),
                [{"id": tenant, "name": str(tenant)} for tenant in (tenant_a, tenant_b)],
            )
        fixture_ready = True
        outbox = Outbox()
        async with runtime_session.begin() as session:
            owned = await outbox.append(
                session, organization_id=tenant_a, event_type="test.scoped", payload={}
            )
        async with admin_session.begin() as session:
            foreign = await outbox.append(
                session, organization_id=tenant_b, event_type="test.foreign", payload={}
            )
        async with admin_session.begin() as session:
            platform = await outbox.append(
                session, organization_id=None, event_type="test.platform", payload={}
            )
        async with runtime_session.begin() as session:
            assert await session.scalar(text("SELECT current_user")) == role
            assert list(await session.scalars(select(OutboxEvent.id))) == []

        transport = _RecordingTransport()
        dispatcher = OutboxDispatcher(runtime_session, transport, organization_id=tenant_a)
        assert await dispatcher.dispatch_once() == 1
        assert transport.delivered == [owned.id]
        async with admin_session.begin() as session:
            for event_id in (foreign.id, platform.id):
                record = await session.get(OutboxEvent, event_id)
                assert record is not None and record.status == "pending"
                await session.delete(record)
    finally:
        await runtime.dispose()
        try:
            if fixture_ready:
                async with admin.begin() as connection:
                    await connection.execute(
                        delete(OutboxEvent).where(
                            OutboxEvent.organization_id.in_((tenant_a, tenant_b))
                        )
                    )
                    await connection.execute(
                        delete(Organization).where(Organization.id.in_((tenant_a, tenant_b)))
                    )
                    await connection.execute(text(f"DROP OWNED BY {role}"))
                    await connection.execute(text(f"DROP ROLE {role}"))
        finally:
            await admin.dispose()
