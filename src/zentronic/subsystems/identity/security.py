"""Database-backed authentication throttling and encrypted TOTP lifecycle."""

import hashlib
import hmac
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import case, delete, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from zentronic.infrastructure.database.models_identity import User
from zentronic.infrastructure.database.models_security import (
    AuthenticationThrottle,
    MFAFactor,
    MFARecoveryCode,
)
from zentronic.infrastructure.secrets.interfaces import SecretEncryption
from zentronic.infrastructure.security.mfa import (
    generate_recovery_codes,
    new_totp_secret,
    recovery_code_digest,
    verify_totp,
)


class AuthenticationThrottleService:
    """Enforce shared per-identifier limits using PostgreSQL as the authority."""

    def __init__(
        self,
        *,
        digest_key: bytes,
        failure_limit: int = 8,
        window_seconds: int = 900,
        lock_seconds: int = 900,
    ) -> None:
        """Configure digest-keyed throttling with failure, window, and lock limits."""

        if len(digest_key) < 32:
            raise ValueError("Throttle digest key must contain at least 32 bytes")
        if not 3 <= failure_limit <= 20:
            raise ValueError("failure_limit must be between 3 and 20")
        if not 60 <= window_seconds <= 86400 or not 60 <= lock_seconds <= 86400:
            raise ValueError("Throttle windows must be between one minute and one day")
        self._key = digest_key
        self._failure_limit = failure_limit
        self._window = timedelta(seconds=window_seconds)
        self._lock = timedelta(seconds=lock_seconds)

    def _digest(self, identifier: str) -> str:
        normalized = identifier.strip().casefold().encode("utf-8")
        return hmac.new(self._key, normalized, hashlib.sha256).hexdigest()

    async def is_locked(self, session: AsyncSession, *, identifier: str) -> bool:
        """Return whether this identifier is currently locked."""
        digest = self._digest(identifier)
        now = datetime.now(UTC)
        locked_until = await session.scalar(
            select(AuthenticationThrottle.locked_until).where(
                AuthenticationThrottle.identifier_digest == digest
            )
        )
        return locked_until is not None and locked_until > now

    async def record_failure(self, session: AsyncSession, *, identifier: str) -> bool:
        """Atomically record a failure and return whether the account is now locked."""
        digest = self._digest(identifier)
        now = datetime.now(UTC)
        reset = AuthenticationThrottle.window_started_at < now - self._window
        next_failures = case(
            (reset, 1),
            else_=AuthenticationThrottle.failures + 1,
        )
        statement = (
            pg_insert(AuthenticationThrottle)
            .values(
                identifier_digest=digest,
                failures=1,
                window_started_at=now,
                locked_until=None,
                updated_at=now,
            )
            .on_conflict_do_update(
                index_elements=[AuthenticationThrottle.identifier_digest],
                set_={
                    "failures": next_failures,
                    "window_started_at": case(
                        (reset, now),
                        else_=AuthenticationThrottle.window_started_at,
                    ),
                    "locked_until": case(
                        (next_failures >= self._failure_limit, now + self._lock),
                        else_=AuthenticationThrottle.locked_until,
                    ),
                    "updated_at": now,
                },
            )
            .returning(AuthenticationThrottle.locked_until)
        )
        locked_until = await session.scalar(statement)
        return locked_until is not None and locked_until > now

    async def clear(self, session: AsyncSession, *, identifier: str) -> None:
        """Clear failure state after successful authentication."""
        await session.execute(
            delete(AuthenticationThrottle).where(
                AuthenticationThrottle.identifier_digest == self._digest(identifier)
            )
        )


