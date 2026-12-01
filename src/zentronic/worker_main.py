"""Standalone supervised process entrypoint for PostgreSQL-backed task workers."""

import asyncio
import importlib
import logging
import os
import signal
import socket
from typing import Any
from uuid import uuid4

from sqlalchemy.ext.asyncio import async_sessionmaker

from zentronic.core.config import get_settings
from zentronic.infrastructure.database import models_identity as _identity_models  # noqa: F401
from zentronic.infrastructure.database import models_security as _security_models  # noqa: F401
from zentronic.infrastructure.database.engine import create_database_engine
from zentronic.infrastructure.tasks.worker import TaskHandlerRegistration, TaskWorker


def _load_handlers() -> dict[str, TaskHandlerRegistration]:
    """Load an operator-trusted handler factory from module:attribute configuration.

    Import and invoke trusted deployment code; never use untrusted task input as
    the factory target.

    Returns:
        Mapping of task types to validated handler registrations.

    Raises:
        RuntimeError: If the factory setting is missing or malformed.
        TypeError: If the factory result does not contain valid registrations.
        ImportError: If the configured module cannot be imported.
        AttributeError: If the configured attribute is missing.

    """
    target = os.environ.get("ZENTRONIC_TASK_HANDLERS", "")
    module_name, separator, attribute = target.partition(":")
    if not separator or not module_name or not attribute:
        raise RuntimeError("ZENTRONIC_TASK_HANDLERS must be module:factory")
    factory = getattr(importlib.import_module(module_name), attribute)
    handlers: Any = factory()
    if not isinstance(handlers, dict) or not all(
        isinstance(name, str)
        and 1 <= len(name) <= 160
        and isinstance(registration, TaskHandlerRegistration)
        for name, registration in handlers.items()
    ):
        raise TypeError("Task handler factory must return named TaskHandlerRegistration values")
    return handlers


async def _run() -> None:
    """Run the worker until SIGINT/SIGTERM and then close its database engine."""
    logging.basicConfig(level=get_settings().log_level)
    settings = get_settings()
    if settings.worker_organization_id is None and not settings.worker_cross_tenant_dispatch:
        raise RuntimeError("Task workers require a tenant or explicitly authorized platform scope")
    engine = create_database_engine(settings)
    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()
    for signum in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(signum, stop_event.set)
    worker_id = os.environ.get("ZENTRONIC_WORKER_ID", f"{socket.gethostname()}-{uuid4().hex[:16]}")
    factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    worker = TaskWorker(factory, _load_handlers(), worker_id=worker_id)
    try:
        await worker.run_forever(stop_event)
    finally:
        await engine.dispose()


def main() -> None:
    """Run the supervised platform task worker in a dedicated asyncio event loop."""
    asyncio.run(_run())


if __name__ == "__main__":
    main()
