"""PostgreSQL acceptance coverage for transactional outbox delivery and deduplication."""

import asyncio
import json
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
import os
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from zentronic.core.config import get_settings
from zentronic.infrastructure.database.engine import create_database_engine
from zentronic.infrastructure.database.models import OutboxEvent, ProcessedEvent
from zentronic.infrastructure.database.models_identity import Organization
from zentronic.infrastructure.events.outbox import EventInbox, Outbox, OutboxDispatcher


pytestmark = pytest.mark.skipif(
    not os.environ.get("ZENTRONIC_DATABASE_URL"),
    reason="PostgreSQL integration tests require ZENTRONIC_DATABASE_URL",
)


class ReferenceHTTPTransport:
    """Deliver a JSON event to a disposable HTTP receiver."""

    def __init__(self, endpoint: str) -> None:
        """Set the loopback endpoint for the reference transport."""
        self._endpoint = endpoint

    async def publish(self, *, event_id: UUID, event_type: str, payload: dict[str, object]) -> None:
        """Require the reference receiver to acknowledge delivery with an HTTP success."""
        async with httpx.AsyncClient(timeout=5, trust_env=False) as client:
            response = await client.post(
                self._endpoint,
                json={"event_id": str(event_id), "event_type": event_type, "payload": payload},
            )
            response.raise_for_status()


@pytest.fixture
def reference_event_receiver() -> Iterator[tuple[str, list[dict[str, object]]]]:
    """Reject the first delivery and acknowledge the next over an actual loopback socket."""
    received: list[dict[str, object]] = []

    class Receiver(BaseHTTPRequestHandler):
        """Collect reference delivery attempts in memory."""

        def do_POST(self) -> None:
            """Read the event envelope and return the next acknowledgement result."""
            received.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            self.send_response(503 if len(received) == 1 else 204)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, format: str, *args: object) -> None:
            """Keep synthetic receiver access logs out of the test output."""

    with ThreadingHTTPServer(("127.0.0.1", 0), Receiver) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}/events", received
        finally:
            server.shutdown()
            thread.join(timeout=5)


@pytest.mark.asyncio
async def test_outbox_dispatch_retries_and_persists_delivery(
    reference_event_receiver: tuple[str, list[dict[str, object]]],
) -> None:
    """A transient publish failure is retried and then marked delivered."""
    engine = create_database_engine(get_settings())
    factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    event_id = uuid4()
    endpoint, received = reference_event_receiver
    transport = ReferenceHTTPTransport(endpoint)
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
            assert event.last_error == "HTTPStatusError"
            event.available_at = datetime.now(UTC) - timedelta(seconds=1)

        assert await dispatcher.dispatch_once() == 1
        async with factory() as session:
            event = await session.get(OutboxEvent, event_id)
            assert event is not None
            assert event.status == "delivered"
            assert event.attempts == 2
            assert event.lease_token is None
            assert (
                received
                == [
                    {
                        "event_id": str(event_id),
                        "event_type": "test.delivery",
                        "payload": {"message": "safe-to-retry"},
                    }
                ]
                * 2
            )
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


class BlockingTransport:
    """Hold the first publisher open to exercise concurrent dispatcher leases."""

    def __init__(self, blocked_event_id: UUID) -> None:
        """Prepare a release signal for the selected event."""

        self.blocked_event_id = blocked_event_id
        self.started = asyncio.Event()
        self.release = asyncio.Event()
        self.published_event_ids: list[UUID] = []

    async def publish(self, *, event_id: UUID, event_type: str, payload: dict[str, object]) -> None:
        """Record delivery and block the selected event until the test releases it."""

        self.published_event_ids.append(event_id)
        if event_id == self.blocked_event_id:
            self.started.set()
            await self.release.wait()


