"""Workflow-owned definition and immutable-version persistence models."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from zentronic.infrastructure.database.base import Base


class WorkflowRecord(Base):
    """Organization-owned workflow identity and mutable descriptive metadata."""

    __tablename__ = "workflow_definitions"
    __table_args__ = (
        Index(
            "uq_workflow_owner_slug",
            "organization_id",
            "created_by_user_id",
            "created_by_service_identity_id",
            "slug",
            unique=True,
            postgresql_nulls_not_distinct=True,
        ),
        UniqueConstraint("organization_id", "id", name="uq_workflow_definitions_organization_id"),
        CheckConstraint(
            "(created_by_user_id IS NULL) <> (created_by_service_identity_id IS NULL)",
            name="single_creator",
        ),
        Index("ix_workflow_definitions_org_created", "organization_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    slug: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(String(2000), nullable=False, default="")
    created_by_user_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT")
    )
    created_by_service_identity_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey(
            "platform_service_identities.id",
            ondelete="RESTRICT",
            name="fk_workflow_definitions_creator_service",
        ),
    )
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class WorkflowShareRecord(Base):
    """Private workflow execution granted by the owner to one tenant member."""

    __tablename__ = "workflow_execution_shares"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "workflow_id"],
            ["workflow_definitions.organization_id", "workflow_definitions.id"],
            name="fk_workflow_share_tenant_workflow",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["organization_id", "recipient_id"],
            ["organization_memberships.organization_id", "organization_memberships.user_id"],
            name="fk_workflow_share_tenant_recipient",
            ondelete="CASCADE",
        ),
        Index("ix_workflow_share_scope", "organization_id", "workflow_id", "recipient_id"),
        Index("ix_workflow_share_recipient", "organization_id", "recipient_id"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    workflow_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    recipient_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class WorkflowVersionRecord(Base):
    """Versioned workflow definition; published rows are immutable at the database layer."""

    __tablename__ = "workflow_versions"
    __table_args__ = (
        UniqueConstraint(
            "workflow_id",
            "version_number",
            name="uq_workflow_versions_workflow_version",
        ),
        UniqueConstraint("workflow_id", "id", name="uq_workflow_versions_workflow_id"),
        CheckConstraint("version_number > 0", name="positive_version"),
        CheckConstraint(
            "length(definition_hash) = 64",
            name="definition_hash_length",
        ),
        CheckConstraint(
            "jsonb_typeof(definition) = 'object'",
            name="definition_object",
        ),
        CheckConstraint(
            "(created_by_user_id IS NULL) <> (created_by_service_identity_id IS NULL)",
            name="single_creator",
        ),
        Index("ix_workflow_versions_workflow_created", "workflow_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    workflow_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("workflow_definitions.id", ondelete="RESTRICT"),
        nullable=False,
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    definition: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False)
    definition_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_by_user_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT")
    )
    created_by_service_identity_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey(
            "platform_service_identities.id",
            ondelete="RESTRICT",
            name="fk_workflow_versions_creator_service",
        ),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class WorkflowExecutionRecord(Base):
    """Durable execution identity and coordinator-owned lifecycle state."""

    __tablename__ = "workflow_executions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "workflow_id"],
            ["workflow_definitions.organization_id", "workflow_definitions.id"],
            name="fk_workflow_executions_organization_workflow",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["workflow_id", "workflow_version_id"],
            ["workflow_versions.workflow_id", "workflow_versions.id"],
            name="fk_workflow_executions_workflow_version",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "status IN ('created', 'validating', 'queued', 'running', 'waiting', "
            "'suspended', 'cancelling', 'cancelled', 'completed', 'failed', "
            "'timed_out', 'compensating', 'compensated')",
            name="valid_status",
        ),
        CheckConstraint(
            "trigger_type IN ('manual', 'api', 'schedule', 'event', 'webhook', 'workflow')",
            name="valid_trigger_type",
        ),
        CheckConstraint(
            "(created_by_user_id IS NULL) <> (created_by_service_identity_id IS NULL)",
            name="single_creator",
        ),
        CheckConstraint("jsonb_typeof(input_data) = 'object'", name="input_object"),
        CheckConstraint("jsonb_typeof(context_data) = 'object'", name="context_object"),
        CheckConstraint(
            "output_data IS NULL OR jsonb_typeof(output_data) = 'object'",
            name="output_object",
        ),
        Index(
            "uq_workflow_invoker_idempotency",
            "organization_id",
            "created_by_user_id",
            "created_by_service_identity_id",
            "idempotency_key",
            unique=True,
            postgresql_nulls_not_distinct=True,
            postgresql_where=text("idempotency_key IS NOT NULL"),
        ),
        Index(
            "ix_workflow_executions_org_status_created",
            "organization_id",
            "status",
            "created_at",
        ),
        Index("ix_workflow_executions_workflow_status", "workflow_id", "status"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    workflow_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    workflow_version_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="created")
    trigger_type: Mapped[str] = mapped_column(String(24), nullable=False, default="manual")
    trigger_reference: Mapped[str | None] = mapped_column(String(255))
    idempotency_key: Mapped[str | None] = mapped_column(String(255))
    correlation_id: Mapped[str | None] = mapped_column(String(128))
    input_data: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False, default=dict)
    context_data: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False, default=dict)
    output_data: Mapped[dict[str, object] | None] = mapped_column(JSONB)
    created_by_user_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT")
    )
    created_by_service_identity_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey(
            "platform_service_identities.id",
            ondelete="RESTRICT",
            name="fk_workflow_executions_creator_service",
        ),
    )
    deadline_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancel_requested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    failure_code: Mapped[str | None] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class WorkflowTaskExecutionRecord(Base):
    """Coordinator-owned state for one logical task node within an execution."""

    __tablename__ = "workflow_task_executions"
    __table_args__ = (
        UniqueConstraint(
            "execution_id",
            "task_id",
            name="uq_workflow_task_executions_execution_task",
        ),
        CheckConstraint(
            "status IN ('pending', 'ready', 'queued', 'running', 'waiting', "
            "'succeeded', 'failed', 'skipped', 'cancelled', 'timed_out', "
            "'compensating', 'compensated')",
            name="valid_status",
        ),
        CheckConstraint("attempt_count >= 0", name="nonnegative_attempt_count"),
        CheckConstraint("max_attempts > 0", name="positive_max_attempts"),
        CheckConstraint("attempt_count <= max_attempts", name="attempt_count_within_limit"),
        CheckConstraint("jsonb_typeof(input_data) = 'object'", name="input_object"),
        CheckConstraint(
            "output_data IS NULL OR jsonb_typeof(output_data) = 'object'",
            name="output_object",
        ),
        Index("ix_workflow_task_executions_status_available", "status", "available_at"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    execution_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey(
            "workflow_executions.id",
            ondelete="RESTRICT",
            name="fk_workflow_task_executions_execution",
        ),
        nullable=False,
    )
    task_id: Mapped[str] = mapped_column(String(64), nullable=False)
    task_type: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    idempotency_key: Mapped[str | None] = mapped_column(String(255))
    input_data: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False, default=dict)
    output_data: Mapped[dict[str, object] | None] = mapped_column(JSONB)
    queue_task_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True))
    available_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error_code: Mapped[str | None] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class WorkflowTaskAttemptRecord(Base):
    """One durable delivery/execution attempt for a logical workflow task."""

    __tablename__ = "workflow_task_attempts"
    __table_args__ = (
        UniqueConstraint(
            "task_execution_id",
            "attempt_number",
            name="uq_workflow_task_attempts_task_number",
        ),
        CheckConstraint("attempt_number > 0", name="positive_attempt_number"),
        CheckConstraint(
            "status IN ('queued', 'running', 'succeeded', 'failed', 'timed_out', 'cancelled')",
            name="valid_status",
        ),
        Index("ix_workflow_task_attempts_task_created", "task_execution_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    task_execution_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey(
            "workflow_task_executions.id",
            ondelete="RESTRICT",
            name="fk_workflow_task_attempts_task_execution",
        ),
        nullable=False,
    )
    attempt_number: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="queued")
    queue_task_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True))
    worker_identity: Mapped[str | None] = mapped_column(String(255))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error_code: Mapped[str | None] = mapped_column(String(100))
    error_message: Mapped[str | None] = mapped_column(String(2000))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class WorkflowExecutionEventRecord(Base):
    """Append-only event history for workflow lifecycle and coordinator transitions."""

    __tablename__ = "workflow_execution_events"
    __table_args__ = (
        UniqueConstraint(
            "execution_id",
            "sequence_number",
            name="uq_workflow_execution_events_execution_sequence",
        ),
        CheckConstraint("sequence_number > 0", name="positive_sequence_number"),
        CheckConstraint("jsonb_typeof(metadata) = 'object'", name="metadata_object"),
        CheckConstraint(
            "NOT (actor_user_id IS NOT NULL AND actor_service_identity_id IS NOT NULL)",
            name="single_actor",
        ),
        Index(
            "ix_workflow_execution_events_execution_sequence",
            "execution_id",
            "sequence_number",
        ),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    execution_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey(
            "workflow_executions.id",
            ondelete="RESTRICT",
            name="fk_workflow_execution_events_execution",
        ),
        nullable=False,
    )
    sequence_number: Mapped[int] = mapped_column(Integer, nullable=False)
    event_type: Mapped[str] = mapped_column(String(100), nullable=False)
    event_metadata: Mapped[dict[str, object]] = mapped_column(
        "metadata", JSONB, nullable=False, default=dict
    )
    actor_user_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT")
    )
    actor_service_identity_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey(
            "platform_service_identities.id",
            ondelete="RESTRICT",
            name="fk_workflow_execution_events_actor_service",
        ),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
