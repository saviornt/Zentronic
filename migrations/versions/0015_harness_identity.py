"""Add platform harness registration records."""

from alembic import op

revision = "0015_harness_identity"
down_revision = "0014_task_execution_identity"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Persist harness registrations without taking ownership of harness workflows."""
    op.execute(
        """
        CREATE TABLE platform_harness_identities (
            id UUID PRIMARY KEY,
            organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
            name VARCHAR(160) NOT NULL,
            adapter_type VARCHAR(120) NOT NULL,
            created_by UUID NOT NULL REFERENCES users(id),
            is_active BOOLEAN NOT NULL DEFAULT TRUE,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            revoked_at TIMESTAMPTZ,
            CONSTRAINT uq_platform_harness_organization_name
                UNIQUE (organization_id, name)
        )
        """
    )
    op.execute(
        """
        CREATE INDEX ix_platform_harness_org_active
        ON platform_harness_identities (organization_id, is_active)
        """
    )


def downgrade() -> None:
    """Remove harness registrations."""
    op.drop_index("ix_platform_harness_org_active", table_name="platform_harness_identities")
    op.drop_table("platform_harness_identities")
