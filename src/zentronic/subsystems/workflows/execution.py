"""Workflow execution lifecycle states and legal transition rules."""

from enum import StrEnum


class WorkflowExecutionStatus(StrEnum):
    """Durable states for one workflow execution."""

    CREATED = "created"
    VALIDATING = "validating"
    QUEUED = "queued"
    RUNNING = "running"
    WAITING = "waiting"
    SUSPENDED = "suspended"
    CANCELLING = "cancelling"
    CANCELLED = "cancelled"
    COMPLETED = "completed"
    FAILED = "failed"
    TIMED_OUT = "timed_out"
    COMPENSATING = "compensating"
    COMPENSATED = "compensated"


class WorkflowTriggerType(StrEnum):
    """Supported execution trigger categories."""

    MANUAL = "manual"
    API = "api"
    SCHEDULE = "schedule"
    EVENT = "event"
    WEBHOOK = "webhook"
    WORKFLOW = "workflow"


class WorkflowExecutionTransitionError(ValueError):
    """Raised when a requested workflow lifecycle transition is not legal."""


class WorkflowExecutionStateMachine:
    """Enforce the normative execution lifecycle transition graph."""

    _TRANSITIONS: dict[WorkflowExecutionStatus, frozenset[WorkflowExecutionStatus]] = {
        WorkflowExecutionStatus.CREATED: frozenset(
            {
                WorkflowExecutionStatus.VALIDATING,
                WorkflowExecutionStatus.QUEUED,
                WorkflowExecutionStatus.CANCELLED,
                WorkflowExecutionStatus.FAILED,
            }
        ),
        WorkflowExecutionStatus.VALIDATING: frozenset(
            {
                WorkflowExecutionStatus.QUEUED,
                WorkflowExecutionStatus.CANCELLED,
                WorkflowExecutionStatus.FAILED,
            }
        ),
        WorkflowExecutionStatus.QUEUED: frozenset(
            {
                WorkflowExecutionStatus.RUNNING,
                WorkflowExecutionStatus.WAITING,
                WorkflowExecutionStatus.CANCELLING,
                WorkflowExecutionStatus.CANCELLED,
                WorkflowExecutionStatus.FAILED,
            }
        ),
        WorkflowExecutionStatus.RUNNING: frozenset(
            {
                WorkflowExecutionStatus.WAITING,
                WorkflowExecutionStatus.SUSPENDED,
                WorkflowExecutionStatus.CANCELLING,
                WorkflowExecutionStatus.CANCELLED,
                WorkflowExecutionStatus.COMPLETED,
                WorkflowExecutionStatus.FAILED,
                WorkflowExecutionStatus.TIMED_OUT,
                WorkflowExecutionStatus.COMPENSATING,
            }
        ),
        WorkflowExecutionStatus.WAITING: frozenset(
            {
                WorkflowExecutionStatus.QUEUED,
                WorkflowExecutionStatus.RUNNING,
                WorkflowExecutionStatus.SUSPENDED,
                WorkflowExecutionStatus.CANCELLING,
                WorkflowExecutionStatus.CANCELLED,
                WorkflowExecutionStatus.FAILED,
                WorkflowExecutionStatus.TIMED_OUT,
            }
        ),
        WorkflowExecutionStatus.SUSPENDED: frozenset(
            {
                WorkflowExecutionStatus.QUEUED,
                WorkflowExecutionStatus.CANCELLING,
                WorkflowExecutionStatus.CANCELLED,
            }
        ),
        WorkflowExecutionStatus.CANCELLING: frozenset(
            {
                WorkflowExecutionStatus.CANCELLED,
                WorkflowExecutionStatus.COMPENSATING,
                WorkflowExecutionStatus.COMPENSATED,
                WorkflowExecutionStatus.FAILED,
            }
        ),
        WorkflowExecutionStatus.COMPENSATING: frozenset(
            {
                WorkflowExecutionStatus.COMPENSATED,
                WorkflowExecutionStatus.FAILED,
            }
        ),
        WorkflowExecutionStatus.CANCELLED: frozenset(),
        WorkflowExecutionStatus.COMPLETED: frozenset(),
        WorkflowExecutionStatus.FAILED: frozenset(),
        WorkflowExecutionStatus.TIMED_OUT: frozenset(),
        WorkflowExecutionStatus.COMPENSATED: frozenset(),
    }

    @classmethod
    def transition(
        cls,
        current: WorkflowExecutionStatus,
        target: WorkflowExecutionStatus,
    ) -> None:
        """Require target to be a permitted successor of the current state.

        Args:
            current: Persisted workflow execution state.
            target: Requested next workflow execution state.

        Raises:
            WorkflowExecutionTransitionError: If the transition is not in the
                authoritative workflow lifecycle graph.

        """
        if target not in cls._TRANSITIONS[current]:
            raise WorkflowExecutionTransitionError(
                f"Workflow execution cannot transition from {current.value} to {target.value}"
            )
