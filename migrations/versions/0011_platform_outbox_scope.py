"""Permit platform-scoped outbox events with no organization owner."""

from alembic import op

revision = "0011_platform_outbox_scope"
down_revision = "0010_foundation_integrity"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Allow null organization ownership for platform-level events only."""
    op.execute(
        "ALTER TABLE platform_outbox_events ALTER COLUMN organization_id DROP NOT NULL"
    )


def downgrade() -> None:
    """Restore tenant ownership after refusing to discard platform events."""
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1 FROM platform_outbox_events WHERE organization_id IS NULL
            ) THEN
                RAISE EXCEPTION
                    'Cannot downgrade: platform-level outbox events have no organization';
            END IF;
        END
        $$
        """
    )
    op.execute(
        "ALTER TABLE platform_outbox_events ALTER COLUMN organization_id SET NOT NULL"
    )
