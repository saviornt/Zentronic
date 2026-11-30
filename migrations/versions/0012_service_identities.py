"""Add non-human service identities and scoped credentials."""

from alembic import op

revision = "0012_service_identities"
down_revision = "0011_platform_outbox_scope"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Create service principals and digest-only client credentials."""
    op.execute(
        """
        CREATE TABLE platform_service_identities (
            id UUID PRIMARY KEY,
            organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
            name VARCHAR(160) NOT NULL,
            created_by UUID NOT NULL REFERENCES users(id),
            is_active BOOLEAN NOT NULL DEFAULT TRUE,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            revoked_at TIMESTAMPTZ,
            CONSTRAINT uq_platform_service_org_name
                UNIQUE (organization_id, name)
        )
        """
    )
    op.execute(
        """
        CREATE INDEX ix_platform_service_identities_org
        ON platform_service_identities (organization_id, is_active)
        """
    )
    op.execute(
        """
        CREATE TABLE platform_service_credentials (
            id UUID PRIMARY KEY,
            service_identity_id UUID NOT NULL
                REFERENCES platform_service_identities(id) ON DELETE CASCADE,
            client_id VARCHAR(80) NOT NULL UNIQUE,
            secret_digest VARCHAR(64) NOT NULL,
            scopes JSONB NOT NULL,
            expires_at TIMESTAMPTZ NOT NULL,
            revoked_at TIMESTAMPTZ,
            last_used_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )
    op.execute(
        """
        CREATE INDEX ix_platform_service_credentials_identity
        ON platform_service_credentials (service_identity_id, expires_at)
        """
    )


def downgrade() -> None:
    """Remove service credentials and identities."""
    op.drop_index(
        "ix_platform_service_credentials_identity",
        table_name="platform_service_credentials",
    )
    op.drop_table("platform_service_credentials")
    op.drop_index(
        "ix_platform_service_identities_org",
        table_name="platform_service_identities",
    )
    op.drop_table("platform_service_identities")
