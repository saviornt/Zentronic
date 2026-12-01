"""Unit tests for safe audit metadata validation."""

from typing import cast
from unittest.mock import AsyncMock, Mock

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from zentronic.subsystems.audit.service import AuditService


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "detail",
    (
        "password=not-a-real-password",
        "token=not-a-real-token",
        "person@example.test",
        "unstructured free-form content",
    ),
)
async def test_audit_rejects_unapproved_or_sensitive_detail(detail: str) -> None:
    """Free-form audit detail cannot accidentally persist credentials or PII."""
    mock_session = AsyncMock(spec=AsyncSession)
    session = cast(AsyncSession, mock_session)
    with pytest.raises(ValueError, match="approved non-sensitive metadata"):
        await AuditService().record(
            session,
            action="identity.test",
            outcome="failure",
            detail=detail,
        )
    mock_session.add.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("action", "outcome"),
    (
        ("", "success"),
        (" ", "success"),
        ("Identity.Login", "success"),
        ("password=secret", "success"),
        ("identity.login", "unknown"),
    ),
)
async def test_audit_rejects_invalid_action_or_outcome(action: str, outcome: str) -> None:
    """Audit taxonomy fields cannot contain free-form or unsupported values."""
    mock_session = AsyncMock(spec=AsyncSession)
    session = cast(AsyncSession, mock_session)
    with pytest.raises(ValueError, match="Invalid audit action or outcome"):
        await AuditService().record(session, action=action, outcome=outcome)
    mock_session.add.assert_not_called()


@pytest.mark.asyncio
async def test_audit_accepts_allowlisted_aggregate_metadata() -> None:
    """Approved numeric lifecycle counts can be recorded without raw identifiers."""
    mock_session = AsyncMock(spec=AsyncSession)
    result = Mock()
    result.one_or_none.return_value = None
    mock_session.execute.return_value = result
    session = cast(AsyncSession, mock_session)
    event = await AuditService().record(
        session,
        action="identity.sessions.revoked_others",
        outcome="success",
        detail="revoked_sessions=2",
    )
    assert event.detail == "revoked_sessions=2"
    mock_session.add.assert_called_once_with(event)
