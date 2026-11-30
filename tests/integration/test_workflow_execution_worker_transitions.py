"""PostgreSQL coverage for worker-owned Workflow lifecycle transitions."""

import os
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from zentronic.core.config import get_settings
from zentronic.infrastructure.database.engine import create_database_engine
from zentronic.infrastructure.database.models_identity import Membership, Organization, User
from zentronic.infrastructure.database.models_security import SubjectGrant
from zentronic.infrastructure.database.models_workflows import (
    WorkflowExecutionEventRecord,
    WorkflowExecutionRecord,
    WorkflowRecord,
    WorkflowTaskExecutionRecord,
    WorkflowVersionRecord,
)
from zentronic.subsystems.audit.service import AuditService
from zentronic.subsystems.authorization.policy import AuthorizationDenied, Principal
from zentronic.subsystems.authorization.service import PersistentAuthorizationService
from zentronic.subsystems.workflows.coordinator import WorkflowExecutionCoordinator


pytestmark = pytest.mark.skipif(
    not os.environ.get("ZENTRONIC_DATABASE_URL"),
    reason="Workflow worker transition tests require PostgreSQL",
)


@pytest.mark.asyncio
async def test_worker_transitions_start_complete_and_fail_with_initiator_authority() -> None:
    """Worker lifecycle transitions are scoped to the initiating user and task outcomes."""
    engine = create_database_engine(get_settings())
    factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    try:
        async with factory() as session, session.begin():
            organization = Organization(name=f"workflow-worker-transitions-{uuid4()}")
            user = User(
                email=f"workflow-worker-{uuid4()}@example.test",
                password_hash="test-only-password-hash",
            )
            other_user = User(
                email=f"workflow-worker-other-{uuid4()}@example.test",
                password_hash="test-only-password-hash",
            )
            session.add_all([organization, user, other_user])
            await session.flush()
            session.add_all(
                [
                    Membership(organization_id=organization.id, user_id=user.id, role="member"),
                    Membership(
                        organization_id=organization.id,
                        user_id=other_user.id,
                        role="member",
                    ),
                    SubjectGrant(
                        organization_id=organization.id,
                        subject_id=user.id,
                        action="execute",
                        resource_type="workflow",
                    ),
                    SubjectGrant(
                        organization_id=organization.id,
                        subject_id=other_user.id,
                        action="execute",
                        resource_type="workflow",
                    ),
                ]
            )
            await session.flush()

            workflow = WorkflowRecord(
                organization_id=organization.id,
                name="Worker lifecycle",
                slug=f"worker-lifecycle-{uuid4().hex[:8]}",
                created_by_user_id=user.id,
            )
            session.add(workflow)
            await session.flush()
            version = WorkflowVersionRecord(
                workflow_id=workflow.id,
                version_number=1,
                definition={
                    "schema_version": "1.0",
                    "name": "Worker lifecycle",
                    "tasks": [
                        {
                            "id": "transform",
                            "type": "transform",
                            "parameters": {"assign": {"value": "input.value"}},
                        }
                    ],
                },
                definition_hash="f" * 64,
                created_by_user_id=user.id,
                published_at=datetime.now(UTC),
            )
            session.add(version)
            await session.flush()

            authorization = PersistentAuthorizationService()
            coordinator = WorkflowExecutionCoordinator(authorization, AuditService())
            principal = Principal(user.id, organization.id)
            execution = await coordinator.create_execution(
                session,
                principal,
                workflow_id=workflow.id,
                workflow_version_id=version.id,
                input_data={"value": "ok"},
            )
            await coordinator.queue_execution(
                session,
                principal,
                execution_id=execution.execution_id,
            )

            with pytest.raises(AuthorizationDenied, match="initiating user"):
                await coordinator.start_execution_from_worker(
                    session,
                    Principal(other_user.id, organization.id),
                    execution_id=execution.execution_id,
                )

            started = await coordinator.start_execution_from_worker(
                session,
                principal,
                execution_id=execution.execution_id,
            )
            assert started.status.value == "running"
            assert started.started_at is not None
            await coordinator.record_task_event(
                session,
                principal,
                execution_id=execution.execution_id,
                task_id="transform",
                event_type="task.started",
                metadata={"attempt_number": 1},
            )

            task = await session.scalar(
                select(WorkflowTaskExecutionRecord).where(
                    WorkflowTaskExecutionRecord.execution_id == execution.execution_id
                )
            )
            assert task is not None
            task.status = "succeeded"
            task.output_data = {"value": "ok"}
            assert (
                await coordinator.complete_execution_from_worker(
                    session,
                    principal,
                    execution_id=execution.execution_id,
                )
            )
            completed = await session.get(WorkflowExecutionRecord, execution.execution_id)
            assert completed is not None
            assert completed.status == "completed"
            assert completed.completed_at is not None

            event_types = list(
                (
                    await session.scalars(
                        select(WorkflowExecutionEventRecord.event_type)
                        .where(WorkflowExecutionEventRecord.execution_id == execution.execution_id)
                        .order_by(WorkflowExecutionEventRecord.sequence_number)
                    )
                ).all()
            )
            assert event_types == [
                "execution.created",
                "execution.queued",
                "execution.started",
                "task.started",
                "execution.completed",
            ]

            failed_execution = await coordinator.create_execution(
                session,
                principal,
                workflow_id=workflow.id,
                workflow_version_id=version.id,
                input_data={"value": "fail"},
            )
            await coordinator.queue_execution(
                session,
                principal,
                execution_id=failed_execution.execution_id,
            )
            await coordinator.start_execution_from_worker(
                session,
                principal,
                execution_id=failed_execution.execution_id,
            )
            failed = await coordinator.fail_execution_from_worker(
                session,
                principal,
                execution_id=failed_execution.execution_id,
                failure_code="TRANSFORM_FAILED",
            )
            assert failed.status.value == "failed"
            persisted_failure = await session.get(
                WorkflowExecutionRecord, failed_execution.execution_id
            )
            assert persisted_failure is not None
            assert persisted_failure.failure_code == "TRANSFORM_FAILED"
            assert persisted_failure.completed_at is not None
    finally:
        await engine.dispose()
