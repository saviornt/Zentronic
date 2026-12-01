"""Force organization and account row policies on vault records."""

from alembic import op

revision = "0036_vault_row_security"
down_revision = "0032_task_submitter_scope"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Install private vault and tenant-key policies without modifying data."""
    op.execute(
        """
        CREATE POLICY private_vault_owner ON platform_secrets
        USING (
            organization_id = nullif(current_setting('zentronic.tenant_id', true), '')::uuid
            AND created_by = nullif(current_setting('zentronic.account_id', true), '')::uuid
        )
        """
    )
    op.execute(
        """
        CREATE POLICY vault_key_tenant ON platform_tenant_secret_keys
        USING (
            organization_id = nullif(current_setting('zentronic.tenant_id', true), '')::uuid
            AND nullif(current_setting('zentronic.account_id', true), '') IS NOT NULL
        )
        """
    )
    # Without WITH CHECK, PostgreSQL applies the same expression to writes.
    op.execute(
        """
        CREATE POLICY vault_record_maintenance ON platform_secrets
        USING (pg_has_role(current_user, to_regrole('zentronic_vault_maintenance'), 'MEMBER'))
        """
    )
    op.execute(
        """
        CREATE POLICY vault_key_maintenance ON platform_tenant_secret_keys
        USING (pg_has_role(current_user, to_regrole('zentronic_vault_maintenance'), 'MEMBER'))
        """
    )
    op.execute("ALTER TABLE platform_secrets ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE platform_secrets FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE platform_tenant_secret_keys ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE platform_tenant_secret_keys FORCE ROW LEVEL SECURITY")


def downgrade() -> None:
    """Remove the policies while preserving vault ciphertext and keys."""
    op.execute("ALTER TABLE platform_secrets NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE platform_secrets DISABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE platform_tenant_secret_keys NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE platform_tenant_secret_keys DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY vault_record_maintenance ON platform_secrets")
    op.execute("DROP POLICY private_vault_owner ON platform_secrets")
    op.execute("DROP POLICY vault_key_maintenance ON platform_tenant_secret_keys")
    op.execute("DROP POLICY vault_key_tenant ON platform_tenant_secret_keys")
