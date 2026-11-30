"""Unit tests for safe audit metadata validation."""

from typing import cast
from unittest.mock import AsyncMock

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
