"""PostgreSQL integration coverage for MFA lifecycle and shared throttling."""

import base64
import os
import time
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
    """Independent MFA service instances share replay and recovery state in PostgreSQL."""
    engine = create_database_engine(get_settings())
    factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    encryption_key = base64.urlsafe_b64encode(os.urandom(32)).decode("ascii")
    first_worker = MFAService(LocalEncryptedSecrets(encryption_key))
    second_worker = MFAService(LocalEncryptedSecrets(encryption_key))
    user_id = None
    recovery_code = None
    future_code = None
    try:
        async with factory() as session, session.begin():
            user = User(
                email=f"mfa-{uuid4()}@example.test",
                password_hash="test-only-not-used",
            )
            session.add(user)
            await session.flush()
            user_id = user.id
            secret = await first_worker.begin_totp_enrollment(session, user_id=user.id)
            enrollment_code = totp_code(secret)
            recovery_codes = await first_worker.confirm_totp_enrollment(
                session, user_id=user.id, code=enrollment_code
            )
            recovery_code = recovery_codes[0]
            factor = await session.scalar(select(MFAFactor).where(MFAFactor.user_id == user.id))
            assert factor is not None
            assert factor.secret_ciphertext != secret.encode("ascii")
            assert await first_worker.has_confirmed_totp(session, user_id=user.id)
            assert not await first_worker.verify_totp_challenge(
                session, user_id=user.id, code=enrollment_code
            )
            next_step_timestamp = (int(time.time() // 30) + 1) * 30
            future_code = totp_code(secret, timestamp=next_step_timestamp)
            assert await first_worker.verify_totp_challenge(
                session, user_id=user.id, code=future_code
            )
            assert await first_worker.consume_recovery_code(
                session, user_id=user.id, code=recovery_code
            )

        assert user_id is not None
        assert recovery_code is not None
        assert future_code is not None
        async with factory() as session, session.begin():
            assert not await second_worker.verify_totp_challenge(
                session, user_id=user_id, code=future_code
            )
            assert not await second_worker.consume_recovery_code(
                session, user_id=user_id, code=recovery_code
            )

        async with factory() as session, session.begin():
            user = await session.get(User, user_id)
            if user is not None:
                await session.delete(user)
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
        async with factory() as session, session.begin():
            for _ in range(3):
                await first_worker.record_failure(session, identifier=identifier)

        async with factory() as session, session.begin():
            assert await second_worker.is_locked(session, identifier=identifier)
            await second_worker.clear(session, identifier=identifier)
    finally:
        await engine.dispose()
