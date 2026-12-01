"""Scope supplied task idempotency keys to the owning submitter."""

import sqlalchemy as sa
from alembic import op

revision = "0032_task_submitter_scope"
down_revision = "0031_audit_chain_head_privilege"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Preserve tasks and separate idempotency keys by tenant and initiator."""
    op.create_index(
        "uq_task_submitter_idempotency",
        "platform_tasks",
        [
            "organization_id",
            "submitted_by_user_id",
            "submitted_by_service_identity_id",
            "idempotency_key",
        ],
        unique=True,
        postgresql_nulls_not_distinct=True,
        postgresql_where=sa.text("idempotency_key IS NOT NULL"),
    )
    op.drop_constraint("uq_task_org_idempotency", "platform_tasks", type_="unique")


def downgrade() -> None:
    """Restore the earlier uniqueness boundary if stored keys permit it."""
    op.create_unique_constraint(
        "uq_task_org_idempotency", "platform_tasks", ["organization_id", "idempotency_key"]
    )
    op.drop_index("uq_task_submitter_idempotency", table_name="platform_tasks")
