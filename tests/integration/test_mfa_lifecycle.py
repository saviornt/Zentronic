"""PostgreSQL integration coverage for MFA lifecycle and shared throttling."""

import base64
import os
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from zentronic.core.config import get_settings
from zentronic.infrastructure.database.engine import create_database_engine
from zentronic.infrastructure.database.models_identity import User
from zentronic.infrastructure.database.models_security import MFAFactor
from zentronic.infrastructure.secrets.local import LocalEncryptedSecrets
from zentronic.infrastructure.security.mfa import totp_code
from zentronic.subsystems.identity.security import (
    AuthenticationThrottleService,
    MFAService,
)


pytestmark = pytest.mark.skipif(
    not os.environ.get("ZENTRONIC_DATABASE_URL"),
    reason="PostgreSQL integration tests require ZENTRONIC_DATABASE_URL",
)


@pytest.mark.asyncio
async def test_totp_replay_recovery_and_encrypted_persistence() -> None:
    """TOTP replay is rejected and recovery codes are consumed exactly once."""
    engine = create_database_engine(get_settings())
    factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    encryption_key = base64.urlsafe_b64encode(os.urandom(32)).decode("ascii")
    mfa = MFAService(LocalEncryptedSecrets(encryption_key))
    try:
        async with factory() as session:
            transaction = await session.begin()
            user = User(
                email=f"mfa-{uuid4()}@example.test",
                password_hash="test-only-not-used",
            )
            session.add(user)
            await session.flush()
            secret = await mfa.begin_totp_enrollment(session, user_id=user.id)
            code = totp_code(secret)
            recovery_codes = await mfa.confirm_totp_enrollment(
                session, user_id=user.id, code=code
            )
            factor = await session.scalar(
                select(MFAFactor).where(MFAFactor.user_id == user.id)
            )
            assert factor is not None
            assert factor.secret_ciphertext != secret.encode("ascii")
            assert await mfa.has_confirmed_totp(session, user_id=user.id)
            assert not await mfa.verify_totp_challenge(
                session, user_id=user.id, code=code
            )
            assert await mfa.consume_recovery_code(
                session, user_id=user.id, code=recovery_codes[0]
            )
            assert not await mfa.consume_recovery_code(
                session, user_id=user.id, code=recovery_codes[0]
            )
            await transaction.rollback()
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_authentication_throttle_is_shared_across_service_instances() -> None:
    """Independent API workers observe the same PostgreSQL throttle state."""
    engine = create_database_engine(get_settings())
    factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    key = os.urandom(32)
    first_worker = AuthenticationThrottleService(
        digest_key=key, failure_limit=3, window_seconds=600, lock_seconds=600
    )
    second_worker = AuthenticationThrottleService(
        digest_key=key, failure_limit=3, window_seconds=600, lock_seconds=600
    )
    identifier = f"shared-throttle-{uuid4()}"
    try:
        async with factory() as session:
            transaction = await session.begin()
            for _ in range(3):
                await first_worker.record_failure(session, identifier=identifier)
            assert await second_worker.is_locked(session, identifier=identifier)
            await transaction.rollback()
    finally:
        await engine.dispose()
