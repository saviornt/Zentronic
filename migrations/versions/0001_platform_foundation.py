"""Create initial platform identity, audit, task, and outbox schema."""

from alembic import op

revision = "0001_platform_foundation"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Create foundational tables; no schema is created during app startup."""

    op.execute("""
        CREATE TABLE organizations (
            id UUID PRIMARY KEY,
            name VARCHAR(160) NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE TABLE users (
            id UUID PRIMARY KEY,
            email VARCHAR(320) NOT NULL UNIQUE,
            password_hash VARCHAR(512) NOT NULL,
            is_active BOOLEAN NOT NULL DEFAULT TRUE,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE TABLE organization_memberships (
            id UUID PRIMARY KEY,
            organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            role VARCHAR(32) NOT NULL DEFAULT 'member',
            CONSTRAINT uq_membership_org_user UNIQUE (organization_id, user_id)
        );
        CREATE TABLE authentication_sessions (
            id UUID PRIMARY KEY,
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            token_digest VARCHAR(64) NOT NULL UNIQUE,
            expires_at TIMESTAMPTZ NOT NULL,
            revoked_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE TABLE security_audit_events (
            id UUID PRIMARY KEY,
            organization_id UUID,
            principal_id UUID,
            action VARCHAR(160) NOT NULL,
            outcome VARCHAR(24) NOT NULL,
            request_id VARCHAR(64),
            detail TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE INDEX ix_security_audit_org_created
            ON security_audit_events (organization_id, created_at);
        CREATE TABLE platform_tasks (
            id UUID PRIMARY KEY,
            organization_id UUID NOT NULL,
            task_type VARCHAR(160) NOT NULL,
            payload JSONB NOT NULL,
            status VARCHAR(24) NOT NULL DEFAULT 'pending',
            idempotency_key VARCHAR(255),
            attempts INTEGER NOT NULL DEFAULT 0,
            max_attempts INTEGER NOT NULL DEFAULT 5,
            available_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            worker_id VARCHAR(128),
            lease_expires_at TIMESTAMPTZ,
            last_error TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_task_org_idempotency UNIQUE (organization_id, idempotency_key)
        );
        CREATE INDEX ix_platform_tasks_claim
            ON platform_tasks (status, available_at);
        CREATE INDEX ix_platform_tasks_lease
            ON platform_tasks (status, lease_expires_at);
        CREATE TABLE platform_task_attempts (
            id UUID PRIMARY KEY,
            task_id UUID NOT NULL REFERENCES platform_tasks(id) ON DELETE CASCADE,
            worker_id VARCHAR(128) NOT NULL,
            attempt_number INTEGER NOT NULL,
            status VARCHAR(24) NOT NULL,
            error TEXT,
            started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            finished_at TIMESTAMPTZ
        );
        CREATE TABLE platform_outbox_events (
            id UUID PRIMARY KEY,
            organization_id UUID NOT NULL,
            event_type VARCHAR(160) NOT NULL,
            payload JSONB NOT NULL,
            correlation_id VARCHAR(128),
            status VARCHAR(24) NOT NULL DEFAULT 'pending',
            attempts INTEGER NOT NULL DEFAULT 0,
            available_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            delivered_at TIMESTAMPTZ,
            last_error TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE INDEX ix_platform_outbox_pending
            ON platform_outbox_events (status, available_at);
    """)


def downgrade() -> None:
    """Remove only the foundation tables in dependency-safe order."""

    op.execute("""
        DROP TABLE IF EXISTS platform_outbox_events;
        DROP TABLE IF EXISTS platform_task_attempts;
        DROP TABLE IF EXISTS platform_tasks;
        DROP TABLE IF EXISTS security_audit_events;
        DROP TABLE IF EXISTS authentication_sessions;
        DROP TABLE IF EXISTS organization_memberships;
        DROP TABLE IF EXISTS users;
        DROP TABLE IF EXISTS organizations;
    """)
