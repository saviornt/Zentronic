"""Failure and recovery acceptance tests for transactional outbox dispatch."""

import os
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from zentronic.core.config import get_settings
from zentronic.infrastructure.database.engine import create_database_engine
from zentronic.infrastructure.database.models import OutboxEvent, ProcessedEvent
from zentronic.infrastructure.events.outbox import EventInbox, Outbox, OutboxDispatcher


LEASE_SENTINEL = "newer-owner-token"  # nosec B105 - deterministic test lease marker


pytestmark = pytest.mark.skipif(
    not os.environ.get("ZENTRONIC_DATABASE_URL"),
    reason="Outbox recovery acceptance tests require PostgreSQL",
)


class StealLeaseTransport:
    """Simulate a later dispatcher taking ownership while publish is in flight."""

    def __init__(self, factory: async_sessionmaker[AsyncSession]) -> None:
        """Retain the session factory used to replace the active lease."""

        self.factory = factory

    async def publish(self, *, event_id: UUID, event_type: str, payload: dict[str, object]) -> None:
        """Replace the claimed event lease before returning an acknowledgement."""

        async with self.factory() as session, session.begin():
            event = await session.get(OutboxEvent, event_id)
            assert event is not None
            event.lease_token = LEASE_SENTINEL
            event.lease_expires_at = datetime.now(UTC) + timedelta(minutes=1)


class SuccessfulTransport:
    """A deterministic successful delivery transport."""

    async def publish(self, *, event_id: UUID, event_type: str, payload: dict[str, object]) -> None:
        """Acknowledge the event without sending it externally."""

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


class FailingTransport:
    """Transport that deterministically exhausts the configured retry budget."""

    async def publish(self, *, event_id: UUID, event_type: str, payload: dict[str, object]) -> None:
        """Reject every publish attempt to exercise terminal failure."""

        raise RuntimeError("permanent test failure")


@pytest.mark.asyncio
async def test_outbox_terminal_failure_and_retention_cleanup() -> None:
    """Terminal failures, delivered events, and inbox markers obey retention cutoffs."""
    engine = create_database_engine(get_settings())
    factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    failed_id = uuid4()
    delivered_id = uuid4()
    try:
        async with factory() as session, session.begin():
            await Outbox().append(
                session,
                organization_id=None,
                event_type="acceptance.terminal-failure",
                payload={"value": "fail"},
                event_id=failed_id,
            )

        failing_dispatcher = OutboxDispatcher(
            factory, FailingTransport(), lease_seconds=10, max_attempts=1
        )
        assert await failing_dispatcher.dispatch_once(limit=1) == 0

        async with factory() as session, session.begin():
            failed_event = await session.get(OutboxEvent, failed_id)
            assert failed_event is not None
            assert failed_event.status == "failed"
            await Outbox().append(
                session,
                organization_id=None,
                event_type="acceptance.retention",
                payload={"value": "deliver"},
                event_id=delivered_id,
            )

        successful_dispatcher = OutboxDispatcher(
            factory, SuccessfulTransport(), lease_seconds=10, max_attempts=2
        )
        assert await successful_dispatcher.dispatch_once(limit=1) == 1

        async def handle(session: AsyncSession, payload: dict[str, object]) -> None:
            return None

        async with factory() as session, session.begin():
            processed = await EventInbox().process_once(
                session,
                consumer_name="retention-acceptance-consumer",
                event_id=delivered_id,
                payload={"value": "processed"},
                handler=handle,
            )
            assert processed is True
            failed_event = await session.get(OutboxEvent, failed_id)
            delivered_event = await session.get(OutboxEvent, delivered_id)
            marker = await session.scalar(
                select(ProcessedEvent).where(
                    ProcessedEvent.consumer_name == "retention-acceptance-consumer",
                    ProcessedEvent.event_id == delivered_id,
                )
            )
            assert failed_event is not None
            assert delivered_event is not None
            assert marker is not None
            old = datetime.now(UTC) - timedelta(days=30)
            failed_event.created_at = old
            delivered_event.delivered_at = old
            marker.processed_at = old
            await session.flush()

        cutoff = datetime.now(UTC) - timedelta(days=1)
        async with factory() as session, session.begin():
            outbox = Outbox()
            assert await outbox.purge_failed(session, failed_before=cutoff, limit=100) == 1
            assert await outbox.purge_delivered(session, delivered_before=cutoff, limit=100) == 1
            assert await outbox.purge_processed(session, processed_before=cutoff, limit=100) == 1

        async with factory() as session:
            assert await session.get(OutboxEvent, failed_id) is None
            assert await session.get(OutboxEvent, delivered_id) is None
            remaining_marker = await session.scalar(
                select(ProcessedEvent).where(
                    ProcessedEvent.consumer_name == "retention-acceptance-consumer",
                    ProcessedEvent.event_id == delivered_id,
                )
            )
            assert remaining_marker is None
    finally:
        await engine.dispose()
