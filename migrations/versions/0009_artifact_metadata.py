"""Add organization-scoped artifact metadata and immutable versions."""

from alembic import op

revision = "0009_artifact_metadata"
down_revision = "0008_default_security_roles"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Create artifact identity and immutable version tables."""
    op.execute(
        """
        CREATE TABLE platform_artifacts (
            id UUID PRIMARY KEY,
            organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
            owner_id UUID NOT NULL REFERENCES users(id),
            name VARCHAR(255) NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            deleted_at TIMESTAMPTZ
        )
        """
    )
    op.execute(
        """
        CREATE INDEX ix_platform_artifacts_org_created
        ON platform_artifacts (organization_id, created_at)
        """
    )
    op.execute(
        """
        CREATE TABLE platform_artifact_versions (
            id UUID PRIMARY KEY,
            artifact_id UUID NOT NULL REFERENCES platform_artifacts(id) ON DELETE CASCADE,
            version_number INTEGER NOT NULL,
            storage_key UUID NOT NULL UNIQUE,
            sha256 VARCHAR(64) NOT NULL,
            size_bytes INTEGER NOT NULL,
            media_type VARCHAR(160) NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_platform_artifact_versions_artifact_version
                UNIQUE (artifact_id, version_number)
        )
        """
    )


def downgrade() -> None:
    """Remove artifact metadata tables."""
    op.drop_table("platform_artifact_versions")
    op.drop_index("ix_platform_artifacts_org_created", table_name="platform_artifacts")
    op.drop_table("platform_artifacts")
