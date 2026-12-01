"""Apply tenant row-level security to the harness registration table."""

from alembic import op

revision = "0028_harness_row_security"
down_revision = "0027_artifact_shares"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Deny harness rows outside the transaction's verified tenant."""
    op.execute(
        """
        CREATE POLICY harness_tenant_scope ON platform_harness_identities
        USING (
            organization_id = nullif(current_setting('zentronic.tenant_id', true), '')::uuid
        )
        WITH CHECK (
            organization_id = nullif(current_setting('zentronic.tenant_id', true), '')::uuid
        )
        """
    )
    op.execute("ALTER TABLE platform_harness_identities ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE platform_harness_identities FORCE ROW LEVEL SECURITY")


def downgrade() -> None:
    """Remove the harness tenant policy without changing registrations."""
    op.execute("ALTER TABLE platform_harness_identities NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE platform_harness_identities DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY harness_tenant_scope ON platform_harness_identities")
