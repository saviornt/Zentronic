"""Join scoped outbox policies with the combined security history."""

revision = "0039_combined_outbox_workflow"
down_revision = ("0037_combined_vault_workflow", "0038_outbox_row_security")
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Record the combined histories without changing data."""


def downgrade() -> None:
    """Reopen the independent histories without changing data."""
