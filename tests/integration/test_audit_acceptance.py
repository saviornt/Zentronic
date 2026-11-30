"""PostgreSQL acceptance coverage for transactional security audit records."""

import os
from uuid import uuid4

import pytest
from pydantic import SecretStr
from sqlalchemy import select

from zentronic.bootstrap.application import create_app
from zentronic.core.config import Settings
from zentronic.infrastructure.database.models_identity import AuditEvent


pytestmark = pytest.mark.skipif(
    not os.environ.get("ZENTRONIC_DATABASE_URL"),
    reason="Audit acceptance tests require PostgreSQL",
)


@pytest.mark.asyncio
async def test_audit_events_persist_and_follow_the_protected_transaction(tmp_path) -> None:
    """Committed audit events persist; rolled-back operations leave no audit record."""
    settings = Settings(
        environment="test",
        database_url=SecretStr(os.environ["ZENTRONIC_DATABASE_URL"]),
        storage_root=str(tmp_path),
        auth_throttle_key=SecretStr("test-throttle-key-with-more-than-32-bytes"),
        metrics_enabled=False,
    )
    app = create_app(settings)
    committed_id = uuid4()
    rolled_back_id = uuid4()
    principal_id = uuid4()
    organization_id = uuid4()

    async with app.router.lifespan_context(app):
        container = app.state.container
        async with container.session_factory() as session, session.begin():
            event = await container.audit.record(
                session,
                action="acceptance.permission.changed",
                outcome="success",
                organization_id=organization_id,
                principal_id=principal_id,
                request_id="acceptance-request",
                detail="role assignment updated",
            )
            committed_id = event.id

        with pytest.raises(RuntimeError, match="abort protected operation"):
            async with container.session_factory() as session, session.begin():
                event = await container.audit.record(
                    session,
                    action="acceptance.permission.changed",
                    outcome="success",
                    organization_id=organization_id,
                    principal_id=principal_id,
                    detail="must roll back with operation",
                )
                rolled_back_id = event.id
                raise RuntimeError("abort protected operation")

        async with container.session_factory() as session:
            committed = await session.get(AuditEvent, committed_id)
            rolled_back = await session.get(AuditEvent, rolled_back_id)
            assert committed is not None
            assert committed.action == "acceptance.permission.changed"
            assert committed.outcome == "success"
            assert committed.organization_id == organization_id
            assert committed.principal_id == principal_id
            assert committed.request_id == "acceptance-request"
            assert committed.detail == "role assignment updated"
            assert rolled_back is None

            events = list(
                (
                    await session.scalars(
                        select(AuditEvent).where(
                            AuditEvent.principal_id == principal_id,
                            AuditEvent.action == "acceptance.permission.changed",
                        )
                    )
                ).all()
            )
            assert len(events) == 1
