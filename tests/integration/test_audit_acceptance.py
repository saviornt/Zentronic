"""PostgreSQL acceptance for transactional audit persistence."""

import os
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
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
                detail="rotated_records=1",
            )

        with pytest.raises(RuntimeError, match="rollback"):
            async with factory() as session, session.begin():
                await audit.record(
                    session,
                    action=rolled_back_action,
                    outcome="failure",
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
            assert committed.detail == "rotated_records=1"
            assert committed.previous_hash == "0" * 64
            assert len(committed.event_hash) == 64
            assert rolled_back is None
            assert await audit.verify_integrity(session) is True
    finally:
        await engine.dispose()


@pytest.mark.asyncio
@pytest.mark.parametrize("operation", ("update", "delete"))
async def test_audit_events_reject_mutation_and_preserve_chain(operation: str) -> None:
    """Database triggers prevent ordinary update/delete paths from rewriting history."""
    from sqlalchemy import delete, update
    from sqlalchemy.exc import SQLAlchemyError

    engine = create_database_engine(get_settings())
    factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    audit = AuditService()
    action = f"acceptance.immutable.{uuid4().hex}"
    try:
        async with factory() as session, session.begin():
            event = await audit.record(session, action=action, outcome="success")
            event_id = event.id

        with pytest.raises(SQLAlchemyError, match="append-only"):
            async with factory() as session, session.begin():
                statement = (
                    update(AuditEvent)
                    .where(AuditEvent.id == event_id)
                    .values(detail="rotated_records=9")
                    if operation == "update"
                    else delete(AuditEvent).where(AuditEvent.id == event_id)
                )
                await session.execute(statement)

        async with factory() as session:
            persisted = await session.get(AuditEvent, event_id)
            assert persisted is not None
            assert persisted.action == action
            assert await audit.verify_integrity(session) is True
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_audit_persistence_failure_rolls_back_protected_work(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A failed audit write aborts the business transaction rather than failing open."""
    engine = create_database_engine(get_settings())
    factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    organization_name = f"audit-failure-{uuid4()}"
    try:
        with pytest.raises(SQLAlchemyError, match="audit store unavailable"):
            async with factory() as session, session.begin():
                organization = Organization(name=organization_name)
                session.add(organization)
                await session.flush()
                monkeypatch.setattr(
                    session,
                    "flush",
                    AsyncMock(side_effect=SQLAlchemyError("audit store unavailable")),
                )
                await AuditService().record(
                    session,
                    action="acceptance.audit.failure",
                    outcome="success",
                )

        async with factory() as session:
            persisted = await session.scalar(
                select(Organization.id).where(Organization.name == organization_name)
            )
            assert persisted is None
    finally:
        await engine.dispose()
