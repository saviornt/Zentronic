"""Failure and recovery acceptance tests for transactional outbox dispatch."""

import os
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from zentronic.core.config import get_settings
from zentronic.infrastructure.database.engine import create_database_engine
from zentronic.infrastructure.database.models import OutboxEvent
from zentronic.infrastructure.events.outbox import Outbox, OutboxDispatcher


LEASE_SENTINEL = "newer-owner-token"  # nosec B105 - deterministic test lease marker\n\n\npytestmark = pytest.mark.skipif(
    not os.environ.get("ZENTRONIC_DATABASE_URL"),
    reason="Outbox recovery acceptance tests require PostgreSQL",
)


class StealLeaseTransport:
    """Simulate a later dispatcher taking ownership while publish is in flight."""

    def __init__(self, factory: async_sessionmaker[AsyncSession]) -> None:
        self.factory = factory

    async def publish(self, *, event_id: UUID, event_type: str, payload: dict[str, object]) -> None:
        async with self.factory() as session, session.begin():
            event = await session.get(OutboxEvent, event_id)
            assert event is not None
            event.lease_token = LEASE_SENTINEL
            event.lease_expires_at = datetime.now(UTC) + timedelta(minutes=1)


class SuccessfulTransport:
    """A deterministic successful delivery transport."""

    async def publish(self, *, event_id: UUID, event_type: str, payload: dict[str, object]) -> None:
        return None


@pytest.mark.asyncio
async def test_outbox_append_rolls_back_with_domain_transaction() -> None:
    """An outbox event must not survive rollback of its owning transaction."""
    engine = create_database_engine(get_settings())
    factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    event_id = uuid4()
    try:
        async with factory() as session:
            transaction = await session.begin()
            await Outbox().append(
                session,
                organization_id=None,
                event_type="acceptance.rollback",
                payload={"value": "must-not-escape"},
                event_id=event_id,
            )
            await transaction.rollback()

        async with factory() as session:
            assert await session.get(OutboxEvent, event_id) is None
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_expired_outbox_lease_is_reclaimed_and_stale_dispatcher_is_fenced() -> None:
    """A stale publisher cannot complete an event after a newer lease is assigned."""
    engine = create_database_engine(get_settings())
    factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    event_id = uuid4()
    try:
        async with factory() as session, session.begin():
            await Outbox().append(
                session,
                organization_id=None,
                event_type="acceptance.fencing",
                payload={"value": "fenced"},
                event_id=event_id,
            )

        stale_dispatcher = OutboxDispatcher(
            factory,
            StealLeaseTransport(factory),
            lease_seconds=10,
            max_attempts=3,
        )
        assert await stale_dispatcher.dispatch_once() == 0

        async with factory() as session, session.begin():
            event = await session.get(OutboxEvent, event_id)
            assert event is not None
            assert event.status == "processing"
            assert event.lease_token == LEASE_SENTINEL
            event.lease_expires_at = datetime.now(UTC) - timedelta(seconds=1)

        recovery_dispatcher = OutboxDispatcher(
            factory, SuccessfulTransport(), lease_seconds=10, max_attempts=3
        )
        assert await recovery_dispatcher.dispatch_once() == 1

        async with factory() as session:
            event = await session.get(OutboxEvent, event_id)
            assert event is not None
            assert event.status == "delivered"
            assert event.lease_token is None
            assert event.lease_expires_at is None
            assert event.attempts == 2
    finally:
        await engine.dispose()
