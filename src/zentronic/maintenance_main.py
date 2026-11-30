"""Standalone supervised maintenance process for lease recovery and event retention."""

import asyncio
import logging
import signal
from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import async_sessionmaker

from zentronic.core.config import get_settings
from zentronic.infrastructure.database.engine import create_database_engine
from zentronic.infrastructure.events.outbox import Outbox
from zentronic.infrastructure.tasks.postgres import PostgresTaskQueue


async def _run() -> None:
    """Run bounded maintenance batches until SIGINT/SIGTERM."""
    settings = get_settings()
    logging.basicConfig(level=settings.log_level)
    engine = create_database_engine(settings)
    factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()
    for signum in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(signum, stop_event.set)
    queue = PostgresTaskQueue()
    outbox = Outbox()
    try:
        while not stop_event.is_set():
            now = datetime.now(UTC)
            async with factory() as session, session.begin():
                recovered = await queue.recover_expired(session)
                delivered = await outbox.purge_delivered(
                    session,
                    delivered_before=now - timedelta(days=settings.outbox_retention_days),
                    limit=1000,
                )
                processed = await outbox.purge_processed(
                    session,
                    processed_before=now - timedelta(days=settings.inbox_retention_days),
                    limit=5000,
                )
            logging.getLogger("zentronic.maintenance").info(
                "maintenance_batch recovered_tasks=%d purged_outbox=%d purged_inbox=%d",
                recovered,
                delivered,
                processed,
            )
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=3600)
            except TimeoutError:
                continue
    finally:
        await engine.dispose()


def main() -> None:
    """Console entrypoint."""
    asyncio.run(_run())


if __name__ == "__main__":
    main()
