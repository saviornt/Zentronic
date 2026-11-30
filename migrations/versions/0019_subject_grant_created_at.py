"""Add creation timestamps to persisted subject grants."""

from alembic import op

revision = "0019_subject_grant_created_at"
down_revision = "0018_task_cancellation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Persist grant creation time for administration and audit inventory."""
    op.execute(
        """
        ALTER TABLE security_subject_grants
        ADD COLUMN created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        """
    )


def downgrade() -> None:
    """Remove the grant creation timestamp."""
    op.execute("ALTER TABLE security_subject_grants DROP COLUMN created_at")
