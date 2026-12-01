"""Add owner-approved account sharing for tenant-bound artifacts."""

import sqlalchemy as sa
from alembic import op

revision = "0027_artifact_shares"
down_revision = "0025_task_service_tenant"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Preserve artifacts and create an initially empty private sharing table."""
    op.create_unique_constraint(
        "uq_platform_artifact_tenant_id", "platform_artifacts", ["organization_id", "id"]
    )
    op.create_table(
        "platform_artifact_shares",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("artifact_id", sa.Uuid(), nullable=False),
        sa.Column("recipient_id", sa.Uuid(), nullable=False),
        sa.Column("action", sa.String(6), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["organization_id", "artifact_id"],
            ["platform_artifacts.organization_id", "platform_artifacts.id"],
            name="fk_artifact_share_tenant_artifact",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "recipient_id"],
            ["organization_memberships.organization_id", "organization_memberships.user_id"],
            name="fk_artifact_share_tenant_member",
            ondelete="CASCADE",
        ),
        sa.CheckConstraint("action IN ('read', 'update')", name="ck_artifact_share_action"),
    )
    op.create_index(
        "ix_artifact_share_lookup",
        "platform_artifact_shares",
        ["organization_id", "artifact_id", "recipient_id"],
    )
    op.create_index(
        "ix_artifact_share_recipient",
        "platform_artifact_shares",
        ["organization_id", "recipient_id"],
    )


def downgrade() -> None:
    """Remove the sharing table and preserve artifact and version records."""
    op.drop_table("platform_artifact_shares")
    op.drop_constraint("uq_platform_artifact_tenant_id", "platform_artifacts", type_="unique")
