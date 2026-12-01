"""PostgreSQL integration coverage for idempotent task submission and cancellation."""

import os
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import async_sessionmaker

from zentronic.core.config import get_settings
from zentronic.infrastructure.database.engine import create_database_engine
from zentronic.infrastructure.database.models_identity import Membership, Organization, User
from zentronic.infrastructure.database.models_security import (
    HarnessIdentity,
    ServiceIdentity,
    SubjectGrant,
)
from zentronic.infrastructure.tasks.postgres import PostgresTaskQueue
from zentronic.subsystems.audit.service import AuditService
from zentronic.subsystems.authorization.policy import Principal
from zentronic.subsystems.authorization.service import PersistentAuthorizationService
from zentronic.subsystems.tasks.service import TaskSubmissionService


pytestmark = pytest.mark.skipif(
    not os.environ.get("ZENTRONIC_DATABASE_URL"),
    reason="PostgreSQL integration tests require ZENTRONIC_DATABASE_URL",
)


@pytest.mark.asyncio
async def test_task_submission_is_idempotent_and_conflicts_are_rejected() -> None:
    """Retries with the same key reuse one task and mismatched requests fail closed."""
    engine = create_database_engine(get_settings())
    factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    try:
        async with factory() as session:
            transaction = await session.begin()
            organization = Organization(name=f"task-test-{uuid4()}")
            session.add(organization)
            await session.flush()
            queue = PostgresTaskQueue()
            first = await queue.submit(
                session,
                organization_id=organization.id,
                task_type="test.echo",
                payload={"message": "hello"},
                idempotency_key="retry-key",
            )
            replay = await queue.submit(
                session,
                organization_id=organization.id,
                task_type="test.echo",
                payload={"message": "hello"},
                idempotency_key="retry-key",
            )
            assert replay.id == first.id
            with pytest.raises(ValueError):
                await queue.submit(
                    session,
                    organization_id=organization.id,
                    task_type="test.other",
                    payload={"message": "hello"},
                    idempotency_key="retry-key",
                )
            await transaction.rollback()
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_pending_and_leased_tasks_support_cooperative_cancellation() -> None:
    """Pending work cancels immediately; leased work records cancellation intent."""
    engine = create_database_engine(get_settings())
    factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    try:
        async with factory() as session:
            transaction = await session.begin()
            organization = Organization(name=f"task-cancel-test-{uuid4()}")
            session.add(organization)
            await session.flush()
            queue = PostgresTaskQueue()
            pending = await queue.submit(
                session,
                organization_id=organization.id,
                task_type="test.pending",
                payload={},
            )
            assert (
                await queue.request_cancel(
                    session, task_id=pending.id, organization_id=organization.id
                )
                == "cancelled"
            )
            leased = await queue.submit(
                session,
                organization_id=organization.id,
                task_type="test.leased",
                payload={},
            )
            claimed = await queue.claim(
                session,
                worker_id="test-worker",
                lease_seconds=30,
                organization_id=organization.id,
            )
            assert claimed is not None and claimed.id == leased.id
            assert (
                await queue.request_cancel(
                    session, task_id=leased.id, organization_id=organization.id
                )
                == "requested"
            )
            assert await queue.cancellation_requested(
                session, task_id=leased.id, worker_id="test-worker"
            )
            assert await queue.fail(
                session,
                task_id=leased.id,
                worker_id="test-worker",
                error_code="TASK_CANCELLED",
            )
            assert claimed.status == "cancelled"
            await transaction.rollback()
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_platform_worker_never_claims_or_recovers_harness_tasks() -> None:
    """Harness work remains owned by its isolated runtime, not the platform worker."""
    engine = create_database_engine(get_settings())
    factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    try:
        async with factory() as session, session.begin():
            organization = Organization(name=f"task-boundary-{uuid4()}")
            user = User(
                email=f"task-boundary-{uuid4()}@example.test",
                password_hash="test-only-not-used",
            )
            session.add_all([organization, user])
            await session.flush()
            harness = HarnessIdentity(
                organization_id=organization.id,
                name=f"harness-{uuid4()}",
                adapter_type="external",
                created_by=user.id,
            )
            session.add(harness)
            await session.flush()

            queue = PostgresTaskQueue()
            harness_task = await queue.submit(
                session,
                organization_id=organization.id,
                task_type="test.harness",
                payload={},
                execution_target=f"harness:{harness.id}",
                delegated_scopes=["harness:execute"],
            )
            platform_task = await queue.submit(
                session,
                organization_id=organization.id,
                task_type="test.platform",
                payload={},
            )

            claimed = await queue.claim(
                session,
                worker_id="platform-worker",
                organization_id=organization.id,
            )
            assert claimed is not None
            assert claimed.id == platform_task.id
            assert harness_task.status == "pending"

            harness_task.status = "leased"
            harness_task.worker_id = "isolated-harness-worker"
            harness_task.lease_expires_at = datetime.now(UTC) - timedelta(seconds=1)
            await session.flush()

            assert await queue.recover_expired(session) == 0
            assert harness_task.status == "leased"
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_task_service_initiator_must_belong_to_task_tenant() -> None:
    """The queue accepts local and absent service initiators and preserves tenant ownership."""
    engine = create_database_engine(get_settings())
    factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    try:
        async with factory() as session:
            transaction = await session.begin()
            owner = User(email=f"task-service-{uuid4()}@example.test", password_hash="test-fixture")
            organization = Organization(name=f"task-service-{uuid4()}")
            other_organization = Organization(name=f"task-service-other-{uuid4()}")
            session.add_all((owner, organization, other_organization))
            await session.flush()
            identity = ServiceIdentity(
                organization_id=organization.id,
                name="queue-test",
                created_by=owner.id,
            )
            session.add(identity)
            await session.flush()

            queue = PostgresTaskQueue()
            task = await queue.submit(
                session,
                organization_id=organization.id,
                task_type="test.echo",
                payload={},
                submitted_by_service_identity_id=identity.id,
            )
            assert task.submitted_by_service_identity_id == identity.id

            with pytest.raises(IntegrityError, match="fk_platform_tasks_service_identity_tenant"):
                async with session.begin_nested():
                    await queue.submit(
                        session,
                        organization_id=other_organization.id,
                        task_type="test.echo",
                        payload={},
                        submitted_by_service_identity_id=identity.id,
                    )

            internal_task = await queue.submit(
                session,
                organization_id=other_organization.id,
                task_type="test.echo",
                payload={},
            )
            assert internal_task.submitted_by_service_identity_id is None
            await transaction.rollback()
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_task_owner_isolates_state_cancellation_and_idempotency() -> None:
    """Accounts with the same category permissions cannot see or replay peer tasks."""
    engine = create_database_engine(get_settings())
    factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    try:
        async with factory() as session:
            transaction = await session.begin()
            tenant = Organization(name=f"private-tasks-{uuid4()}")
            owner = User(email=f"{uuid4()}@example.test", password_hash="fixture")
            peer = User(email=f"{uuid4()}@example.test", password_hash="fixture")
            session.add_all((tenant, owner, peer))
            await session.flush()
            for actor in (owner, peer):
                session.add(Membership(organization_id=tenant.id, user_id=actor.id, role="member"))
                session.add_all(
                    SubjectGrant(
                        organization_id=tenant.id,
                        subject_id=actor.id,
                        action=action,
                        resource_type="task",
                    )
                    for action in ("submit", "read", "cancel")
                )
            await session.flush()
            service = TaskSubmissionService(
                PostgresTaskQueue(), PersistentAuthorizationService(), AuditService()
            )
            first = Principal(owner.id, tenant.id)
            second = Principal(peer.id, tenant.id)
            request = {
                "task_type": "test.private",
                "payload": {},
                "idempotency_key": "shared-text-key",
            }
            original = await service.submit_for_human(session, first, **request)
            replay = await service.submit_for_human(session, first, **request)
            duplicate_text = await service.submit_for_human(session, second, **request)
            assert replay.task_id == original.task_id
            assert duplicate_text.task_id != original.task_id
            assert await service.get_for_human(session, second, task_id=original.task_id) is None
            assert await service.cancel_for_human(session, second, task_id=original.task_id) is None
            assert await service.get_for_human(session, first, task_id=original.task_id) is not None
            assert (
                await service.cancel_for_human(session, first, task_id=original.task_id)
                == "cancelled"
            )
            await transaction.rollback()
    finally:
        await engine.dispose()
