"""Add single-use password-reset token persistence."""

from alembic import op

revision = "0005_password_reset_tokens"
down_revision = "0004_session_security"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Create digest-only, expiring password reset token storage."""
    op.execute(
        """
        CREATE TABLE identity_password_reset_tokens (
            id UUID PRIMARY KEY,
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            token_digest VARCHAR(64) NOT NULL UNIQUE,
            expires_at TIMESTAMPTZ NOT NULL,
            used_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )
    op.execute(
        """
        CREATE INDEX ix_identity_password_reset_user_expiry
        ON identity_password_reset_tokens (user_id, expires_at)
        """
    )


def downgrade() -> None:
    """Remove password reset tokens."""
    op.drop_index(
        "ix_identity_password_reset_user_expiry",
        table_name="identity_password_reset_tokens",
    )
    op.drop_table("identity_password_reset_tokens")
