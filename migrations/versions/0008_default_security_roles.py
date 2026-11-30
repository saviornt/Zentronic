"""Seed a least-surprise organization administrator role for existing organizations."""

from alembic import op
from sqlalchemy import text

revision = "0008_default_security_roles"
down_revision = "0007_platform_secrets"
branch_labels = None
depends_on = None

_PERMISSION_KEYS = [
    "secret:create",
    "secret:read",
    "secret:update",
    "secret:delete",
    "artifact:create",
    "artifact:read",
    "artifact:update",
    "artifact:delete",
    "task:submit",
    "task:read",
    "task:cancel",
    "outbox:read",
]


def upgrade() -> None:
    """Seed organization-admin permissions and assign the role to existing admins."""
    for permission_key in _PERMISSION_KEYS:
        statement = text(
            """
            INSERT INTO security_permissions (id, permission_key, description)
            VALUES (gen_random_uuid(), :permission_key, :description)
            ON CONFLICT (permission_key) DO NOTHING
            """
        ).bindparams(
            permission_key=permission_key,
            description=f"Default organization administrator permission: {permission_key}",
        )
        op.execute(statement)
    op.execute(
        """
        INSERT INTO security_roles
            (id, organization_id, name, description, is_system)
        SELECT gen_random_uuid(), id, 'organization-admin',
               'Default organization administrator role', TRUE
        FROM organizations
        ON CONFLICT (organization_id, name) DO NOTHING
        """
    )
    op.execute(
        """
        INSERT INTO security_role_permissions (id, role_id, permission_id)
        SELECT gen_random_uuid(), role.id, permission.id
        FROM security_roles AS role
        JOIN security_permissions AS permission
          ON permission.permission_key IN (
              'secret:create', 'secret:read', 'secret:update', 'secret:delete',
              'artifact:create', 'artifact:read', 'artifact:update', 'artifact:delete',
              'task:submit', 'task:read', 'task:cancel', 'outbox:read'
          )
        WHERE role.name = 'organization-admin'
          AND role.is_system = TRUE
        ON CONFLICT (role_id, permission_id) DO NOTHING
        """
    )
    op.execute(
        """
        INSERT INTO security_membership_roles (id, membership_id, role_id)
        SELECT gen_random_uuid(), membership.id, role.id
        FROM organization_memberships AS membership
        JOIN security_roles AS role
          ON role.organization_id = membership.organization_id
         AND role.name = 'organization-admin'
        WHERE membership.role IN ('admin', 'security_admin')
        ON CONFLICT (membership_id, role_id) DO NOTHING
        """
    )


def downgrade() -> None:
    """Remove only the seeded role and permissions no other role uses."""
    op.execute(
        """
        DELETE FROM security_roles
        WHERE name = 'organization-admin' AND is_system = TRUE
        """
    )
    op.execute(
        """
        DELETE FROM security_permissions AS permission
        WHERE permission.permission_key IN (
            'secret:create', 'secret:read', 'secret:update', 'secret:delete',
            'artifact:create', 'artifact:read', 'artifact:update', 'artifact:delete',
            'task:submit', 'task:read', 'task:cancel', 'outbox:read',
            'service_identity:create', 'service_identity:read',
            'service_identity:rotate', 'service_identity:revoke',
            'harness:create', 'harness:read', 'harness:revoke'
        )
          AND NOT EXISTS (
              SELECT 1 FROM security_role_permissions AS link
              WHERE link.permission_id = permission.id
          )
        """
    )
