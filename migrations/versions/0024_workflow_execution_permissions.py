"""Register execution and operator permissions for Workflow management."""

from alembic import op
from sqlalchemy import text

revision = "0024_workflow_execution_permissions"
down_revision = "0023_workflow_execution_state"
branch_labels = None
depends_on = None

_PERMISSION_KEYS = (
    "workflow:execute",
    "workflow:manage_execution",
)


def upgrade() -> None:
    """Grant workflow execution and lifecycle management to organization admins."""
    for permission_key in _PERMISSION_KEYS:
        op.execute(
            text(
                """
                INSERT INTO security_permissions (id, permission_key, description)
                VALUES (gen_random_uuid(), :permission_key, :description)
                ON CONFLICT (permission_key) DO NOTHING
                """
            ).bindparams(
                permission_key=permission_key,
                description=f"Workflow execution permission: {permission_key}",
            )
        )
    op.execute(
        text(
            """
            INSERT INTO security_role_permissions (id, role_id, permission_id)
            SELECT gen_random_uuid(), role.id, permission.id
            FROM security_roles AS role
            JOIN security_permissions AS permission
              ON permission.permission_key IN ('workflow:execute', 'workflow:manage_execution')
            WHERE role.name = 'organization-admin'
              AND role.is_system = TRUE
            ON CONFLICT (role_id, permission_id) DO NOTHING
            """
        )
    )


def downgrade() -> None:
    """Remove execution permissions when no role still references them."""
    op.execute(
        text(
            """
            DELETE FROM security_role_permissions AS link
            USING security_roles AS role, security_permissions AS permission
            WHERE link.role_id = role.id
              AND link.permission_id = permission.id
              AND role.name = 'organization-admin'
              AND role.is_system = TRUE
              AND permission.permission_key IN ('workflow:execute', 'workflow:manage_execution')
            """
        )
    )
    op.execute(
        text(
            """
            DELETE FROM security_permissions AS permission
            WHERE permission.permission_key IN ('workflow:execute', 'workflow:manage_execution')
              AND NOT EXISTS (
                  SELECT 1 FROM security_role_permissions AS link
                  WHERE link.permission_id = permission.id
              )
            """
        )
    )
