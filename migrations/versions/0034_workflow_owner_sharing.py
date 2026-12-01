"""Scope Workflow names and execution replay and add owner-issued shares."""

import sqlalchemy as sa
from alembic import op

revision = "0034_workflow_owner_sharing"
down_revision = "0024_workflow_exec_perms"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Preserve Workflow history while adding private execution authority."""
    actor = ["organization_id", "created_by_user_id", "created_by_service_identity_id"]
    op.create_index(
        "uq_workflow_owner_slug",
        "workflow_definitions",
        [*actor, "slug"],
        unique=True,
        postgresql_nulls_not_distinct=True,
    )
    op.drop_constraint(
        "uq_workflow_definitions_organization_slug", "workflow_definitions", type_="unique"
    )
    op.create_index(
        "uq_workflow_invoker_idempotency",
        "workflow_executions",
        [*actor, "idempotency_key"],
        unique=True,
        postgresql_nulls_not_distinct=True,
        postgresql_where=sa.text("idempotency_key IS NOT NULL"),
    )
    op.drop_constraint(
        "uq_workflow_executions_org_idempotency", "workflow_executions", type_="unique"
    )
    op.create_table(
        "workflow_execution_shares",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("workflow_id", sa.Uuid(), nullable=False),
        sa.Column("recipient_id", sa.Uuid(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["organization_id", "workflow_id"],
            ["workflow_definitions.organization_id", "workflow_definitions.id"],
            name="fk_workflow_share_tenant_workflow",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "recipient_id"],
            ["organization_memberships.organization_id", "organization_memberships.user_id"],
            name="fk_workflow_share_tenant_recipient",
            ondelete="CASCADE",
        ),
    )
    op.create_index(
        "ix_workflow_share_scope",
        "workflow_execution_shares",
        ["organization_id", "workflow_id", "recipient_id"],
    )
    op.create_index(
        "ix_workflow_share_recipient",
        "workflow_execution_shares",
        ["organization_id", "recipient_id"],
    )


def downgrade() -> None:
    """Restore old lookup semantics if doing so preserves current records."""
    if op.get_bind().scalar(sa.text("SELECT EXISTS (SELECT 1 FROM workflow_execution_shares)")):
        raise RuntimeError("Workflow shares exist; restore a matched prior snapshot to downgrade")
    op.create_unique_constraint(
        "uq_workflow_executions_org_idempotency",
        "workflow_executions",
        ["organization_id", "idempotency_key"],
    )
    op.create_unique_constraint(
        "uq_workflow_definitions_organization_slug",
        "workflow_definitions",
        ["organization_id", "slug"],
    )
    op.drop_index("uq_workflow_invoker_idempotency", table_name="workflow_executions")
    op.drop_index("uq_workflow_owner_slug", table_name="workflow_definitions")
    op.drop_table("workflow_execution_shares")
