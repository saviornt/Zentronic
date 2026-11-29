"""Add outbox lease fencing and durable consumer deduplication."""

from alembic import op

revision = "0006_outbox_delivery_safety"
down_revision = "0005_password_reset_tokens"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Add lease fencing and consumer inbox deduplication."""
    op.execute("ALTER TABLE platform_outbox_events ADD COLUMN lease_token VARCHAR(64)")
    op.execute(
        """
        CREATE TABLE platform_processed_events (
            id UUID PRIMARY KEY,
            consumer_name VARCHAR(160) NOT NULL,
            event_id UUID NOT NULL,
            processed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_platform_processed_consumer_event
                UNIQUE (consumer_name, event_id)
        )
        """
    )


def downgrade() -> None:
    """Remove inbox deduplication and lease fencing."""
    op.drop_table("platform_processed_events")
    op.execute("ALTER TABLE platform_outbox_events DROP COLUMN lease_token")
