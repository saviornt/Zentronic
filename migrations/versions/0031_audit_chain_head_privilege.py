"""Expose only chain-head metadata to the application audit writer."""

from alembic import op

revision = "0031_audit_chain_head_privilege"
down_revision = "0030_tenant_secret_keys"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Install the narrowly privileged head reader and revoke public access."""
    op.execute(
        """
        CREATE FUNCTION public.zentronic_audit_chain_head()
        RETURNS TABLE (event_hash varchar, created_at timestamptz)
        LANGUAGE sql
        STABLE
        SECURITY DEFINER
        SET search_path = pg_catalog
        AS $func$
            SELECT event.event_hash, event.created_at
            FROM public.security_audit_events AS event
            ORDER BY event.created_at DESC, event.id DESC
            LIMIT 1
        $func$
        """
    )
    op.execute("REVOKE ALL ON FUNCTION public.zentronic_audit_chain_head() FROM PUBLIC")


def downgrade() -> None:
    """Remove the narrow reader without touching the audit log."""
    op.execute("DROP FUNCTION public.zentronic_audit_chain_head()")
