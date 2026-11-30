"""Unit tests for safe audit metadata validation."""

from unittest.mock import AsyncMock
from typing import cast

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
    session = cast(AsyncSession, AsyncMock(spec=AsyncSession))
    with pytest.raises(ValueError, match="approved non-sensitive metadata"):
        await AuditService().record(
            session,
            action="identity.test",
            outcome="failure",
            detail=detail,
        )
    session.add.assert_not_called()
