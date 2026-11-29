"""Add outbox dispatch leases so publishing occurs outside DB transactions."""

from alembic import op

revision = "0002_outbox_leases"
down_revision = "0001_platform_foundation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Add lease expiry for crash-safe outbox dispatcher recovery."""

    op.execute(
        "ALTER TABLE platform_outbox_events "
        "ADD COLUMN lease_expires_at TIMESTAMPTZ NULL"
    )


def downgrade() -> None:
    """Remove the dispatcher lease column."""

    op.execute(
        "ALTER TABLE platform_outbox_events DROP COLUMN lease_expires_at"
    )
