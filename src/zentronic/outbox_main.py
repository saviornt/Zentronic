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
    """Load an operator-trusted transport factory from module:attribute configuration.

    Default to the configured SMTP delivery adapter. The factory executes trusted
    deployment code and must return a transport with an asynchronous publish method.

    Returns:
        Configured event transport. Only publish callability is checked here.

    Raises:
        RuntimeError: If the factory target is malformed.
        TypeError: If the returned transport has no callable publish method.
        ImportError: If the configured module cannot be imported.
        AttributeError: If the configured attribute is missing.

    """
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
    dispatcher = OutboxDispatcher(
        factory,
        _load_transport(),
        organization_id=settings.outbox_organization_id,
        platform_only=settings.outbox_organization_id is None,
    )
    try:
        await dispatcher.run_forever(stop_event)
    finally:
        await engine.dispose()


def main() -> None:
    """Run the supervised outbox dispatcher in a dedicated asyncio event loop."""
    asyncio.run(_run())


if __name__ == "__main__":
    main()
