"""Add cooperative cancellation requests to durable platform tasks."""

from alembic import op

revision = "0018_task_cancellation"
down_revision = "0017_harness_execution_permission"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Persist cancellation intent separately from terminal task state."""
    op.execute(
        "ALTER TABLE platform_tasks ADD COLUMN cancel_requested_at TIMESTAMPTZ"
    )


def downgrade() -> None:
    """Remove task cancellation metadata."""
    op.execute("ALTER TABLE platform_tasks DROP COLUMN cancel_requested_at")
