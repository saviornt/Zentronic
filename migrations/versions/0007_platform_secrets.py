"""Add encrypted organization-scoped secret metadata."""

from alembic import op

revision = "0007_platform_secrets"
down_revision = "0006_outbox_delivery_safety"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Create encrypted secret metadata and organization/name uniqueness."""
    op.execute(
        """
        CREATE TABLE platform_secrets (
            id UUID PRIMARY KEY,
            organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
            name VARCHAR(160) NOT NULL,
            ciphertext BYTEA NOT NULL,
            version INTEGER NOT NULL DEFAULT 1,
            created_by UUID NOT NULL REFERENCES users(id),
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            deleted_at TIMESTAMPTZ,
            CONSTRAINT uq_platform_secrets_organization_name
                UNIQUE (organization_id, name)
        )
        """
    )


def downgrade() -> None:
    """Remove encrypted secret metadata."""
    op.drop_table("platform_secrets")
