"""Add a tenant-scoped registry for wrapped secret data keys."""

import sqlalchemy as sa
from alembic import op

revision = "0030_tenant_secret_keys"
down_revision = "0029_secret_account_names"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Add the key registry and preserve all historical ciphertext."""
    op.create_table(
        "platform_tenant_secret_keys",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "organization_id",
            sa.Uuid(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("wrapped_key", sa.LargeBinary(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("retired_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("organization_id", "id", name="uq_tenant_secret_key_id"),
    )
    op.create_index(
        "uq_tenant_secret_active_key",
        "platform_tenant_secret_keys",
        ["organization_id"],
        unique=True,
        postgresql_where=sa.text("retired_at IS NULL"),
    )
    op.add_column("platform_secrets", sa.Column("tenant_key_id", sa.Uuid()))
    op.create_foreign_key(
        "fk_secret_tenant_key",
        "platform_secrets",
        "platform_tenant_secret_keys",
        ["organization_id", "tenant_key_id"],
        ["organization_id", "id"],
    )


def downgrade() -> None:
    """Remove the unused schema or reject a destructive downgrade."""
    if op.get_bind().scalar(sa.text("SELECT EXISTS (SELECT 1 FROM platform_tenant_secret_keys)")):
        raise RuntimeError("Tenant keys exist; restore a matching snapshot to downgrade")
    op.drop_constraint("fk_secret_tenant_key", "platform_secrets", type_="foreignkey")
    op.drop_column("platform_secrets", "tenant_key_id")
    op.drop_table("platform_tenant_secret_keys")
