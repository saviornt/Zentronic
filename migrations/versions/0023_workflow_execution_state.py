"""Persist Workflow execution state, task attempts, and append-only events."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0023_workflow_execution_state"
down_revision = "0022_workflow_permissions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Create tenant-bound execution state and immutable execution history."""
    op.create_unique_constraint(
        "uq_workflow_definitions_organization_id",
        "workflow_definitions",
        ["organization_id", "id"],
    )
    op.create_unique_constraint(
        "uq_workflow_versions_workflow_id",
        "workflow_versions",
        ["workflow_id", "id"],
    )

    op.create_table(
        "workflow_executions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("workflow_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("workflow_version_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("trigger_type", sa.String(length=24), nullable=False),
        sa.Column("trigger_reference", sa.String(length=255), nullable=True),
        sa.Column("idempotency_key", sa.String(length=255), nullable=True),
        sa.Column("correlation_id", sa.String(length=128), nullable=True),
        sa.Column("input_data", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("context_data", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("output_data", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_by_service_identity_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("deadline_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancel_requested_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("failure_code", sa.String(length=100), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('created', 'validating', 'queued', 'running', 'waiting', "
            "'suspended', 'cancelling', 'cancelled', 'completed', 'failed', "
            "'timed_out', 'compensating', 'compensated')",
            name="ck_workflow_executions_valid_status",
        ),
        sa.CheckConstraint(
            "trigger_type IN ('manual', 'api', 'schedule', 'event', 'webhook', 'workflow')",
            name="ck_workflow_executions_valid_trigger_type",
        ),
        sa.CheckConstraint(
            "(created_by_user_id IS NULL) <> (created_by_service_identity_id IS NULL)",
            name="ck_workflow_executions_single_creator",
        ),
        sa.CheckConstraint(
            "jsonb_typeof(input_data) = 'object'",
            name="ck_workflow_executions_input_object",
        ),
        sa.CheckConstraint(
            "jsonb_typeof(context_data) = 'object'",
            name="ck_workflow_executions_context_object",
        ),
        sa.CheckConstraint(
            "output_data IS NULL OR jsonb_typeof(output_data) = 'object'",
            name="ck_workflow_executions_output_object",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "workflow_id"],
            ["workflow_definitions.organization_id", "workflow_definitions.id"],
            name="fk_workflow_executions_organization_workflow",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["workflow_id", "workflow_version_id"],
            ["workflow_versions.workflow_id", "workflow_versions.id"],
            name="fk_workflow_executions_workflow_version",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
            name="fk_workflow_executions_created_by_user_id_users",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_service_identity_id"],
            ["platform_service_identities.id"],
            name="fk_workflow_executions_creator_service",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_workflow_executions"),
        sa.UniqueConstraint(
            "organization_id",
            "idempotency_key",
            name="uq_workflow_executions_org_idempotency",
        ),
    )
    op.create_index(
        "ix_workflow_executions_org_status_created",
        "workflow_executions",
        ["organization_id", "status", "created_at"],
    )
    op.create_index(
        "ix_workflow_executions_workflow_status",
        "workflow_executions",
        ["workflow_id", "status"],
    )

    op.create_table(
        "workflow_task_executions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("execution_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("task_id", sa.String(length=64), nullable=False),
        sa.Column("task_type", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("attempt_count", sa.Integer(), nullable=False),
        sa.Column("max_attempts", sa.Integer(), nullable=False),
        sa.Column("idempotency_key", sa.String(length=255), nullable=True),
        sa.Column("input_data", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("output_data", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("queue_task_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "available_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error_code", sa.String(length=100), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'ready', 'queued', 'running', 'waiting', "
            "'succeeded', 'failed', 'skipped', 'cancelled', 'timed_out', "
            "'compensating', 'compensated')",
            name="ck_workflow_task_executions_valid_status",
        ),
        sa.CheckConstraint(
            "attempt_count >= 0",
            name="ck_workflow_task_executions_nonnegative_attempt_count",
        ),
        sa.CheckConstraint(
            "max_attempts > 0",
            name="ck_workflow_task_executions_positive_max_attempts",
        ),
        sa.CheckConstraint(
            "attempt_count <= max_attempts",
            name="ck_workflow_task_executions_attempt_count_within_limit",
        ),
        sa.CheckConstraint(
            "jsonb_typeof(input_data) = 'object'",
            name="ck_workflow_task_executions_input_object",
        ),
        sa.CheckConstraint(
            "output_data IS NULL OR jsonb_typeof(output_data) = 'object'",
            name="ck_workflow_task_executions_output_object",
        ),
        sa.ForeignKeyConstraint(
            ["execution_id"],
            ["workflow_executions.id"],
            name="fk_workflow_task_executions_execution",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_workflow_task_executions"),
        sa.UniqueConstraint(
            "execution_id",
            "task_id",
            name="uq_workflow_task_executions_execution_task",
        ),
    )
    op.create_index(
        "ix_workflow_task_executions_status_available",
        "workflow_task_executions",
        ["status", "available_at"],
    )

    op.create_table(
        "workflow_task_attempts",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("task_execution_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("attempt_number", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("queue_task_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("worker_identity", sa.String(length=255), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error_code", sa.String(length=100), nullable=True),
        sa.Column("error_message", sa.String(length=2000), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "attempt_number > 0",
            name="ck_workflow_task_attempts_positive_attempt_number",
        ),
        sa.CheckConstraint(
            "status IN ('queued', 'running', 'succeeded', 'failed', 'timed_out', 'cancelled')",
            name="ck_workflow_task_attempts_valid_status",
        ),
        sa.ForeignKeyConstraint(
            ["task_execution_id"],
            ["workflow_task_executions.id"],
            name="fk_workflow_task_attempts_task_execution",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_workflow_task_attempts"),
        sa.UniqueConstraint(
            "task_execution_id",
            "attempt_number",
            name="uq_workflow_task_attempts_task_number",
        ),
    )
    op.create_index(
        "ix_workflow_task_attempts_task_created",
        "workflow_task_attempts",
        ["task_execution_id", "created_at"],
    )

    op.create_table(
        "workflow_execution_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("execution_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("sequence_number", sa.Integer(), nullable=False),
        sa.Column("event_type", sa.String(length=100), nullable=False),
        sa.Column("metadata", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("actor_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("actor_service_identity_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "sequence_number > 0",
            name="ck_workflow_execution_events_positive_sequence_number",
        ),
        sa.CheckConstraint(
            "jsonb_typeof(metadata) = 'object'",
            name="ck_workflow_execution_events_metadata_object",
        ),
        sa.CheckConstraint(
            "NOT (actor_user_id IS NOT NULL AND actor_service_identity_id IS NOT NULL)",
            name="ck_workflow_execution_events_single_actor",
        ),
        sa.ForeignKeyConstraint(
            ["execution_id"],
            ["workflow_executions.id"],
            name="fk_workflow_execution_events_execution",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["actor_user_id"],
            ["users.id"],
            name="fk_workflow_execution_events_actor_user_id_users",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["actor_service_identity_id"],
            ["platform_service_identities.id"],
            name="fk_workflow_execution_events_actor_service",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_workflow_execution_events"),
        sa.UniqueConstraint(
            "execution_id",
            "sequence_number",
            name="uq_workflow_execution_events_execution_sequence",
        ),
    )
    op.create_index(
        "ix_workflow_execution_events_execution_sequence",
        "workflow_execution_events",
        ["execution_id", "sequence_number"],
    )

    op.execute(
        """
        CREATE FUNCTION reject_workflow_execution_event_mutation()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
            RAISE EXCEPTION 'Workflow execution events are append-only'
                USING ERRCODE = '55000';
            RETURN NULL;
        END;
        $$
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_workflow_execution_events_append_only
        BEFORE UPDATE OR DELETE ON workflow_execution_events
        FOR EACH ROW EXECUTE FUNCTION reject_workflow_execution_event_mutation()
        """
    )


def downgrade() -> None:
    """Remove execution persistence and restore the prior definition/version constraints."""
    op.execute(
        "DROP TRIGGER trg_workflow_execution_events_append_only ON workflow_execution_events"
    )
    op.execute("DROP FUNCTION reject_workflow_execution_event_mutation()")
    op.drop_index(
        "ix_workflow_execution_events_execution_sequence",
        table_name="workflow_execution_events",
    )
    op.drop_table("workflow_execution_events")
    op.drop_index("ix_workflow_task_attempts_task_created", table_name="workflow_task_attempts")
    op.drop_table("workflow_task_attempts")
    op.drop_index(
        "ix_workflow_task_executions_status_available",
        table_name="workflow_task_executions",
    )
    op.drop_table("workflow_task_executions")
    op.drop_index(
        "ix_workflow_executions_workflow_status",
        table_name="workflow_executions",
    )
    op.drop_index(
        "ix_workflow_executions_org_status_created",
        table_name="workflow_executions",
    )
    op.drop_table("workflow_executions")
    op.drop_constraint(
        "uq_workflow_versions_workflow_id",
        "workflow_versions",
        type_="unique",
    )
    op.drop_constraint(
        "uq_workflow_definitions_organization_id",
        "workflow_definitions",
        type_="unique",
    )
