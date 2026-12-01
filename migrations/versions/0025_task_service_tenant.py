"""Constrain task service initiators to the tenant that owns the task."""

from alembic import op

revision = "0025_task_service_tenant"
down_revision = "0020_audit_integrity"
branch_labels = None
depends_on = None

_SERVICE_TENANT_KEY = "uq_platform_service_org_id"
_TENANT_REFERENCE = "fk_platform_tasks_service_identity_tenant"
_LEGACY_REFERENCE = "platform_tasks_submitted_by_service_identity_id_fkey"


def upgrade() -> None:
    """Validate existing references and enforce same-tenant service initiation."""
    op.create_unique_constraint(
        _SERVICE_TENANT_KEY, "platform_service_identities", ["organization_id", "id"]
    )
    op.create_foreign_key(
        _TENANT_REFERENCE,
        "platform_tasks",
        "platform_service_identities",
        ["organization_id", "submitted_by_service_identity_id"],
        ["organization_id", "id"],
    )
    op.drop_constraint(_LEGACY_REFERENCE, "platform_tasks", type_="foreignkey")


def downgrade() -> None:
    """Restore the original task service reference while retaining task data."""
    op.create_foreign_key(
        _LEGACY_REFERENCE,
        "platform_tasks",
        "platform_service_identities",
        ["submitted_by_service_identity_id"],
        ["id"],
    )
    op.drop_constraint(_TENANT_REFERENCE, "platform_tasks", type_="foreignkey")
    op.drop_constraint(_SERVICE_TENANT_KEY, "platform_service_identities", type_="unique")
