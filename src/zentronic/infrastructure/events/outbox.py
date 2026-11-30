"""Transactional outbox, fenced dispatch, consumer inbox, and retention helpers."""

import asyncio
import base64
import binascii
import secrets
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Protocol, runtime_checkable
from uuid import UUID

from sqlalchemy import delete, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from zentronic.infrastructure.database.models import OutboxEvent, ProcessedEvent
from zentronic.infrastructure.secrets.interfaces import SecretEncryption
from zentronic.observability.metrics import OUTBOX_DELIVERIES


@runtime_checkable
class EventTransport(Protocol):
    """Transport adapter; delivery is at-least-once and keyed by immutable event ID."""

    async def publish(self, *, event_id: UUID, event_type: str, payload: dict[str, object]) -> None:
        """Publish the event with its stable ID and await transport acknowledgement.

        An acknowledgement can arrive before the dispatcher persists delivery. The
        adapter may therefore receive the same event ID again after recovery.

        Args:
            event_id: Stable outbox identifier used for delivery deduplication.
            event_type: Registered transport routing identifier.
            payload: JSON event data.

        """


EventHandler = Callable[[AsyncSession, dict[str, object]], Awaitable[None]]


class Outbox:
    """Persist events in the caller transaction and dispatch outside transactions."""

    async def append(
        self,
        session: AsyncSession,
        *,
        organization_id: UUID | None,
        event_type: str,
        payload: dict[str, object],
        correlation_id: str | None = None,
        event_id: UUID | None = None,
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
        if event_id is not None:
            event.id = event_id
        session.add(event)
        await session.flush()
        return event

    async def purge_delivered(
        self,
        session: AsyncSession,
        *,
        delivered_before: datetime,
        limit: int = 1000,
    ) -> int:
        """Purge only delivered rows older than the retention boundary."""
        if delivered_before.tzinfo is None or not 1 <= limit <= 10000:
            raise ValueError("A timezone-aware cutoff and bounded limit are required")
        ids = list(
            (
                await session.scalars(
                    select(OutboxEvent.id)
                    .where(
                        OutboxEvent.status == "delivered",
                        OutboxEvent.delivered_at < delivered_before,
                    )
                    .order_by(OutboxEvent.delivered_at)
                    .with_for_update(skip_locked=True)
                    .limit(limit)
                )
            ).all()
        )
        if not ids:
            return 0
        result = await session.execute(
            delete(OutboxEvent).where(OutboxEvent.id.in_(ids)).returning(OutboxEvent.id)
        )
        return len(result.scalars().all())

    async def purge_failed(
        self,
        session: AsyncSession,
        *,
        failed_before: datetime,
        limit: int = 1000,
    ) -> int:
        """Purge terminal failed outbox rows only after the retention boundary."""
        if failed_before.tzinfo is None or not 1 <= limit <= 10000:
            raise ValueError("A timezone-aware cutoff and bounded limit are required")
        ids = list(
            (
                await session.scalars(
                    select(OutboxEvent.id)
                    .where(
                        OutboxEvent.status == "failed",
                        OutboxEvent.created_at < failed_before,
                    )
                    .order_by(OutboxEvent.created_at)
                    .with_for_update(skip_locked=True)
                    .limit(limit)
                )
            ).all()
        )
        if not ids:
            return 0
        result = await session.execute(
            delete(OutboxEvent).where(OutboxEvent.id.in_(ids)).returning(OutboxEvent.id)
        )
        return len(result.scalars().all())

    async def rotate_encrypted_payloads(
        self,
        session: AsyncSession,
        encryption: SecretEncryption,
        *,
        after_id: UUID | None = None,
        limit: int = 100,
    ) -> tuple[int, UUID | None]:
        """Re-encrypt queued password-reset tokens while preserving event identity."""
        if not 1 <= limit <= 1000:
            raise ValueError("Rotation batch size must be between 1 and 1000")
        query = select(OutboxEvent).where(OutboxEvent.event_type == "identity.password_reset.email")
        if after_id is not None:
            query = query.where(OutboxEvent.id > after_id)
        events = list(
            (
                await session.scalars(
                    query.order_by(OutboxEvent.id).with_for_update(skip_locked=True).limit(limit)
                )
            ).all()
        )
        rotated = 0
        for event in events:
            encrypted_value = event.payload.get("encrypted_token")
            if not isinstance(encrypted_value, str):
                raise ValueError("Password reset outbox payload is malformed")
            try:
                ciphertext = base64.b64decode(
                    encrypted_value.encode("ascii"), altchars=b"-_", validate=True
                )
            except (ValueError, UnicodeError, binascii.Error) as exc:
                raise ValueError("Password reset outbox ciphertext is malformed") from exc
            if encryption.ciphertext_key_id(ciphertext) == encryption.active_key_id:
                continue
            payload = dict(event.payload)
            payload["encrypted_token"] = base64.urlsafe_b64encode(
                encryption.reencrypt(
                    ciphertext,
                    context=f"zentronic:outbox:{event.id}".encode("ascii"),
                )
            ).decode("ascii")
            event.payload = payload
            rotated += 1
        return rotated, (events[-1].id if events else None)

    async def purge_processed(
        self,
        session: AsyncSession,
        *,
        processed_before: datetime,
        limit: int = 5000,
    ) -> int:
        """Purge old inbox deduplication markers only after the retention boundary."""
        if processed_before.tzinfo is None or not 1 <= limit <= 50000:
            raise ValueError("A timezone-aware cutoff and bounded limit are required")
        ids = list(
            (
                await session.scalars(
                    select(ProcessedEvent.id)
                    .where(ProcessedEvent.processed_at < processed_before)
                    .order_by(ProcessedEvent.processed_at)
                    .with_for_update(skip_locked=True)
                    .limit(limit)
                )
            ).all()
        )
        if not ids:
            return 0
        result = await session.execute(
            delete(ProcessedEvent).where(ProcessedEvent.id.in_(ids)).returning(ProcessedEvent.id)
        )
        return len(result.scalars().all())


class EventInbox:
    """Provide transactionally coupled, per-consumer event deduplication."""

    async def process_once(
        self,
        session: AsyncSession,
        *,
        consumer_name: str,
        event_id: UUID,
        payload: dict[str, object],
        handler: EventHandler,
    ) -> bool:
        """Run the handler once; caller commits the inbox marker and handler effects."""
        if not consumer_name or len(consumer_name) > 160:
            raise ValueError("Invalid consumer name")
        inserted = await session.scalar(
            pg_insert(ProcessedEvent)
            .values(consumer_name=consumer_name, event_id=event_id)
            .on_conflict_do_nothing(
                index_elements=[
                    ProcessedEvent.consumer_name,
                    ProcessedEvent.event_id,
                ]
            )
            .returning(ProcessedEvent.id)
        )
        if inserted is None:
            return False
        await handler(session, payload)
        return True


class OutboxDispatcher:
    """Lease rows, publish outside transactions, and fence stale dispatchers."""

    def __init__(
        self,
        factory: async_sessionmaker[AsyncSession],
        transport: EventTransport,
        *,
        lease_seconds: int = 60,
        max_attempts: int = 10,
    ) -> None:
        """Configure dispatch transactions, lease duration, and the maximum delivery attempts.

        Args:
            factory: Session factory for dispatcher-owned claim and settlement transactions.
            transport: Adapter that publishes outside the claim transaction.
            lease_seconds: Length of an event claim in seconds.
            max_attempts: Delivery attempt limit before terminal failure.

        Raises:
            ValueError: If the lease or attempt limit is outside the supported range.

        """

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
            claimed: list[tuple[UUID, str, dict[str, object], str]] = []
            for event in events:
                lease_token = secrets.token_hex(32)
                event.status = "processing"
                event.attempts += 1
                event.lease_expires_at = now + timedelta(seconds=self._lease_seconds)
                event.lease_token = lease_token
                claimed.append((event.id, event.event_type, dict(event.payload), lease_token))

        delivered = 0
        for event_id, event_type, payload, lease_token in claimed:
            error_code: str | None = None
            try:
                await self._transport.publish(
                    event_id=event_id, event_type=event_type, payload=payload
                )
            except Exception as exc:
                error_code = type(exc).__name__
            async with self._factory() as session, session.begin():
                leased_event = await session.scalar(
                    select(OutboxEvent)
                    .where(
                        OutboxEvent.id == event_id,
                        OutboxEvent.status == "processing",
                        OutboxEvent.lease_token == lease_token,
                        OutboxEvent.lease_expires_at > datetime.now(UTC),
                    )
                    .with_for_update()
                )
                if leased_event is None:
                    OUTBOX_DELIVERIES.labels("lease_lost").inc()
                    continue
                leased_event.lease_token = None
                leased_event.lease_expires_at = None
                if error_code is None:
                    leased_event.status = "delivered"
                    leased_event.delivered_at = datetime.now(UTC)
                    delivered += 1
                    OUTBOX_DELIVERIES.labels("success").inc()
                else:
                    leased_event.last_error = error_code
                    OUTBOX_DELIVERIES.labels("failure").inc()
                    if leased_event.attempts >= self._max_attempts:
                        leased_event.status = "failed"
                    else:
                        leased_event.status = "pending"
                        leased_event.available_at = datetime.now(UTC) + timedelta(
                            seconds=min(3600, 2 ** min(leased_event.attempts, 10))
                        )
        return delivered

    async def run_forever(
        self,
        stop_event: asyncio.Event,
        *,
        poll_interval_seconds: float = 1.0,
        batch_size: int = 50,
    ) -> None:
        """Poll until stopped; database failures propagate to the process supervisor."""
        if not 0.1 <= poll_interval_seconds <= 60:
            raise ValueError("Poll interval must be between 0.1 and 60 seconds")
        while not stop_event.is_set():
            delivered = await self.dispatch_once(limit=batch_size)
            if delivered == 0:
                try:
                    await asyncio.wait_for(stop_event.wait(), timeout=poll_interval_seconds)
                except TimeoutError:
                    continue
