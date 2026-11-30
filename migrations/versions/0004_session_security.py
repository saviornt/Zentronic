"""Add idle expiry, CSRF binding, and MFA assurance to sessions."""

from alembic import op

revision = "0004_session_security"
down_revision = "0003_identity_security"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Add session controls without invalidating existing sessions unexpectedly."""
    op.execute("ALTER TABLE authentication_sessions ADD COLUMN idle_expires_at TIMESTAMPTZ")
    op.execute("ALTER TABLE authentication_sessions ADD COLUMN last_seen_at TIMESTAMPTZ")
    op.execute("ALTER TABLE authentication_sessions ADD COLUMN csrf_digest VARCHAR(64)")
    op.execute(
        "ALTER TABLE authentication_sessions ADD COLUMN mfa_verified BOOLEAN NOT NULL DEFAULT FALSE"
    )
    op.execute(
        """
        UPDATE authentication_sessions
        SET idle_expires_at = expires_at
        WHERE idle_expires_at IS NULL
        """
    )


def downgrade() -> None:
    """Remove the added session controls."""
    op.execute("ALTER TABLE authentication_sessions DROP COLUMN mfa_verified")
    op.execute("ALTER TABLE authentication_sessions DROP COLUMN csrf_digest")
    op.execute("ALTER TABLE authentication_sessions DROP COLUMN last_seen_at")
    op.execute("ALTER TABLE authentication_sessions DROP COLUMN idle_expires_at")
