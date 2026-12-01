"""Record the complete applied Workflow and cross-phase security histories."""

revision = "0035_workflow_security_heads"
down_revision = ("0033_security_workflow", "0034_workflow_owner_sharing")
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Join the histories without changing any tenant data."""


def downgrade() -> None:
    """Reopen the independent histories without changing any tenant data."""
