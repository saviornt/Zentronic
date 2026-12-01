"""Unit tests for the normative Workflow execution state machine."""

import pytest

from zentronic.subsystems.workflows.execution import (
    WorkflowExecutionStateMachine,
    WorkflowExecutionStatus,
    WorkflowExecutionTransitionError,
)


def test_state_machine_accepts_normal_execution_path() -> None:
    """Accept the normal lifecycle from creation through successful completion."""
    WorkflowExecutionStateMachine.transition(
        WorkflowExecutionStatus.CREATED,
        WorkflowExecutionStatus.VALIDATING,
    )
    WorkflowExecutionStateMachine.transition(
        WorkflowExecutionStatus.VALIDATING,
        WorkflowExecutionStatus.QUEUED,
    )
    WorkflowExecutionStateMachine.transition(
        WorkflowExecutionStatus.QUEUED,
        WorkflowExecutionStatus.RUNNING,
    )
    WorkflowExecutionStateMachine.transition(
        WorkflowExecutionStatus.RUNNING,
        WorkflowExecutionStatus.COMPLETED,
    )


def test_state_machine_rejects_terminal_state_reentry() -> None:
    """Reject a transition from completed back to running."""
    with pytest.raises(WorkflowExecutionTransitionError, match="cannot transition"):
        WorkflowExecutionStateMachine.transition(
            WorkflowExecutionStatus.COMPLETED,
            WorkflowExecutionStatus.RUNNING,
        )


def test_state_machine_supports_wait_suspend_and_cancel_paths() -> None:
    """Accept waiting, suspension and cancellation transitions in sequence."""
    WorkflowExecutionStateMachine.transition(
        WorkflowExecutionStatus.RUNNING,
        WorkflowExecutionStatus.WAITING,
    )
    WorkflowExecutionStateMachine.transition(
        WorkflowExecutionStatus.WAITING,
        WorkflowExecutionStatus.SUSPENDED,
    )
    WorkflowExecutionStateMachine.transition(
        WorkflowExecutionStatus.SUSPENDED,
        WorkflowExecutionStatus.CANCELLING,
    )
    WorkflowExecutionStateMachine.transition(
        WorkflowExecutionStatus.CANCELLING,
        WorkflowExecutionStatus.CANCELLED,
    )
