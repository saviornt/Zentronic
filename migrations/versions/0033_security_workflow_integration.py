"""Join the security increment and validated Workflow migration histories."""

revision = "0033_security_workflow_integration"
down_revision = ("0026_task_tenant_workflow", "0032_task_submitter_scope")
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Record both applied histories without changing platform data."""


def downgrade() -> None:
    """Reopen the independent histories without changing platform data."""
