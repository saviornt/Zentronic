"""Standalone supervised process entrypoint for the transactional outbox dispatcher."""

import asyncio
import importlib
import logging
import os
import signal
from typing import Any, cast

from sqlalchemy.ext.asyncio import async_sessionmaker

from zentronic.core.config import get_settings
from zentronic.infrastructure.database.engine import create_database_engine
from zentronic.infrastructure.events.outbox import EventTransport, OutboxDispatcher


def _load_transport() -> EventTransport:
    """Load an operator-trusted transport factory from module:attribute configuration."""
    target = os.environ.get(
        "ZENTRONIC_EVENT_TRANSPORT_FACTORY",
        "zentronic.infrastructure.email.outbox:build_transport",
    )
    module_name, separator, attribute = target.partition(":")
    if not separator or not module_name or not attribute:
        raise RuntimeError("ZENTRONIC_EVENT_TRANSPORT_FACTORY must be module:factory")
    factory = getattr(importlib.import_module(module_name), attribute)
    transport: Any = factory()
    if not callable(getattr(transport, "publish", None)):
        raise TypeError("Event transport must provide an async publish method")
    return cast(EventTransport, transport)


async def _run() -> None:
    """Dispatch events until SIGINT/SIGTERM and then close database resources."""
    settings = get_settings()
    logging.basicConfig(level=settings.log_level)
    engine = create_database_engine(settings)
    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()
    for signum in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(signum, stop_event.set)
    factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    dispatcher = OutboxDispatcher(factory, _load_transport())
    try:
        await dispatcher.run_forever(stop_event)
    finally:
        await engine.dispose()


def main() -> None:
    """Console entrypoint."""
    asyncio.run(_run())


if __name__ == "__main__":
    main()
