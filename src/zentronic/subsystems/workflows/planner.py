"""Pure deterministic planner for dependency-ready Workflow task nodes."""

from dataclasses import dataclass

from zentronic.subsystems.workflows.definitions import WorkflowDefinitionDocument
from zentronic.subsystems.workflows.validation import WorkflowDefinitionValidator


_TASK_STATES = frozenset(
    {
        "pending",
        "ready",
        "queued",
        "running",
        "waiting",
        "succeeded",
        "failed",
        "skipped",
        "cancelled",
        "timed_out",
        "compensating",
        "compensated",
    }
)
_ACTIVE_TASK_STATES = frozenset({"queued", "running", "compensating"})
_COMPLETED_DEPENDENCY_STATES = frozenset({"succeeded", "skipped"})


@dataclass(frozen=True, slots=True)
class WorkflowExecutionPlan:
    """Read-only scheduling decision; it does not mutate workflow persistence."""

    dispatch_task_ids: tuple[str, ...]
    eligible_task_ids: tuple[str, ...]
    newly_ready_task_ids: tuple[str, ...]
    blocked_task_ids: tuple[str, ...]
    active_task_count: int
    available_slots: int


class WorkflowExecutionPlanner:
    """Calculate deterministic task eligibility without claiming or executing work."""

    def __init__(self, validator: WorkflowDefinitionValidator | None = None) -> None:
        """Initialize the planner with the canonical definition validator.

        Args:
            validator: Optional validator shared with the owning Workflow subsystem.

        """
        self._validator = validator or WorkflowDefinitionValidator()

    def plan(
        self,
        definition: WorkflowDefinitionDocument,
        task_states: dict[str, str],
    ) -> WorkflowExecutionPlan:
        """Calculate dependency-ready tasks without mutating execution state.

        Args:
            definition: Immutable workflow definition for the execution.
            task_states: Current state of every task, keyed by task identifier.

        Returns:
            A deterministic plan containing eligible, blocked, and dispatchable tasks.

        Raises:
            ValueError: If task states do not exactly match the definition or contain
                unsupported state values.

        """
        topological_order = self._validator.validate(definition)
        expected_ids = set(topological_order)
        supplied_ids = set(task_states)
        if supplied_ids != expected_ids:
            missing = sorted(expected_ids - supplied_ids)
            extra = sorted(supplied_ids - expected_ids)
            raise ValueError(
                f"Task state set does not match definition; missing={missing}, extra={extra}"
            )
        invalid_states = sorted(
            {state for state in task_states.values() if state not in _TASK_STATES}
        )
        if invalid_states:
            raise ValueError(f"Unknown workflow task states: {invalid_states}")

        task_by_id = {task.id: task for task in definition.tasks}
        active_count = sum(state in _ACTIVE_TASK_STATES for state in task_states.values())
        available_slots = max(0, definition.max_concurrency - active_count)
        eligible: list[str] = []
        newly_ready: list[str] = []
        blocked: list[str] = []

        for task_id in topological_order:
            state = task_states[task_id]
            if state not in {"ready", "pending"}:
                continue
            dependencies_complete = all(
                task_states[dependency_id] in _COMPLETED_DEPENDENCY_STATES
                for dependency_id in task_by_id[task_id].depends_on
            )
            if dependencies_complete:
                eligible.append(task_id)
                if state == "pending":
                    newly_ready.append(task_id)
            elif state in {"pending", "ready"}:
                blocked.append(task_id)

        return WorkflowExecutionPlan(
            dispatch_task_ids=tuple(eligible[:available_slots]),
            eligible_task_ids=tuple(eligible),
            newly_ready_task_ids=tuple(newly_ready),
            blocked_task_ids=tuple(blocked),
            active_task_count=active_count,
            available_slots=available_slots,
        )
