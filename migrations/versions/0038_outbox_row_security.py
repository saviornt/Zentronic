"""Separate platform and tenant outbox rows at the database boundary."""

from alembic import op

revision = "0038_outbox_row_security"
down_revision = "0036_vault_row_security"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Install scoped outbox and separately granted maintenance policies."""
    op.execute(
        """
        CREATE POLICY outbox_dispatch_scope ON platform_outbox_events
        USING (
            organization_id = nullif(current_setting('zentronic.tenant_id', true), '')::uuid
            OR (
                organization_id IS NULL
                AND current_setting('zentronic.platform_outbox', true) = 'on'
            )
        )
        """
    )
    op.execute(
        """
        CREATE POLICY outbox_privileged_maintenance ON platform_outbox_events
        USING (pg_has_role(current_user, to_regrole('zentronic_outbox_maintenance'), 'MEMBER'))
        """
    )
    op.execute("ALTER TABLE platform_outbox_events ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE platform_outbox_events FORCE ROW LEVEL SECURITY")


def downgrade() -> None:
    """Remove the policies without changing queued events or leases."""
    op.execute("ALTER TABLE platform_outbox_events NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE platform_outbox_events DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY outbox_privileged_maintenance ON platform_outbox_events")
    op.execute("DROP POLICY outbox_dispatch_scope ON platform_outbox_events")
