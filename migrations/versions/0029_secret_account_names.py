"""Scope secret names to their owning account within the tenant."""

from alembic import op

revision = "0029_secret_account_names"
down_revision = "0028_harness_row_security"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Preserve secret records and isolate name uniqueness by account."""
    op.create_unique_constraint(
        "uq_platform_secrets_account_name",
        "platform_secrets",
        ["organization_id", "created_by", "name"],
    )
    op.drop_constraint("uq_platform_secrets_organization_name", "platform_secrets", type_="unique")


def downgrade() -> None:
    """Restore tenant-wide name uniqueness if the stored data permits it."""
    op.create_unique_constraint(
        "uq_platform_secrets_organization_name", "platform_secrets", ["organization_id", "name"]
    )
    op.drop_constraint("uq_platform_secrets_account_name", "platform_secrets", type_="unique")