@pytest.mark.asyncio
async def test_concurrent_dispatchers_do_not_publish_the_same_lease() -> None:
    """A second dispatcher skips an event while its first lease is being published."""
    engine = create_database_engine(get_settings())
    factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    event_id = uuid4()
    transport = BlockingTransport(event_id)
    first_dispatcher = OutboxDispatcher(factory, transport, lease_seconds=30)
    second_dispatcher = OutboxDispatcher(factory, transport, lease_seconds=30)
    first_attempt: asyncio.Task[int] | None = None
    try:
        async with factory() as session, session.begin():
            event = await Outbox().append(
                session,
                organization_id=None,
                event_type="test.concurrent",
                payload={"value": "single-delivery"},
                event_id=event_id,
            )
            event.created_at = datetime(2000, 1, 1, tzinfo=UTC)

        first_attempt = asyncio.create_task(first_dispatcher.dispatch_once())
        await asyncio.wait_for(transport.started.wait(), timeout=5)
        second_attempt = await second_dispatcher.dispatch_once()
        transport.release.set()
        first_result = await first_attempt
        assert second_attempt == 0
        assert first_result >= 1
        assert transport.published_event_ids.count(event_id) == 1

        async with factory() as session:
            event = await session.get(OutboxEvent, event_id)
            assert event is not None
            assert event.status == "delivered"
            assert event.attempts == 1
    finally:
        transport.release.set()
        if first_attempt is not None:
            await asyncio.gather(first_attempt, return_exceptions=True)
        await engine.dispose()


@pytest.mark.asyncio
async def test_inbox_handler_failure_rolls_back_marker_and_side_effects() -> None:
    """A failed consumer handler leaves neither a dedup marker nor partial effects."""
    engine = create_database_engine(get_settings())
    factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    event_id = uuid4()
    consumer_name = f"rollback-consumer-{uuid4()}"
    organization_name = f"inbox-rollback-{uuid4()}"

    async def failing_handler(session: AsyncSession, payload: dict[str, object]) -> None:
        session.add(Organization(name=organization_name))
        raise RuntimeError("consumer side effect failed")

    try:
        with pytest.raises(RuntimeError, match="consumer side effect failed"):
            async with factory() as session, session.begin():
                await EventInbox().process_once(
                    session,
                    consumer_name=consumer_name,
                    event_id=event_id,
                    payload={"value": "rollback"},
                    handler=failing_handler,
                )

        async with factory() as session:
            marker = await session.scalar(
                select(ProcessedEvent.id).where(
                    ProcessedEvent.consumer_name == consumer_name,
                    ProcessedEvent.event_id == event_id,
                )
            )
            organization = await session.scalar(
                select(Organization.id).where(Organization.name == organization_name)
            )
            assert marker is None
            assert organization is None
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_concurrent_tenant_dispatchers_do_not_receive_peer_payloads() -> None:
    """Tenant dispatchers claim their own events and leave platform events untouched."""
    engine = create_database_engine(get_settings())
    factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    try:
        async with factory.begin() as session:
            first = Organization(name=f"outbox-scope-{uuid4()}")
            second = Organization(name=f"outbox-scope-{uuid4()}")
            session.add_all((first, second))
            await session.flush()
        outbox = Outbox()
        async with factory.begin() as session:
            first_event = await outbox.append(
                session, organization_id=first.id, event_type="test.first", payload={"value": 1}
            )
        async with factory.begin() as session:
            second_event = await outbox.append(
                session, organization_id=second.id, event_type="test.second", payload={"value": 2}
            )
        async with factory.begin() as session:
            platform_event = await outbox.append(
                session, organization_id=None, event_type="test.platform", payload={}
            )

        first_transport, second_transport = BlockingTransport(uuid4()), BlockingTransport(uuid4())
        first_dispatcher = OutboxDispatcher(factory, first_transport, organization_id=first.id)
        second_dispatcher = OutboxDispatcher(factory, second_transport, organization_id=second.id)
        assert await asyncio.gather(
            first_dispatcher.dispatch_once(), second_dispatcher.dispatch_once()
        ) == [1, 1]
        assert first_transport.published_event_ids == [first_event.id]
        assert second_transport.published_event_ids == [second_event.id]
        async with factory.begin() as session:
            pending = await session.get(OutboxEvent, platform_event.id)
            assert pending is not None and pending.status == "pending"
            await session.delete(pending)
    finally:
        await engine.dispose()
