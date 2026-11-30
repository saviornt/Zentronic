"""PostgreSQL integration coverage for opaque browser-session lifecycle."""

import os
import hashlib
from datetime import timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from zentronic.core.config import get_settings
from zentronic.infrastructure.database.engine import create_database_engine
from zentronic.infrastructure.database.models_identity import AuthSession, User
from zentronic.subsystems.identity.service import IdentityService


pytestmark = pytest.mark.skipif(
    not os.environ.get("ZENTRONIC_DATABASE_URL"),
    reason="PostgreSQL integration tests require ZENTRONIC_DATABASE_URL",
)


@pytest.mark.asyncio
async def test_session_rotation_preserves_absolute_expiry() -> None:
    """Token rotation must not extend the original absolute session deadline."""
    engine = create_database_engine(get_settings())
    factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    identity = IdentityService(
        idle_timeout=timedelta(minutes=10),
        absolute_timeout=timedelta(hours=1),
    )
    try:
        async with factory() as session:
            transaction = await session.begin()
            user = User(
                email=f"session-test-{uuid4()}@example.test",
                password_hash="test-only-not-used",
            )
            session.add(user)
            await session.flush()
            csrf = "initial-csrf-token"
            token = await identity.create_session(
                session,
                user_id=user.id,
                csrf_token=csrf,
                mfa_verified=True,
            )
            digest = hashlib.sha256(token.encode("utf-8")).hexdigest()
            original = await session.scalar(
                select(AuthSession).where(AuthSession.token_digest == digest)
            )
            assert original is not None
            original_expiry = original.expires_at
            replacement = await identity.rotate_session(
                session,
                token=token,
                csrf_token="rotated-csrf-token",
                mfa_verified=True,
            )
            assert replacement is not None
            replacement_digest = hashlib.sha256(
                replacement.encode("utf-8")
            ).hexdigest()
            rotated = await session.scalar(
                select(AuthSession).where(
                    AuthSession.token_digest == replacement_digest
                )
            )
            assert rotated is not None
            assert rotated.expires_at == original_expiry
            assert original.revoked_at is not None
            await transaction.rollback()
    finally:
        await engine.dispose()
