"""Grant harness registration permissions to existing organization administrators."""

from alembic import op
from sqlalchemy import text

revision = "0016_harness_permissions"
down_revision = "0015_harness_identity"
branch_labels = None
depends_on = None

_PERMISSION_KEYS = ["harness:create", "harness:read", "harness:revoke"]


def upgrade() -> None:
    """Add harness registration permissions and link them to default admin roles."""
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
                description=f"Harness registration permission: {permission_key}",
            )
        )
    op.execute(
        """
        INSERT INTO security_role_permissions (id, role_id, permission_id)
        SELECT gen_random_uuid(), role.id, permission.id
        FROM security_roles AS role
        JOIN security_permissions AS permission
          ON permission.permission_key IN ('harness:create', 'harness:read', 'harness:revoke')
        WHERE role.name = 'organization-admin' AND role.is_system = TRUE
        ON CONFLICT (role_id, permission_id) DO NOTHING
        """
    )


def downgrade() -> None:
    """Remove harness permissions when no other role uses them."""
    op.execute(
        """
        DELETE FROM security_role_permissions AS link
        USING security_roles AS role, security_permissions AS permission
        WHERE link.role_id = role.id
          AND link.permission_id = permission.id
          AND role.name = 'organization-admin'
          AND permission.permission_key IN ('harness:create', 'harness:read', 'harness:revoke')
        """
    )
    op.execute(
        """
        DELETE FROM security_permissions AS permission
        WHERE permission.permission_key IN ('harness:create', 'harness:read', 'harness:revoke')
          AND NOT EXISTS (
              SELECT 1 FROM security_role_permissions AS link
              WHERE link.permission_id = permission.id
          )
        """
    )
