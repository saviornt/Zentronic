"""PostgreSQL acceptance coverage for transactional outbox delivery and deduplication."""

import os
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from zentronic.core.config import get_settings
from zentronic.infrastructure.database.engine import create_database_engine
from zentronic.infrastructure.database.models import OutboxEvent
from zentronic.infrastructure.events.outbox import EventInbox, Outbox, OutboxDispatcher


pytestmark = pytest.mark.skipif(
    not os.environ.get("ZENTRONIC_DATABASE_URL"),
    reason="PostgreSQL integration tests require ZENTRONIC_DATABASE_URL",
)


class FailOnceTransport:
    """Transport that fails once to exercise persisted retry state."""

    def __init__(self) -> None:
        self.calls = 0

    async def publish(
        self, *, event_id: UUID, event_type: str, payload: dict[str, object]
    ) -> None:
        self.calls += 1
        if self.calls == 1:
            raise RuntimeError("temporary transport failure")


@pytest.mark.asyncio
async def test_outbox_dispatch_retries_and_persists_delivery() -> None:
    """A transient publish failure is retried and then marked delivered."""
    engine = create_database_engine(get_settings())
    factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    event_id = uuid4()
    transport = FailOnceTransport()
    dispatcher = OutboxDispatcher(factory, transport, lease_seconds=10, max_attempts=3)
    try:
        async with factory() as session, session.begin():
            await Outbox().append(
                session,
                organization_id=None,
                event_type="test.delivery",
                payload={"message": "safe-to-retry"},
                event_id=event_id,
            )

        assert await dispatcher.dispatch_once() == 0
        async with factory() as session, session.begin():
            event = await session.get(OutboxEvent, event_id)
            assert event is not None
            assert event.status == "pending"
            assert event.attempts == 1
            assert event.last_error == "RuntimeError"
            event.available_at = datetime.now(UTC) - timedelta(seconds=1)

        assert await dispatcher.dispatch_once() == 1
        async with factory() as session:
            event = await session.get(OutboxEvent, event_id)
            assert event is not None
            assert event.status == "delivered"
            assert event.attempts == 2
            assert event.lease_token is None
            assert transport.calls == 2
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_inbox_deduplicates_event_per_consumer() -> None:
    """A duplicate delivery does not run the same consumer handler twice."""
    engine = create_database_engine(get_settings())
    factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    event_id = uuid4()
    calls = 0

    async def handler(session: AsyncSession, payload: dict[str, object]) -> None:
        nonlocal calls
        calls += 1

    try:
        async with factory() as session, session.begin():
            await Outbox().append(
                session,
                organization_id=None,
                event_type="test.inbox",
                payload={"value": 1},
                event_id=event_id,
            )

        inbox = EventInbox()
        async with factory() as session, session.begin():
            first = await inbox.process_once(
                session,
                consumer_name="acceptance-consumer",
                event_id=event_id,
                payload={"value": 1},
                handler=handler,
            )
            duplicate = await inbox.process_once(
                session,
                consumer_name="acceptance-consumer",
                event_id=event_id,
                payload={"value": 1},
                handler=handler,
            )
            assert first is True
            assert duplicate is False
        assert calls == 1
    finally:
        await engine.dispose()
