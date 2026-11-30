"""Tests for task execution delegation and cooperative cancellation."""

import asyncio
from uuid import uuid4

import pytest

from zentronic.infrastructure.tasks.worker import (
    TaskExecutionContext,
    TaskHandlerRegistration,
)


def _context() -> TaskExecutionContext:
    """Build a minimal task context with no inherited privileges."""
    return TaskExecutionContext(
        task_id=uuid4(),
        organization_id=uuid4(),
        worker_id="test-worker",
        execution_target="platform",
        submitted_by_user_id=uuid4(),
        submitted_by_service_identity_id=None,
        delegated_scopes=("artifact:read",),
        attempt_number=1,
        cancellation_requested=asyncio.Event(),
    )


def test_task_context_requires_explicit_scope() -> None:
    """A handler receives only scopes explicitly delegated to the task."""
    context = _context()
    context.require_scope("artifact:read")
    with pytest.raises(PermissionError):
        context.require_scope("secret:read")


def test_task_context_exposes_cooperative_cancellation() -> None:
    """Handlers can stop when the platform signals a cancellation request."""
    context = _context()
    context.raise_if_cancelled()
    context.cancellation_requested.set()
    with pytest.raises(asyncio.CancelledError):
        context.raise_if_cancelled()


@pytest.mark.asyncio
async def test_handler_registration_declares_required_scopes_and_targets() -> None:
    """The worker contract requires each handler to declare its execution authority."""

    async def handler(context: TaskExecutionContext, payload: dict[str, object]) -> None:
        context.require_scope("artifact:read")

    registration = TaskHandlerRegistration(
        handler=handler,
        required_scopes=("artifact:read",),
        allowed_execution_targets=("platform",),
    )
    assert registration.required_scopes == ("artifact:read",)
    assert registration.allowed_execution_targets == ("platform",)
    with pytest.raises(ValueError):
        TaskHandlerRegistration(
            handler=handler,
            required_scopes=("not-a-scope",),
        )
    with pytest.raises(ValueError):
        TaskHandlerRegistration(
            handler=handler,
            required_scopes=("artifact:read",),
            allowed_execution_targets=("harness",),
        )
