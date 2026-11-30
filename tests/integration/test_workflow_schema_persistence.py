"""PostgreSQL acceptance for tenant-scoped workflow version persistence."""

import os
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import async_sessionmaker

from zentronic.core.config import get_settings
from zentronic.infrastructure.database.engine import create_database_engine
from zentronic.infrastructure.database.models_identity import Organization, User
from zentronic.infrastructure.database.models_workflows import (
    WorkflowRecord,
    WorkflowVersionRecord,
)


pytestmark = pytest.mark.skipif(
    not os.environ.get("ZENTRONIC_DATABASE_URL"),
    reason="Workflow persistence acceptance requires PostgreSQL",
)


@pytest.mark.asyncio
async def test_published_workflow_versions_are_immutable() -> None:
    """Draft versions can be edited, but publication freezes their canonical document."""
    engine = create_database_engine(get_settings())
    factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    workflow_id = uuid4()
    version_id = uuid4()
    try:
        async with factory() as session, session.begin():
            organization = Organization(name=f"workflow-org-{uuid4()}")
            user = User(
                email=f"workflow-user-{uuid4()}@example.test",
                password_hash="test-only-password-hash",
            )
            session.add_all([organization, user])
            await session.flush()

            workflow = WorkflowRecord(
                id=workflow_id,
                organization_id=organization.id,
                name="Approval workflow",
                slug=f"approval-{uuid4().hex}",
                description="Immutable version acceptance",
                created_by_user_id=user.id,
            )
            version = WorkflowVersionRecord(
                id=version_id,
                workflow_id=workflow.id,
                version_number=1,
                definition={"schema_version": "1.0", "tasks": []},
                definition_hash="a" * 64,
                created_by_user_id=user.id,
            )
            session.add_all([workflow, version])
            await session.flush()

            version.definition = {"schema_version": "1.0", "tasks": [{"id": "draft"}]}
            await session.flush()
            version.published_at = datetime.now(UTC)
            await session.flush()

        async with factory() as session:
            published = await session.get(WorkflowVersionRecord, version_id)
            assert published is not None
            published.definition = {"schema_version": "1.0", "tasks": [{"id": "mutated"}]}
            with pytest.raises(DBAPIError, match="Published workflow versions are immutable"):
                await session.flush()
            await session.rollback()

        async with factory() as session:
            published = await session.get(WorkflowVersionRecord, version_id)
            assert published is not None
            await session.delete(published)
            with pytest.raises(DBAPIError, match="Published workflow versions are immutable"):
                await session.flush()
            await session.rollback()
    finally:
        await engine.dispose()
