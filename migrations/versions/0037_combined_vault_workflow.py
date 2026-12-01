"""Join private vault row policies with the combined Workflow history."""

revision = "0037_combined_vault_workflow"
down_revision = ("0035_workflow_security_heads", "0036_vault_row_security")
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Record that both histories have applied."""


def downgrade() -> None:
    """Reopen the independent migration heads without changing data."""
