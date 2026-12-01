"""Foundational durable task and transactional outbox records."""

from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from zentronic.infrastructure.database.base import Base


class TaskRecord(Base):
    """Authoritative durable task state; delivery is at-least-once.

    The task subsystem owns transitions. The tenant, submitter, and supplied
    idempotency key identify a request. The lease identifies the current claim.
    Delivery may retry after a lost claim.

    Attributes:
        id: Durable task identifier.
        organization_id: Tenant owning the task.
        submitted_by_user_id: Optional human initiator.
        submitted_by_service_identity_id: Optional service initiator from the same tenant.
        execution_target: Platform or registered harness target.
        delegated_scopes: Explicit execution permissions.
        task_type: Handler selection key.
        payload: JSON task input.
        status: Current durable queue state.
        idempotency_key: Optional submitter-scoped submission key within the tenant.
        attempts: Number of claims recorded.
        max_attempts: Configured attempt limit.
        available_at: Earliest eligible delivery time.
        worker_id: Current claimant, if any.
        lease_expires_at: Current claim expiration, if any.
        cancel_requested_at: Cooperative cancellation request timestamp.
        last_error: Recorded failure detail, if any.
        created_at: Record creation timestamp.
        updated_at: Most recent update timestamp.

    """

    __tablename__ = "platform_tasks"
    __table_args__ = (
        Index("ix_platform_tasks_claim", "status", "available_at"),
        Index("ix_platform_tasks_lease", "status", "lease_expires_at"),
        Index(
            "uq_task_submitter_idempotency",
            "organization_id",
            "submitted_by_user_id",
            "submitted_by_service_identity_id",
            "idempotency_key",
            unique=True,
            postgresql_nulls_not_distinct=True,
            postgresql_where=text("idempotency_key IS NOT NULL"),
        ),
        ForeignKeyConstraint(
            ["organization_id", "submitted_by_service_identity_id"],
            ["platform_service_identities.organization_id", "platform_service_identities.id"],
            name="fk_platform_tasks_service_identity_tenant",
        ),
        CheckConstraint(
            "submitted_by_user_id IS NULL OR submitted_by_service_identity_id IS NULL",
            name="ck_platform_tasks_single_initiator",
        ),
        CheckConstraint(
            "execution_target = 'platform' OR ("
            "execution_target ~ "
            "'^harness:[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-"
            "[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$' "
            "AND delegated_scopes ? 'harness:execute')",
            name="ck_platform_tasks_execution_target",
        ),
        CheckConstraint(
            "jsonb_typeof(delegated_scopes) = 'array'",
            name="ck_platform_tasks_delegated_scopes_array",
        ),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("organizations.id"), nullable=False
    )
    submitted_by_user_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id")
    )
    submitted_by_service_identity_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True))
    execution_target: Mapped[str] = mapped_column(String(200), nullable=False, default="platform")
    delegated_scopes: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    task_type: Mapped[str] = mapped_column(String(160), nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    idempotency_key: Mapped[str | None] = mapped_column(String(255))
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    available_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    worker_id: Mapped[str | None] = mapped_column(String(128))
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancel_requested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class TaskAttempt(Base):
    """Per-attempt execution history, updated when execution settles.

    The task and attempt number identify one execution attempt. The worker records
    its final status, error and finish time after attempting a queue transition.

    Attributes:
        id: Attempt identifier.
        task_id: Owning durable task.
        worker_id: Worker that claimed the attempt.
        attempt_number: Attempt sequence number within the task.
        status: Running or settled attempt state.
        error: Recorded failure or cancellation detail.
        started_at: Attempt creation timestamp.
        finished_at: Settlement timestamp, if recorded.

    """

    __tablename__ = "platform_task_attempts"
    __table_args__ = (
        UniqueConstraint(
            "task_id", "attempt_number", name="uq_platform_task_attempts_task_attempt"
        ),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    task_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("platform_tasks.id", ondelete="CASCADE"), nullable=False
    )
    worker_id: Mapped[str] = mapped_column(String(128), nullable=False)
    attempt_number: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    error: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class OutboxEvent(Base):
    """Durable event committed atomically with the originating domain change.

    The eventing subsystem owns claim and delivery state. Publication is
    at-least-once; consumers must tolerate duplicate delivery.

    Attributes:
        id: Event identifier.
        organization_id: Optional owning tenant for a scoped event.
        event_type: Event contract identifier.
        payload: JSON event envelope content.
        correlation_id: Optional correlation identifier.
        status: Current delivery state.
        attempts: Recorded delivery claim count.
        available_at: Earliest eligible delivery time.
        lease_expires_at: Current dispatch claim expiration.
        lease_token: Claim token used to fence settlement.
        delivered_at: Successful delivery timestamp.
        last_error: Recorded dispatch failure detail.
        created_at: Event creation timestamp.

    """

    __tablename__ = "platform_outbox_events"
    __table_args__ = (Index("ix_platform_outbox_pending", "status", "available_at"),)

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("organizations.id")
    )
    event_type: Mapped[str] = mapped_column(String(160), nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    correlation_id: Mapped[str | None] = mapped_column(String(128))
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    available_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    lease_token: Mapped[str | None] = mapped_column(String(64))
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class ProcessedEvent(Base):
    """Durable inbox deduplication record scoped to one logical consumer.

    The consumer name and event identifier form the unique deduplication key.
    Retention cleanup may remove old records.

    Attributes:
        id: Deduplication record identifier.
        consumer_name: Logical consumer namespace.
        event_id: Event recognized by that consumer.
        processed_at: Deduplication record creation timestamp.

    """

    __tablename__ = "platform_processed_events"
    __table_args__ = (
        UniqueConstraint("consumer_name", "event_id", name="uq_platform_processed_consumer_event"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    consumer_name: Mapped[str] = mapped_column(String(160), nullable=False)
    event_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    processed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
