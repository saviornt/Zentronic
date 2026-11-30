"""Unit coverage for Workflow task worker delivery recovery semantics."""

from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from zentronic.subsystems.audit.service import AuditService
from zentronic.subsystems.authorization.policy import Principal
from zentronic.subsystems.authorization.service import PersistentAuthorizationService
from zentronic.subsystems.workflows.coordinator import (
    WorkflowExecutionCoordinator,
    WorkflowTaskWorkerClaim,
)
from zentronic.subsystems.workflows.execution import WorkflowExecutionTransitionError


@pytest.mark.asyncio
async def test_lease_loss_cancellation_does_not_fail_logical_workflow_attempt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Only a persisted queue cancellation may cancel the Workflow-owned attempt."""
    organization_id = uuid4()
    user_id = uuid4()
    execution_id = uuid4()
    task_execution_id = uuid4()
    queue_task_id = uuid4()
    principal = Principal(user_id, organization_id)
    queue_task = SimpleNamespace(cancel_requested_at=None)
    execution = SimpleNamespace(status="running")
    task = SimpleNamespace(status="running")
    attempt = SimpleNamespace(status="running")
    claim = WorkflowTaskWorkerClaim(
        queue_task_id=queue_task_id,
        worker_id="worker-1",
        organization_id=organization_id,
        submitted_by_user_id=user_id,
        delegated_scopes=("workflow:execute",),
        attempt_number=1,
    )
    coordinator = WorkflowExecutionCoordinator(PersistentAuthorizationService(), AuditService())
    load_claim = AsyncMock(return_value=(queue_task, execution, task, attempt, principal))
    monkeypatch.setattr(coordinator, "_load_worker_task_claim", load_claim)
    session = AsyncMock()

    with pytest.raises(WorkflowExecutionTransitionError, match="queue cancellation"):
        await coordinator.fail_task_attempt(
            session,
            claim,
            execution_id=execution_id,
            task_execution_id=task_execution_id,
            error_code="TASK_CANCELLED",
            cancelled=True,
        )

    assert execution.status == "running"
    assert task.status == "running"
    assert attempt.status == "running"
    session.flush.assert_not_awaited()
