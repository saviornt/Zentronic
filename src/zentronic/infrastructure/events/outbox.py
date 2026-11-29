"""Transactional outbox writer and lease-based dispatcher."""

from datetime import UTC, datetime, timedelta
from typing import Protocol
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from zentronic.infrastructure.database.models import OutboxEvent


class EventTransport(Protocol):
    """Transport adapter; consumers deduplicate by immutable event ID."""

    async def publish(
        self, *, event_id: UUID, event_type: str, payload: dict[str, object]
    ) -> None: ...


class Outbox:
    """Persist events in the caller transaction and dispatch outside transactions."""

    async def append(
        self,
        session: AsyncSession,
        *,
        organization_id: UUID,
        event_type: str,
        payload: dict[str, object],
        correlation_id: str | None = None,
    ) -> OutboxEvent:
        """Add an event to the active transaction; caller commits domain + event."""

        if not event_type or len(event_type) > 160:
            raise ValueError("Invalid event type")
        event = OutboxEvent(
            organization_id=organization_id,
            event_type=event_type,
            payload=payload,
            correlation_id=correlation_id,
        )
        session.add(event)
        await session.flush()
        return event


class OutboxDispatcher:
    """Lease rows, publish outside database transactions, and record outcomes."""

    def __init__(
        self,
        factory: async_sessionmaker[AsyncSession],
        transport: EventTransport,
        *,
        lease_seconds: int = 60,
        max_attempts: int = 10,
    ) -> None:
        if not 5 <= lease_seconds <= 3600:
            raise ValueError("lease_seconds must be between 5 and 3600")
        if not 1 <= max_attempts <= 50:
            raise ValueError("max_attempts must be between 1 and 50")
        self._factory = factory
        self._transport = transport
        self._lease_seconds = lease_seconds
        self._max_attempts = max_attempts

    async def dispatch_once(self, *, limit: int = 50) -> int:
        """Claim a bounded batch and attempt delivery without holding DB locks."""

        if not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500")
        now = datetime.now(UTC)
        async with self._factory() as session, session.begin():
            events = list(
                (
                    await session.scalars(
                        select(OutboxEvent)
                        .where(
                            OutboxEvent.available_at <= now,
                            or_(
                                OutboxEvent.status == "pending",
                                (
                                    (OutboxEvent.status == "processing")
                                    & (OutboxEvent.lease_expires_at < now)
                                ),
                            ),
                        )
                        .order_by(OutboxEvent.created_at)
                        .with_for_update(skip_locked=True)
                        .limit(limit)
                    )
                ).all()
            )
            claimed = []
            for event in events:
                event.status = "processing"
                event.attempts += 1
                event.lease_expires_at = now + timedelta(seconds=self._lease_seconds)
                claimed.append((event.id, event.event_type, dict(event.payload)))
        delivered = 0
        for event_id, event_type, payload in claimed:
            error_code: str | None = None
            try:
                await self._transport.publish(
                    event_id=event_id, event_type=event_type, payload=payload
                )
            except Exception as exc:
                error_code = type(exc).__name__
            async with self._factory() as session, session.begin():
                event = await session.get(OutboxEvent, event_id)
                if event is None or event.status != "processing":
                    continue
                if error_code is None:
                    event.status = "delivered"
                    event.delivered_at = datetime.now(UTC)
                    event.lease_expires_at = None
                    delivered += 1
                else:
                    event.last_error = error_code
                    event.lease_expires_at = None
                    if event.attempts >= self._max_attempts:
                        event.status = "failed"
                    else:
                        event.status = "pending"
                        event.available_at = datetime.now(UTC) + timedelta(
                            seconds=min(3600, 2 ** min(event.attempts, 10))
                        )
        return delivered
