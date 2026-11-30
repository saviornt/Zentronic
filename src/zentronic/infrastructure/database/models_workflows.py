"""Workflow-owned definition and immutable-version persistence models."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from zentronic.infrastructure.database.base import Base


class WorkflowRecord(Base):
    """Organization-owned workflow identity and mutable descriptive metadata."""

    __tablename__ = "workflow_definitions"
    __table_args__ = (
        UniqueConstraint(
            "organization_id",
            "slug",
            name="uq_workflow_definitions_organization_slug",
        ),
        CheckConstraint(
            "(created_by_user_id IS NULL) <> (created_by_service_identity_id IS NULL)",
            name="ck_workflow_definitions_single_creator",
        ),
        Index("ix_workflow_definitions_org_created", "organization_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    slug: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(String(2000), nullable=False, default="")
    created_by_user_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT")
    )
    created_by_service_identity_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey(
            "platform_service_identities.id",
            ondelete="RESTRICT",
            name="fk_workflow_definitions_creator_service",
        ),
    )
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class WorkflowVersionRecord(Base):
    """Versioned workflow definition; published rows are immutable at the database layer."""

    __tablename__ = "workflow_versions"
    __table_args__ = (
        UniqueConstraint(
            "workflow_id",
            "version_number",
            name="uq_workflow_versions_workflow_version",
        ),
        CheckConstraint("version_number > 0", name="ck_workflow_versions_positive_version"),
        CheckConstraint(
            "length(definition_hash) = 64",
            name="ck_workflow_versions_definition_hash_length",
        ),
        CheckConstraint(
            "jsonb_typeof(definition) = 'object'",
            name="ck_workflow_versions_definition_object",
        ),
        CheckConstraint(
            "(created_by_user_id IS NULL) <> (created_by_service_identity_id IS NULL)",
            name="ck_workflow_versions_single_creator",
        ),
        Index("ix_workflow_versions_workflow_created", "workflow_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    workflow_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("workflow_definitions.id", ondelete="RESTRICT"),
        nullable=False,
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    definition: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False)
    definition_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_by_user_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT")
    )
    created_by_service_identity_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey(
            "platform_service_identities.id",
            ondelete="RESTRICT",
            name="fk_workflow_versions_creator_service",
        ),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
