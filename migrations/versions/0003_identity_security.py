"""Add persisted authorization, MFA, and shared login throttling state."""

from alembic import op

revision = "0003_identity_security"
down_revision = "0002_outbox_leases"
branch_labels = None
depends_on = None

_STATEMENTS = (
    """CREATE TABLE security_roles (
        id UUID PRIMARY KEY,
        organization_id UUID REFERENCES organizations(id) ON DELETE CASCADE,
        name VARCHAR(80) NOT NULL,
        description VARCHAR(500) NOT NULL DEFAULT '',
        is_system BOOLEAN NOT NULL DEFAULT FALSE,
        CONSTRAINT uq_security_roles_organization_id_name UNIQUE (organization_id, name)
    )""",
    """CREATE TABLE security_permissions (
        id UUID PRIMARY KEY,
        permission_key VARCHAR(160) NOT NULL UNIQUE,
        description VARCHAR(500) NOT NULL DEFAULT ''
    )""",
    """CREATE TABLE security_role_permissions (
        id UUID PRIMARY KEY,
        role_id UUID NOT NULL REFERENCES security_roles(id) ON DELETE CASCADE,
        permission_id UUID NOT NULL REFERENCES security_permissions(id) ON DELETE CASCADE,
        CONSTRAINT uq_security_role_permissions_role_id_permission_id
            UNIQUE (role_id, permission_id)
    )""",
    """CREATE TABLE security_membership_roles (
        id UUID PRIMARY KEY,
        membership_id UUID NOT NULL REFERENCES organization_memberships(id) ON DELETE CASCADE,
        role_id UUID NOT NULL REFERENCES security_roles(id) ON DELETE CASCADE,
        CONSTRAINT uq_security_membership_roles_membership_id_role_id
            UNIQUE (membership_id, role_id)
    )""",
    """CREATE TABLE security_subject_grants (
        id UUID PRIMARY KEY,
        organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
        subject_id UUID NOT NULL,
        action VARCHAR(160) NOT NULL,
        resource_type VARCHAR(120) NOT NULL,
        resource_id VARCHAR(160),
        expires_at TIMESTAMPTZ,
        revoked_at TIMESTAMPTZ
    )""",
    """CREATE INDEX ix_security_subject_grants_subject
        ON security_subject_grants (organization_id, subject_id, action)""",
    """CREATE TABLE identity_mfa_factors (
        id UUID PRIMARY KEY,
        user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        factor_type VARCHAR(32) NOT NULL DEFAULT 'totp',
        secret_ciphertext BYTEA NOT NULL,
        confirmed_at TIMESTAMPTZ,
        last_accepted_step INTEGER,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        CONSTRAINT uq_identity_mfa_factors_user_id_factor_type UNIQUE (user_id, factor_type)
    )""",
    """CREATE TABLE identity_mfa_recovery_codes (
        id UUID PRIMARY KEY,
        user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        code_digest VARCHAR(64) NOT NULL UNIQUE,
        used_at TIMESTAMPTZ,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )""",
    """CREATE INDEX ix_identity_mfa_recovery_user
        ON identity_mfa_recovery_codes (user_id, used_at)""",
    """CREATE TABLE identity_authentication_throttles (
        identifier_digest VARCHAR(64) PRIMARY KEY,
        failures INTEGER NOT NULL DEFAULT 0,
        window_started_at TIMESTAMPTZ NOT NULL,
        locked_until TIMESTAMPTZ,
        updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )""",
)


def upgrade() -> None:
    """Create the identity-security schema."""

    for statement in _STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    """Drop security tables in dependency-safe order."""

    for table in (
        "identity_authentication_throttles",
        "identity_mfa_recovery_codes",
        "identity_mfa_factors",
        "security_subject_grants",
        "security_membership_roles",
        "security_role_permissions",
        "security_permissions",
        "security_roles",
    ):
        op.drop_table(table)