class MFAService:
    """Manage encrypted TOTP factors and one-time recovery credentials."""

    def __init__(self, secrets: SecretEncryption) -> None:
        """Use the supplied encryption provider to protect persistent MFA factors."""

        self._secrets = secrets

    @staticmethod
    def _context(user_id: UUID) -> bytes:
        return f"zentronic:mfa:totp:{user_id}".encode("ascii")

    async def begin_totp_enrollment(self, session: AsyncSession, *, user_id: UUID) -> str:
        """Create a pending encrypted factor and return its secret once to the caller."""
        user = await session.scalar(select(User.id).where(User.id == user_id).with_for_update())
        if user is None:
            raise ValueError("User not found")
        existing = await session.scalar(
            select(MFAFactor)
            .where(MFAFactor.user_id == user_id, MFAFactor.factor_type == "totp")
            .with_for_update()
        )
        if existing is not None and existing.confirmed_at is not None:
            raise ValueError("A confirmed TOTP factor already exists")
        if existing is not None:
            await session.delete(existing)
            await session.flush()
        secret = new_totp_secret()
        session.add(
            MFAFactor(
                user_id=user_id,
                factor_type="totp",
                secret_ciphertext=self._secrets.encrypt(
                    secret.encode("ascii"), context=self._context(user_id)
                ),
            )
        )
        await session.flush()
        return secret

    async def confirm_totp_enrollment(
        self, session: AsyncSession, *, user_id: UUID, code: str
    ) -> tuple[str, ...]:
        """Confirm possession and replace recovery codes; codes are returned only once."""
        factor = await session.scalar(
            select(MFAFactor)
            .where(
                MFAFactor.user_id == user_id,
                MFAFactor.factor_type == "totp",
                MFAFactor.confirmed_at.is_(None),
            )
            .with_for_update()
        )
        if factor is None:
            raise ValueError("No pending TOTP enrollment exists")
        secret = self._secrets.decrypt(
            factor.secret_ciphertext, context=self._context(user_id)
        ).decode("ascii")
        accepted_step = verify_totp(secret, code)
        if accepted_step is None:
            raise ValueError("Invalid authentication code")
        factor.confirmed_at = datetime.now(UTC)
        factor.last_accepted_step = accepted_step
        await session.execute(delete(MFARecoveryCode).where(MFARecoveryCode.user_id == user_id))
        codes = generate_recovery_codes()
        session.add_all(
            MFARecoveryCode(user_id=user_id, code_digest=recovery_code_digest(code))
            for code in codes
        )
        await session.flush()
        return codes

    async def verify_totp_challenge(
        self, session: AsyncSession, *, user_id: UUID, code: str
    ) -> bool:
        """Verify and consume a TOTP time step under a row lock to prevent replay."""
        factor = await session.scalar(
            select(MFAFactor)
            .where(
                MFAFactor.user_id == user_id,
                MFAFactor.factor_type == "totp",
                MFAFactor.confirmed_at.is_not(None),
            )
            .with_for_update()
        )
        if factor is None:
            return False
        secret = self._secrets.decrypt(
            factor.secret_ciphertext, context=self._context(user_id)
        ).decode("ascii")
        accepted_step = verify_totp(secret, code)
        if accepted_step is None:
            return False
        if factor.last_accepted_step is not None and accepted_step <= factor.last_accepted_step:
            return False
        factor.last_accepted_step = accepted_step
        await session.flush()
        return True

    async def consume_recovery_code(
        self, session: AsyncSession, *, user_id: UUID, code: str
    ) -> bool:
        """Atomically consume a matching unused recovery code exactly once."""
        digest = recovery_code_digest(code)
        result = await session.execute(
            update(MFARecoveryCode)
            .where(
                MFARecoveryCode.user_id == user_id,
                MFARecoveryCode.code_digest == digest,
                MFARecoveryCode.used_at.is_(None),
            )
            .values(used_at=datetime.now(UTC))
            .returning(MFARecoveryCode.id)
        )
        return result.scalar_one_or_none() is not None

    async def disable_totp(self, session: AsyncSession, *, user_id: UUID, code: str) -> bool:
        """Disable TOTP only after a fresh, non-replayed code is verified."""
        if not await self.verify_totp_challenge(session, user_id=user_id, code=code):
            return False
        await session.execute(
            delete(MFAFactor).where(
                MFAFactor.user_id == user_id,
                MFAFactor.factor_type == "totp",
            )
        )
        await session.execute(delete(MFARecoveryCode).where(MFARecoveryCode.user_id == user_id))
        await session.flush()
        return True

    async def rotate_encryption_batch(
        self,
        session: AsyncSession,
        *,
        after_id: UUID | None = None,
        limit: int = 100,
    ) -> tuple[int, UUID | None]:
        """Re-encrypt a bounded batch of TOTP factors with the active key."""
        if not 1 <= limit <= 1000:
            raise ValueError("Rotation batch size must be between 1 and 1000")
        query = select(MFAFactor)
        if after_id is not None:
            query = query.where(MFAFactor.id > after_id)
        factors = list(
            (
                await session.scalars(
                    query.order_by(MFAFactor.id).with_for_update(skip_locked=True).limit(limit)
                )
            ).all()
        )
        rotated = 0
        for factor in factors:
            if (
                self._secrets.ciphertext_key_id(factor.secret_ciphertext)
                == self._secrets.active_key_id
            ):
                continue
            factor.secret_ciphertext = self._secrets.reencrypt(
                factor.secret_ciphertext,
                context=self._context(factor.user_id),
            )
            rotated += 1
        return rotated, (factors[-1].id if factors else None)

    async def has_confirmed_totp(self, session: AsyncSession, *, user_id: UUID) -> bool:
        """Check whether a user has an active confirmed TOTP factor."""
        factor_id = await session.scalar(
            select(MFAFactor.id).where(
                MFAFactor.user_id == user_id,
                MFAFactor.factor_type == "totp",
                MFAFactor.confirmed_at.is_not(None),
            )
        )
        return factor_id is not None

    async def verify_recovery_code(
        self, session: AsyncSession, *, user_id: UUID, code: str
    ) -> bool:
        """Compatibility wrapper that delegates to atomic one-time consumption."""
        return await self.consume_recovery_code(session, user_id=user_id, code=code)
