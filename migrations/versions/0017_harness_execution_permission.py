"""Add explicit harness execution permission for delegated task dispatch."""

from alembic import op

revision = "0017_harness_execution_permission"
down_revision = "0016_harness_permissions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Grant organization administrators the ability to delegate harness execution."""
    op.execute(
        """
        INSERT INTO security_permissions (id, permission_key, description)
        VALUES (
            gen_random_uuid(),
            'harness:execute',
            'Delegate execution to a registered harness'
        )
        ON CONFLICT (permission_key) DO NOTHING
        """
    )
    op.execute(
        """
        INSERT INTO security_role_permissions (id, role_id, permission_id)
        SELECT gen_random_uuid(), role.id, permission.id
        FROM security_roles AS role
        JOIN security_permissions AS permission
          ON permission.permission_key = 'harness:execute'
        WHERE role.name = 'organization-admin' AND role.is_system = TRUE
        ON CONFLICT (role_id, permission_id) DO NOTHING
        """
    )


def downgrade() -> None:
    """Remove the harness execution permission when no role references it."""
    op.execute(
        """
        DELETE FROM security_role_permissions AS link
        USING security_roles AS role, security_permissions AS permission
        WHERE link.role_id = role.id
          AND link.permission_id = permission.id
          AND role.name = 'organization-admin'
          AND permission.permission_key = 'harness:execute'
        """
    )
    op.execute(
        """
        DELETE FROM security_permissions AS permission
        WHERE permission.permission_key = 'harness:execute'
          AND NOT EXISTS (
              SELECT 1 FROM security_role_permissions AS link
              WHERE link.permission_id = permission.id
          )
        """
    )
