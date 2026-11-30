"""Persist task initiator and explicit execution delegation context."""

from alembic import op

revision = "0014_task_execution_identity"
down_revision = "0013_service_identity_permissions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Add explicit task submitter and execution-target metadata."""
    op.execute(
        "ALTER TABLE platform_tasks ADD COLUMN submitted_by_user_id UUID REFERENCES users(id)"
    )
    op.execute(
        """
        ALTER TABLE platform_tasks
        ADD COLUMN submitted_by_service_identity_id UUID
        REFERENCES platform_service_identities(id)
        """
    )
    op.execute(
        "ALTER TABLE platform_tasks ADD COLUMN execution_target VARCHAR(200) NOT NULL DEFAULT 'platform'"
    )
    op.execute(
        "ALTER TABLE platform_tasks ADD COLUMN delegated_scopes JSONB NOT NULL DEFAULT '[]'::jsonb"
    )
    op.execute(
        """
        ALTER TABLE platform_tasks
        ADD CONSTRAINT ck_platform_tasks_single_initiator
        CHECK (
            submitted_by_user_id IS NULL
            OR submitted_by_service_identity_id IS NULL
        )
        """
    )
    op.execute(
        """
        ALTER TABLE platform_tasks
        ADD CONSTRAINT ck_platform_tasks_execution_target
        CHECK (
            execution_target = 'platform'
            OR (
                execution_target ~
                '^harness:[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-'
                '[0-9a-fA-F]{4}-[0-9a-fA-F]{12}


def downgrade() -> None:
    """Remove task execution identity metadata."""
    op.execute(
        "ALTER TABLE platform_tasks DROP CONSTRAINT ck_platform_tasks_delegated_scopes_array"
    )
    op.execute(
        "ALTER TABLE platform_tasks DROP CONSTRAINT ck_platform_tasks_execution_target"
    )
    op.execute("ALTER TABLE platform_tasks DROP CONSTRAINT ck_platform_tasks_single_initiator")
    op.execute("ALTER TABLE platform_tasks DROP COLUMN delegated_scopes")
    op.execute("ALTER TABLE platform_tasks DROP COLUMN execution_target")
    op.execute("ALTER TABLE platform_tasks DROP COLUMN submitted_by_service_identity_id")
    op.execute("ALTER TABLE platform_tasks DROP COLUMN submitted_by_user_id")

                AND delegated_scopes ? 'harness:execute'
            )
        )
        """
    )
    op.execute(
        """
        ALTER TABLE platform_tasks
        ADD CONSTRAINT ck_platform_tasks_delegated_scopes_array
        CHECK (jsonb_typeof(delegated_scopes) = 'array')
        """
    )


def downgrade() -> None:
    """Remove task execution identity metadata."""
    op.execute("ALTER TABLE platform_tasks DROP CONSTRAINT ck_platform_tasks_single_initiator")
    op.execute("ALTER TABLE platform_tasks DROP COLUMN delegated_scopes")
    op.execute("ALTER TABLE platform_tasks DROP COLUMN execution_target")
    op.execute("ALTER TABLE platform_tasks DROP COLUMN submitted_by_service_identity_id")
    op.execute("ALTER TABLE platform_tasks DROP COLUMN submitted_by_user_id")
