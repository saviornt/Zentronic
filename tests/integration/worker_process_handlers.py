"""Test-only handler factory loaded by real worker subprocess acceptance tests."""

import asyncio
from pathlib import Path
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from zentronic.infrastructure.tasks.worker import (
    TaskExecutionContext,
    TaskHandlerRegistration,
)


async def _process_handler(context: TaskExecutionContext, payload: dict[str, Any]) -> None:
    """Block on first launch or complete after a supervised restart."""
    marker = Path(str(payload["marker"]))
    if payload["mode"] == "block":
        marker.with_suffix(".started").write_text(context.worker_id, encoding="utf-8")
        await asyncio.Event().wait()
    marker.with_suffix(".completed").write_text(context.worker_id, encoding="utf-8")


def build_handlers(
    session_factory: async_sessionmaker[AsyncSession],
) -> dict[str, TaskHandlerRegistration]:
    """Return only the task handler needed by this process-level test."""
    return {
        "acceptance.process_kill": TaskHandlerRegistration(
            _process_handler,
            required_scopes=(),
        )
    }
