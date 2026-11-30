"""Register organization permissions for Workflow definition management."""

from alembic import op
from sqlalchemy import text

revision = "0022_workflow_permissions"
down_revision = "0021_workflow_registry"
branch_labels = None
depends_on = None

_PERMISSION_KEYS = (
    "workflow:create",
    "workflow:read",
    "workflow:update",
    "workflow:publish",
)


def upgrade() -> None:
    """Register Workflow permissions and grant them to existing organization admins."""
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
                description=f"Workflow registry permission: {permission_key}",
            )
        )
    op.execute(
        text(
            """
            INSERT INTO security_role_permissions (id, role_id, permission_id)
            SELECT gen_random_uuid(), role.id, permission.id
            FROM security_roles AS role
            JOIN security_permissions AS permission
              ON permission.permission_key IN (
                  'workflow:create', 'workflow:read', 'workflow:update', 'workflow:publish'
              )
            WHERE role.name = 'organization-admin'
              AND role.is_system = TRUE
            ON CONFLICT (role_id, permission_id) DO NOTHING
            """
        )
    )


def downgrade() -> None:
    """Remove Workflow permissions only when no remaining role references them."""
    op.execute(
        text(
            """
            DELETE FROM security_role_permissions AS link
            USING security_roles AS role, security_permissions AS permission
            WHERE link.role_id = role.id
              AND link.permission_id = permission.id
              AND role.name = 'organization-admin'
              AND role.is_system = TRUE
              AND permission.permission_key IN (
                  'workflow:create', 'workflow:read', 'workflow:update', 'workflow:publish'
              )
            """
        )
    )
    op.execute(
        text(
            """
            DELETE FROM security_permissions AS permission
            WHERE permission.permission_key IN (
                'workflow:create', 'workflow:read', 'workflow:update', 'workflow:publish'
            )
              AND NOT EXISTS (
                  SELECT 1 FROM security_role_permissions AS link
                  WHERE link.permission_id = permission.id
              )
            """
        )
    )
