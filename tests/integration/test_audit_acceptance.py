"""PostgreSQL acceptance for transactional audit persistence."""

import os
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from zentronic.core.config import get_settings
from zentronic.infrastructure.database.engine import create_database_engine
from zentronic.infrastructure.database.models_identity import AuditEvent, Organization, User
from zentronic.subsystems.audit.service import AuditService


pytestmark = pytest.mark.skipif(
    not os.environ.get("ZENTRONIC_DATABASE_URL"),
    reason="Audit acceptance tests require PostgreSQL",
)


@pytest.mark.asyncio
async def test_audit_events_commit_and_rollback_with_the_protected_transaction() -> None:
    """Audit records persist with committed work and disappear with rolled-back work."""
    engine = create_database_engine(get_settings())
    factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    audit = AuditService()
    committed_action = f"acceptance.audit.{uuid4().hex}"
    rolled_back_action = f"acceptance.rollback.{uuid4().hex}"

    try:
        async with factory() as session, session.begin():
            organization = Organization(name=f"audit-acceptance-{uuid4()}")
            user = User(
                email=f"audit-acceptance-{uuid4()}@example.test",
                password_hash="test-only-not-used",
            )
            session.add_all((organization, user))
            await session.flush()
            await audit.record(
                session,
                action=committed_action,
                outcome="success",
                organization_id=organization.id,
                principal_id=user.id,
                detail="non-sensitive acceptance event",
            )

        with pytest.raises(RuntimeError, match="rollback"):
            async with factory() as session, session.begin():
                await audit.record(
                    session,
                    action=rolled_back_action,
                    outcome="failure",
                    detail="this event must not commit",
                )
                raise RuntimeError("rollback")

        async with factory() as session:
            committed = await session.scalar(
                select(AuditEvent).where(AuditEvent.action == committed_action)
            )
            rolled_back = await session.scalar(
                select(AuditEvent.id).where(AuditEvent.action == rolled_back_action)
            )
            assert committed is not None
            assert committed.outcome == "success"
            assert committed.detail == "non-sensitive acceptance event"
            assert rolled_back is None
    finally:
        await engine.dispose()
