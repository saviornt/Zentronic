"""Canonical, versioned workflow definition document models."""

from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class WorkflowTaskType(StrEnum):
    """Task types implemented or explicitly staged in the Phase 2 core."""

    CONDITION = "condition"
    TRANSFORM = "transform"
    PARALLEL = "parallel"
    LOOP = "loop"
    WAIT = "wait"
    WORKFLOW_INVOKE = "workflow.invoke"
    APPROVAL = "approval"
    EVENT_PUBLISH = "event.publish"


class WorkflowTaskDefinition(BaseModel):
    """Declarative task node; execution requires a separately registered handler.

    Attributes:
        id: Stable identifier unique within the workflow definition.
        type: Declared handler type for the task.
        depends_on: Direct task dependencies that must complete before dispatch.
        parameters: JSON-compatible, handler-specific task configuration.
        timeout_seconds: Optional per-task execution deadline in seconds.

    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(pattern=r"^[a-z][a-z0-9_-]{0,63}$")
    type: WorkflowTaskType
    depends_on: list[str] = Field(default_factory=list, max_length=128)
    parameters: dict[str, Any] = Field(default_factory=dict)
    timeout_seconds: int | None = Field(default=None, ge=1, le=86_400)


class WorkflowDefinitionDocument(BaseModel):
    """Canonical portable definition stored in an immutable workflow version.

    Attributes:
        schema_version: Supported version of the portable definition schema.
        name: Human-readable workflow name.
        description: Optional workflow description.
        input_schema: JSON Schema describing workflow input.
        output_schema: JSON Schema describing workflow output.
        tasks: Ordered task nodes that form the workflow dependency graph.
        max_concurrency: Maximum number of active task nodes for one execution.

    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal["1.0"] = "1.0"
    name: str = Field(min_length=1, max_length=160)
    description: str = Field(default="", max_length=2_000)
    input_schema: dict[str, Any] = Field(default_factory=dict)
    output_schema: dict[str, Any] = Field(default_factory=dict)
    tasks: list[WorkflowTaskDefinition] = Field(min_length=1, max_length=500)
    max_concurrency: int = Field(default=10, ge=1, le=100)
