"""Enforce organization ownership and task-attempt uniqueness in the schema."""

from alembic import op

revision = "0010_foundation_integrity"
down_revision = "0009_artifact_metadata"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Add foreign keys and uniqueness constraints for authoritative records."""
    op.execute(
        """
        ALTER TABLE platform_tasks
        ADD CONSTRAINT fk_platform_tasks_organization_id
        FOREIGN KEY (organization_id) REFERENCES organizations(id)
        """
    )
    op.execute(
        """
        ALTER TABLE platform_outbox_events
        ADD CONSTRAINT fk_platform_outbox_events_organization_id
        FOREIGN KEY (organization_id) REFERENCES organizations(id)
        """
    )
    op.execute(
        """
        ALTER TABLE security_subject_grants
        ADD CONSTRAINT fk_security_subject_grants_subject_id
        FOREIGN KEY (subject_id) REFERENCES users(id) ON DELETE CASCADE
        """
    )
    op.execute(
        """
        ALTER TABLE platform_task_attempts
        ADD CONSTRAINT uq_platform_task_attempts_task_attempt
        UNIQUE (task_id, attempt_number)
        """
    )


def downgrade() -> None:
    """Remove only the added constraints."""
    op.execute(
        "ALTER TABLE platform_task_attempts DROP CONSTRAINT uq_platform_task_attempts_task_attempt"
    )
    op.execute(
        "ALTER TABLE security_subject_grants DROP CONSTRAINT fk_security_subject_grants_subject_id"
    )
    op.execute(
        """
        ALTER TABLE platform_outbox_events
        DROP CONSTRAINT fk_platform_outbox_events_organization_id
        """
    )
    op.execute(
        "ALTER TABLE platform_tasks DROP CONSTRAINT fk_platform_tasks_organization_id"
    )
