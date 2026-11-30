"""Create Workflow-owned definition and immutable version persistence."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0021_workflow_registry"
down_revision = "0020_audit_integrity"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Create tenant-scoped workflow identities and immutable version records."""
    op.create_table(
        "workflow_definitions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("slug", sa.String(length=160), nullable=False),
        sa.Column("description", sa.String(length=2000), server_default="", nullable=False),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_by_service_identity_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(created_by_user_id IS NULL) <> (created_by_service_identity_id IS NULL)",
            name="ck_workflow_definitions_single_creator",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name="fk_workflow_definitions_organization_id_organizations",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
            name="fk_workflow_definitions_created_by_user_id_users",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_service_identity_id"],
            ["platform_service_identities.id"],
            name=(
                "fk_workflow_definitions_created_by_service_identity_id_"
                "platform_service_identities"
            ),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_workflow_definitions"),
        sa.UniqueConstraint(
            "organization_id", "slug", name="uq_workflow_definitions_organization_slug"
        ),
    )
    op.create_index(
        "ix_workflow_definitions_org_created",
        "workflow_definitions",
        ["organization_id", "created_at"],
    )

    op.create_table(
        "workflow_versions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("workflow_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("definition", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("definition_hash", sa.String(length=64), nullable=False),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_by_service_identity_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("version_number > 0", name="ck_workflow_versions_positive_version"),
        sa.CheckConstraint(
            "length(definition_hash) = 64",
            name="ck_workflow_versions_definition_hash_length",
        ),
        sa.CheckConstraint(
            "jsonb_typeof(definition) = 'object'",
            name="ck_workflow_versions_definition_object",
        ),
        sa.CheckConstraint(
            "(created_by_user_id IS NULL) <> (created_by_service_identity_id IS NULL)",
            name="ck_workflow_versions_single_creator",
        ),
        sa.ForeignKeyConstraint(
            ["workflow_id"],
            ["workflow_definitions.id"],
            name="fk_workflow_versions_workflow_id_workflow_definitions",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
            name="fk_workflow_versions_created_by_user_id_users",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_service_identity_id"],
            ["platform_service_identities.id"],
            name=(
                "fk_workflow_versions_created_by_service_identity_id_"
                "platform_service_identities"
            ),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_workflow_versions"),
        sa.UniqueConstraint(
            "workflow_id", "version_number", name="uq_workflow_versions_workflow_version"
        ),
    )
    op.create_index(
        "ix_workflow_versions_workflow_created",
        "workflow_versions",
        ["workflow_id", "created_at"],
    )
    op.execute(
        """
        CREATE FUNCTION reject_published_workflow_version_mutation()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
            IF OLD.published_at IS NOT NULL THEN
                RAISE EXCEPTION 'Published workflow versions are immutable'
                    USING ERRCODE = '55000';
            END IF;
            IF TG_OP = 'DELETE' THEN
                RETURN OLD;
            END IF;
            RETURN NEW;
        END;
        $$
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_workflow_versions_immutable
        BEFORE UPDATE OR DELETE ON workflow_versions
        FOR EACH ROW EXECUTE FUNCTION reject_published_workflow_version_mutation()
        """
    )


def downgrade() -> None:
    """Remove Workflow registry persistence and its immutability guard."""
    op.execute("DROP TRIGGER trg_workflow_versions_immutable ON workflow_versions")
    op.execute("DROP FUNCTION reject_published_workflow_version_mutation()")
    op.drop_index("ix_workflow_versions_workflow_created", table_name="workflow_versions")
    op.drop_table("workflow_versions")
    op.drop_index("ix_workflow_definitions_org_created", table_name="workflow_definitions")
    op.drop_table("workflow_definitions")
