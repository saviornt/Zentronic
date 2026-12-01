"""One-time password recovery token lifecycle."""

import asyncio
import base64
import hashlib
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from zentronic.infrastructure.database.models_identity import User
from zentronic.infrastructure.database.models_security import PasswordResetToken
from zentronic.infrastructure.email.outbox import PASSWORD_RESET_EVENT
from zentronic.infrastructure.events.outbox import Outbox
from zentronic.infrastructure.secrets.interfaces import SecretEncryption
from zentronic.infrastructure.security.passwords import hash_password
from zentronic.subsystems.identity.service import IdentityService


@dataclass(frozen=True, slots=True)
class PasswordResetUserProjection:
    """Safe password-reset completion identity projection.

    Attributes:
        id: Identifier of the account whose password changed.
        email: Registered email address of that account.

    """

    id: UUID
    email: str


class PasswordResetService:
    """Issue and consume digest-only, expiring password-reset credentials."""

    def __init__(
        self,
        identity: IdentityService,
        *,
        token_lifetime: timedelta = timedelta(minutes=30),
        secrets: SecretEncryption | None = None,
    ) -> None:
        """Configure token expiry, session revocation, and delivery encryption.

        Args:
            identity: Identity service used to revoke sessions on successful reset.
            token_lifetime: Validity interval of a newly issued token.
            secrets: Encryption provider required for outbox delivery.

        Raises:
            ValueError: If the token lifetime is outside five minutes to two hours.

        """

        if not timedelta(minutes=5) <= token_lifetime <= timedelta(hours=2):
            raise ValueError("Password reset lifetime must be between 5 minutes and 2 hours")
        self._identity = identity
        self._token_lifetime = token_lifetime
        self._secrets = secrets

    async def issue(self, session: AsyncSession, *, email: str) -> tuple[str, str] | None:
        """Issue one password-reset credential for an active account.

        In the caller's transaction, invalidate earlier unused tokens and store
        only the new token's digest. Keep the raw token out of logs and responses.

        Args:
            session: Active session in the caller's issuance transaction.
            email: Account address, normalized before lookup.

        Returns:
            The registered address and raw token for delivery, or None if no
            active account matches.

        """
        normalized = email.strip().casefold()
        user = await session.scalar(
            select(User).where(User.email == normalized, User.is_active.is_(True))
        )
        if user is None:
            return None
        now = datetime.now(UTC)
        await session.execute(
            update(PasswordResetToken)
            .where(
                PasswordResetToken.user_id == user.id,
                PasswordResetToken.used_at.is_(None),
            )
            .values(used_at=now)
        )
        token = secrets.token_urlsafe(32)
        digest = hashlib.sha256(token.encode("utf-8")).hexdigest()
        session.add(
            PasswordResetToken(
                user_id=user.id,
                token_digest=digest,
                expires_at=now + self._token_lifetime,
            )
        )
        await session.flush()
        return user.email, token

    async def enqueue_delivery(
        self,
        session: AsyncSession,
        *,
        recipient: str,
        raw_token: str,
        endpoint: str,
    ) -> None:
        """Encrypt and enqueue one password-reset notification.

        The raw token is never persisted in plaintext. Use the same transaction
        as issuance so rollback also discards the pending notification.

        Args:
            session: Active session in the caller's issuance transaction.
            recipient: Registered recipient address.
            raw_token: Newly issued URL-safe credential.
            endpoint: Configured reset endpoint included in the notification.

        Raises:
            RuntimeError: If delivery encryption is unavailable.

        """
        if self._secrets is None:
            raise RuntimeError("Password reset delivery encryption is unavailable")
        event_id = uuid4()
        encrypted_token = self._secrets.encrypt(
            raw_token.encode("ascii"),
            context=f"zentronic:outbox:{event_id}".encode("ascii"),
        )
        await Outbox().append(
            session,
            organization_id=None,
            event_type=PASSWORD_RESET_EVENT,
            event_id=event_id,
            payload={
                "recipient": recipient,
                "encrypted_token": base64.urlsafe_b64encode(encrypted_token).decode("ascii"),
                "endpoint": endpoint,
            },
        )

    async def consume(
        self, session: AsyncSession, *, token: str, new_password: str
    ) -> PasswordResetUserProjection | None:
        """Consume a valid token and revoke the account's existing sessions.

        Lock the token record so competing consumers cannot both succeed. The
        caller commits or rolls back consumption, password replacement, and
        session revocation together.

        Args:
            session: Active session in the caller's reset transaction.
            token: Raw reset credential returned by the user.
            new_password: Replacement password to hash.

        Returns:
            The updated account identity, or None for an invalid, expired,
            consumed, or inactive-account credential. An inactive account's matching
            token is marked used.

        Raises:
            ValueError: If the replacement password violates the supported length.

        """
        if not 32 <= len(token) <= 128:
            return None
        digest = hashlib.sha256(token.encode("utf-8")).hexdigest()
        now = datetime.now(UTC)
        record = await session.scalar(
            select(PasswordResetToken)
            .where(
                PasswordResetToken.token_digest == digest,
                PasswordResetToken.used_at.is_(None),
                PasswordResetToken.expires_at > now,
            )
            .with_for_update()
        )
        if record is None:
            return None
        user = await session.get(User, record.user_id)
        if user is None or not user.is_active:
            record.used_at = now
            return None
        password_hash = await asyncio.to_thread(hash_password, new_password)
        user.password_hash = password_hash
        record.used_at = now
        await session.execute(
            update(PasswordResetToken)
            .where(
                PasswordResetToken.user_id == user.id,
                PasswordResetToken.used_at.is_(None),
            )
            .values(used_at=now)
        )
        await self._identity.revoke_all_sessions(session, user_id=user.id)
        return PasswordResetUserProjection(id=user.id, email=user.email)
