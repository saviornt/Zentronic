"""Join the Workflow and task tenant integrity migration histories."""

revision = "0026_task_tenant_workflow"
down_revision = ("0024_workflow_exec_perms", "0025_task_service_tenant")
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Record both migration histories without changing schema or data."""


def downgrade() -> None:
    """Reopen the two migration histories without changing schema or data."""
