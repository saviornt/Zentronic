"""PostgreSQL failure-injection acceptance tests for the transactional outbox."""

import os
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from zentronic.core.config import get_settings
from zentronic.infrastructure.database.engine import create_database_engine
from zentronic.infrastructure.database.models import OutboxEvent, ProcessedEvent
from zentronic.infrastructure.events.outbox import Outbox, OutboxDispatcher


pytestmark = pytest.mark.skipif(
    not os.environ.get("ZENTRONIC_DATABASE_URL"),
    reason="Outbox acceptance tests require PostgreSQL",
)


class SuccessfulTransport:
    """Transport that accepts all events."""

    async def publish(self, *, event_id: UUID, event_type: str, payload: dict[str, object]) -> None:
        """Acknowledge the event without an external transport."""

        return None


class LeaseStealingTransport:
    """Simulate a replacement dispatcher taking ownership during publication."""

    def __init__(self, factory: async_sessionmaker[AsyncSession]) -> None:
        """Retain the session factory used to simulate lease replacement."""

        self.factory = factory

    async def publish(self, *, event_id: UUID, event_type: str, payload: dict[str, object]) -> None:
        """Replace the event lease before the dispatcher handles delivery failure."""

        async with self.factory() as session, session.begin():
            event = await session.get(OutboxEvent, event_id, with_for_update=True)
            assert event is not None
            event.status = "processing"
            event.lease_token = "replacement-lease-token"  # noqa: S105 - test lease marker
            event.lease_expires_at = datetime.now(UTC) + timedelta(minutes=1)


class FailingTransport:
    """Transport that always fails without exposing exception messages."""

    async def publish(self, *, event_id: UUID, event_type: str, payload: dict[str, object]) -> None:
        """Raise an error whose message must remain out of persisted failure metadata."""

        raise RuntimeError("do not persist this transport message")


@pytest.mark.asyncio
async def test_outbox_append_rolls_back_with_originating_transaction() -> None:
    """An event appended in a rolled-back transaction must not be dispatched."""
    engine = create_database_engine(get_settings())
    factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    event_id = uuid4()
    try:
        with pytest.raises(RuntimeError, match="rollback"):
            async with factory() as session, session.begin():
                await Outbox().append(
                    session,
                    organization_id=None,
                    event_type="acceptance.rollback",
                    payload={"value": 1},
                    event_id=event_id,
                )
                raise RuntimeError("rollback")

        async with factory() as session:
            assert await session.get(OutboxEvent, event_id) is None
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_outbox_reclaims_expired_lease_and_delivers_event() -> None:
    """An expired processing lease is eligible for a fresh dispatcher claim."""
    engine = create_database_engine(get_settings())
    factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    event_id = uuid4()
    try:
        async with factory() as session, session.begin():
            event = await Outbox().append(
                session,
                organization_id=None,
                event_type="acceptance.expired-lease",
                payload={},
                event_id=event_id,
            )
            event.status = "processing"
            event.attempts = 1
            event.lease_token = "expired-lease"  # noqa: S105 - test lease marker
            event.lease_expires_at = datetime.now(UTC) - timedelta(seconds=1)
            event.available_at = datetime.now(UTC) - timedelta(seconds=1)

        dispatcher = OutboxDispatcher(factory, SuccessfulTransport(), lease_seconds=5)
        assert await dispatcher.dispatch_once() >= 1

        async with factory() as session:
            event = await session.get(OutboxEvent, event_id)
            assert event is not None
            assert event.status == "delivered"
            assert event.attempts == 2
            assert event.lease_token is None
            assert event.lease_expires_at is None
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_outbox_stale_dispatcher_cannot_finalize_replaced_lease() -> None:
    """A stale publisher cannot overwrite state owned by a newer lease token."""
    engine = create_database_engine(get_settings())
    factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    event_id = uuid4()
    try:
        async with factory() as session, session.begin():
            event = await Outbox().append(
                session,
                organization_id=None,
                event_type="acceptance.stale-lease",
                payload={},
                event_id=event_id,
            )
            event.available_at = datetime.now(UTC) - timedelta(seconds=1)

        dispatcher = OutboxDispatcher(
            factory,
            LeaseStealingTransport(factory),
            lease_seconds=30,
        )
        assert await dispatcher.dispatch_once() == 0

        async with factory() as session:
            event = await session.get(OutboxEvent, event_id)
            assert event is not None
            assert event.status == "processing"
            assert event.lease_token == "replacement-lease-token"  # noqa: S105 - test lease marker
            assert event.lease_expires_at is not None
            assert event.delivered_at is None
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_outbox_terminal_failure_and_retention_are_bounded() -> None:
    """Terminal failures and old delivery/inbox records obey explicit retention cutoffs."""
    engine = create_database_engine(get_settings())
    factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    failed_id = uuid4()
    delivered_id = uuid4()
    processed_id = uuid4()
    cutoff = datetime.now(UTC) - timedelta(days=60)
    try:
        async with factory() as session, session.begin():
            failed = await Outbox().append(
                session,
                organization_id=None,
                event_type="acceptance.terminal-failure",
                payload={},
                event_id=failed_id,
            )
            failed.available_at = datetime.now(UTC) - timedelta(seconds=1)
            delivered = await Outbox().append(
                session,
                organization_id=None,
                event_type="acceptance.old-delivery",
                payload={},
                event_id=delivered_id,
            )
            delivered.status = "delivered"
            delivered.delivered_at = cutoff - timedelta(seconds=1)
            old_failed = await Outbox().append(
                session,
                organization_id=None,
                event_type="acceptance.old-failure",
                payload={},
            )
            old_failed.status = "failed"
            old_failed.created_at = cutoff - timedelta(seconds=1)
            session.add(
                ProcessedEvent(
                    consumer_name="acceptance-retention",
                    event_id=processed_id,
                    processed_at=cutoff - timedelta(seconds=1),
                )
            )

        dispatcher = OutboxDispatcher(factory, FailingTransport(), max_attempts=1)
        assert await dispatcher.dispatch_once() == 0

        async with factory() as session, session.begin():
            failed = await session.get(OutboxEvent, failed_id)
            assert failed is not None
            assert failed.status == "failed"
            assert failed.last_error == "RuntimeError"
            assert "do not persist" not in (failed.last_error or "")

            outbox = Outbox()
            assert await outbox.purge_delivered(session, delivered_before=cutoff, limit=10) == 1
            assert await outbox.purge_failed(session, failed_before=cutoff, limit=10) == 1
            assert await outbox.purge_processed(session, processed_before=cutoff, limit=10) == 1

        async with factory() as session:
            assert await session.get(OutboxEvent, delivered_id) is None
            assert await session.get(ProcessedEvent, processed_id) is None
    finally:
        await engine.dispose()
