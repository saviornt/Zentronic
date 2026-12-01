"""Local identity, password verification, and opaque browser-session lifecycle."""

import asyncio
from dataclasses import dataclass
import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from zentronic.infrastructure.database.models_identity import AuthSession, Membership, User
from zentronic.infrastructure.database.models_security import MFAFactor
from zentronic.infrastructure.security.passwords import hash_password, verify_password


@dataclass(frozen=True, slots=True)
class IdentityUserProjection:
    """Safe user identity fields required by API adapters.

    Attributes:
        id: Authenticated account identifier.
        email: Registered account email.

    """

    id: UUID
    email: str


@dataclass(frozen=True, slots=True)
class SessionRecordProjection:
    """Non-bearer browser session fields required by CSRF and assurance checks.

    Attributes:
        id: Session record identifier.
        csrf_digest: Stored digest used for session-bound CSRF verification.
        mfa_verified: Recorded MFA assurance flag.

    """

    id: UUID
    csrf_digest: str | None
    mfa_verified: bool


@dataclass(frozen=True, slots=True)
class ResolvedSessionProjection:
    """Validated user and session projection without ORM persistence entities.

    Attributes:
        record: Session metadata used by authentication dependencies.
        user: Identity of the authenticated account.

    """

    record: SessionRecordProjection
    user: IdentityUserProjection


@dataclass(frozen=True, slots=True)
class AuthenticationFlags:
    """Current privileged-role and MFA enrollment requirements.

    Attributes:
        is_admin: Whether any membership has a privileged administrator role.
        has_confirmed_mfa: Whether the account has a confirmed TOTP factor.

    """

    is_admin: bool
    has_confirmed_mfa: bool


@dataclass(frozen=True, slots=True)
class SessionListingProjection:
    """Safe active-session metadata for the account session-management API.

    Attributes:
        id: Session record identifier.
        created_at: Session creation timestamp.
        last_seen_at: Most recent recorded activity, if any.
        expires_at: Absolute expiration timestamp.

    """

    id: UUID
    created_at: datetime
    last_seen_at: datetime | None
    expires_at: datetime


class IdentityService:
    """Provide local identity without coupling authentication to authorization.

    Callers own authorization and transaction boundaries. Authentication and
    session operations may update persistence and return sensitive bearer
    material that must not be logged.

    """

    def __init__(
        self,
        *,
        idle_timeout: timedelta = timedelta(minutes=30),
        absolute_timeout: timedelta = timedelta(hours=8),
    ) -> None:
        """Configure positive idle and absolute session timeouts, with idle below absolute.

        Args:
            idle_timeout: Inactivity interval used for session creation and refresh.
            absolute_timeout: Maximum lifetime of a newly issued session.

        Raises:
            ValueError: If the idle timeout is nonpositive or not less than the absolute timeout.

        """

        if idle_timeout <= timedelta(0) or absolute_timeout <= idle_timeout:
            raise ValueError("Session timeouts must be positive and idle < absolute")
        self._idle_timeout = idle_timeout
        self._absolute_timeout = absolute_timeout
        self._dummy_hash = hash_password("nonexistent-account-timing-protection")

    async def membership_id(
        self,
        session: AsyncSession,
        *,
        user_id: UUID,
        organization_id: UUID,
        lock: bool = False,
    ) -> UUID | None:
        """Resolve an organization membership through the identity owner.

        Args:
            session: Active database session.
            user_id: User whose membership is being resolved.
            organization_id: Organization that scopes the membership lookup.
            lock: Hold a key-share lock to prevent removal during the transaction.

        Returns:
            The membership identifier, or None when no membership exists.
        """
        query = select(Membership.id).where(
            Membership.user_id == user_id,
            Membership.organization_id == organization_id,
        )
        return await session.scalar(
            query.with_for_update(read=True, key_share=True) if lock else query
        )

    async def membership_belongs_to_organization(
        self,
        session: AsyncSession,
        *,
        membership_id: UUID,
        organization_id: UUID,
    ) -> bool:
        """Check membership ownership without exposing the membership ORM entity.

        Args:
            session: Active database session.
            membership_id: Membership identifier to check.
            organization_id: Organization that must own the membership.

        Returns:
            True when the membership belongs to the organization.
        """
        return (
            await session.scalar(
                select(Membership.id).where(
                    Membership.id == membership_id,
                    Membership.organization_id == organization_id,
                )
            )
            is not None
        )

    async def is_organization_admin(
        self,
        session: AsyncSession,
        *,
        user_id: UUID,
        organization_id: UUID,
    ) -> bool:
        """Check administrator role membership through the identity owner.

        Args:
            session: Active database session.
            user_id: User whose role is being checked.
            organization_id: Organization that scopes the administrator role.

        Returns:
            True when the user has an administrator or security-administrator role.
        """
        return (
            await session.scalar(
                select(Membership.id).where(
                    Membership.user_id == user_id,
                    Membership.organization_id == organization_id,
                    Membership.role.in_(("admin", "security_admin")),
                )
            )
            is not None
        )

    async def authenticate_user(
        self, session: AsyncSession, *, email: str, password: str
    ) -> IdentityUserProjection | None:
        """Return a safe identity projection after credential verification.

        Args:
            session: Active database session.
            email: Account email address supplied for authentication.
            password: Plaintext password supplied for verification.

        Returns:
            A safe identity projection, or None when credentials are invalid.
        """
        user = await self.verify_credentials(session, email=email, password=password)
        return IdentityUserProjection(id=user.id, email=user.email) if user is not None else None

    async def resolve_session_context(
        self, session: AsyncSession, *, token: str
    ) -> ResolvedSessionProjection | None:
        """Resolve a browser session without exposing ORM entities to the API layer.

        Args:
            session: Active database session.
            token: Raw opaque session bearer token.

        Returns:
            A safe user/session projection, or None when the session is invalid.
        """
        resolved = await self.resolve_session_record(session, token=token)
        if resolved is None:
            return None
        record, user = resolved
        return ResolvedSessionProjection(
            record=SessionRecordProjection(
                id=record.id,
                csrf_digest=record.csrf_digest,
                mfa_verified=record.mfa_verified,
            ),
            user=IdentityUserProjection(id=user.id, email=user.email),
        )

    async def authentication_flags(
        self, session: AsyncSession, *, user_id: UUID
    ) -> AuthenticationFlags:
        """Return the current admin and confirmed-MFA flags for a local account.

        Args:
            session: Active database session.
            user_id: Local account identifier.

        Returns:
            Current administrator and confirmed-MFA enrollment flags.
        """
        is_admin = (
            await session.scalar(
                select(Membership.id)
                .where(
                    Membership.user_id == user_id,
                    Membership.role.in_(("admin", "security_admin")),
                )
                .limit(1)
            )
            is not None
        )
        has_confirmed_mfa = (
            await session.scalar(
                select(MFAFactor.id)
                .where(
                    MFAFactor.user_id == user_id,
                    MFAFactor.factor_type == "totp",
                    MFAFactor.confirmed_at.is_not(None),
                )
                .limit(1)
            )
            is not None
        )
        return AuthenticationFlags(is_admin=is_admin, has_confirmed_mfa=has_confirmed_mfa)

    async def verify_user_password(
        self, session: AsyncSession, *, user_id: UUID, password: str
    ) -> bool:
        """Verify a current password without exposing its stored hash to API adapters.

        Args:
            session: Active database session.
            user_id: Account whose password is being verified.
            password: Plaintext password supplied for verification.

        Returns:
            True when the account is active and the password is valid.
        """
        user = await session.get(User, user_id)
        if user is None or not user.is_active:
            await asyncio.to_thread(verify_password, password, self._dummy_hash)
            return False
        return await asyncio.to_thread(verify_password, password, user.password_hash)

    async def list_active_sessions(
        self, session: AsyncSession, *, user_id: UUID
    ) -> list[SessionListingProjection]:
        """List active session metadata without returning bearer digests.

        Args:
            session: Active database session.
            user_id: Account whose active sessions are listed.

        Returns:
            Active session metadata ordered from newest to oldest.
        """
        now = datetime.now(UTC)
        records = list(
            (
                await session.scalars(
                    select(AuthSession)
                    .where(
                        AuthSession.user_id == user_id,
                        AuthSession.revoked_at.is_(None),
                        AuthSession.expires_at > now,
                        AuthSession.idle_expires_at > now,
                    )
                    .order_by(AuthSession.created_at.desc())
                )
            ).all()
        )
        return [
            SessionListingProjection(
                id=record.id,
                created_at=record.created_at,
                last_seen_at=record.last_seen_at,
                expires_at=record.expires_at,
            )
            for record in records
        ]

    async def revoke_session_by_id(
        self, session: AsyncSession, *, user_id: UUID, session_id: UUID
    ) -> bool:
        """Revoke one unrevoked session only when it belongs to the authenticated user.

        Args:
            session: Active database session.
            user_id: Authenticated account that owns the session.
            session_id: Session identifier to revoke.

        Returns:
            True when an unrevoked session was revoked; otherwise False.
        """
        result = await session.execute(
            update(AuthSession)
            .where(
                AuthSession.id == session_id,
                AuthSession.user_id == user_id,
                AuthSession.revoked_at.is_(None),
            )
            .values(revoked_at=datetime.now(UTC))
            .returning(AuthSession.id)
        )
        return result.scalar_one_or_none() is not None

    async def create_user(self, session: AsyncSession, *, email: str, password: str) -> User:
        """Create a normalized local account; the unique constraint prevents duplicates.

        Args:
            session: Active database session.
            email: Email address to normalize and register.
            password: Plaintext password to hash before persistence.

        Returns:
            The newly persisted user entity.

        Raises:
            ValueError: If the email is malformed or too long, or password length is invalid.
        """
        normalized = email.strip().casefold()
        if "@" not in normalized or len(normalized) > 320:
            raise ValueError("A valid email address is required")
        encoded = await asyncio.to_thread(hash_password, password)
        user = User(email=normalized, password_hash=encoded)
        session.add(user)
        await session.flush()
        return user

    async def verify_credentials(
        self, session: AsyncSession, *, email: str, password: str
    ) -> User | None:
        """Verify credentials with a dummy hash for unknown/inactive accounts.

        Args:
            session: Active database session.
            email: Email address supplied for authentication.
            password: Plaintext password supplied for verification.

        Returns:
            The active user when credentials are valid; otherwise None.
        """
        normalized = email.strip().casefold()
        user = await session.scalar(select(User).where(User.email == normalized))
        encoded = user.password_hash if user is not None and user.is_active else self._dummy_hash
        valid = await asyncio.to_thread(verify_password, password, encoded)
        return user if valid and user is not None and user.is_active else None

    async def create_session(
        self,
        session: AsyncSession,
        *,
        user_id: UUID,
        csrf_token: str,
        mfa_verified: bool,
    ) -> str:
        """Create an opaque session; only digests of both bearer values are persisted.

        Args:
            session: Active database session.
            user_id: Account that owns the new session.
            csrf_token: CSRF token whose digest is stored with the session.
            mfa_verified: Whether the session has satisfied the MFA requirement.

        Returns:
            The raw opaque session token. It is returned once and is not persisted.
        """
        now = datetime.now(UTC)
        raw_token = secrets.token_urlsafe(48)
        session.add(
            AuthSession(
                user_id=user_id,
                token_digest=hashlib.sha256(raw_token.encode("utf-8")).hexdigest(),
                csrf_digest=hashlib.sha256(csrf_token.encode("utf-8")).hexdigest(),
                expires_at=now + self._absolute_timeout,
                idle_expires_at=now + self._idle_timeout,
                last_seen_at=now,
                mfa_verified=mfa_verified,
            )
        )
        await session.flush()
        return raw_token

    async def resolve_session_record(
        self, session: AsyncSession, *, token: str, touch: bool = True
    ) -> tuple[AuthSession, User] | None:
        """Resolve an unrevoked session within both absolute and idle expiry.

        Args:
            session: Active database session.
            token: Raw opaque session bearer token.
            touch: Whether to update last-seen and idle-expiry timestamps.

        Returns:
            The session record and active user, or None when the session is invalid.
        """
        digest = hashlib.sha256(token.encode("utf-8")).hexdigest()
        now = datetime.now(UTC)
        record = await session.scalar(
            select(AuthSession).where(
                AuthSession.token_digest == digest,
                AuthSession.revoked_at.is_(None),
                AuthSession.expires_at > now,
                AuthSession.idle_expires_at > now,
            )
        )
        if record is None:
            return None
        user = await session.get(User, record.user_id)
        if user is None or not user.is_active:
            return None
        if touch:
            record.last_seen_at = now
            record.idle_expires_at = min(
                record.expires_at,
                now + self._idle_timeout,
            )
            await session.flush()
        return record, user

    async def resolve_session(self, session: AsyncSession, *, token: str) -> User | None:
        """Return the active user for a valid session.

        Args:
            session: Active database session.
            token: Raw opaque session bearer token.

        Returns:
            The active user, or None when the session is invalid.
        """
        resolved = await self.resolve_session_record(session, token=token)
        return resolved[1] if resolved is not None else None

    async def revoke_session(self, session: AsyncSession, *, token: str) -> bool:
        """Revoke a session by digest without persisting its raw bearer token.

        Args:
            session: Active database session.
            token: Raw opaque session bearer token to revoke.

        Returns:
            True when an unrevoked session was revoked; otherwise False.
        """
        digest = hashlib.sha256(token.encode("utf-8")).hexdigest()
        result = await session.execute(
            update(AuthSession)
            .where(
                AuthSession.token_digest == digest,
                AuthSession.revoked_at.is_(None),
            )
            .values(revoked_at=datetime.now(UTC))
            .returning(AuthSession.id)
        )
        return result.scalar_one_or_none() is not None

    async def revoke_all_sessions(self, session: AsyncSession, *, user_id: UUID) -> int:
        """Revoke every unrevoked session for a user, including sessions on other devices.

        Args:
            session: Active database session.
            user_id: Account whose unrevoked sessions are revoked.

        Returns:
            The number of sessions revoked.
        """
        result = await session.execute(
            update(AuthSession)
            .where(AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None))
            .values(revoked_at=datetime.now(UTC))
            .returning(AuthSession.id)
        )
        return len(result.scalars().all())

    async def revoke_other_sessions(
        self, session: AsyncSession, *, user_id: UUID, current_token: str
    ) -> int:
        """Revoke every unrevoked session except the session being rotated.

        Args:
            session: Active database session.
            user_id: Account whose other sessions are revoked.
            current_token: Raw bearer token identifying the session to retain.

        Returns:
            The number of other sessions revoked.
        """
        current_digest = hashlib.sha256(current_token.encode("utf-8")).hexdigest()
        result = await session.execute(
            update(AuthSession)
            .where(
                AuthSession.user_id == user_id,
                AuthSession.token_digest != current_digest,
                AuthSession.revoked_at.is_(None),
            )
            .values(revoked_at=datetime.now(UTC))
            .returning(AuthSession.id)
        )
        return len(result.scalars().all())

    async def rotate_session(
        self, session: AsyncSession, *, token: str, csrf_token: str, mfa_verified: bool
    ) -> str | None:
        """Revoke the old session and issue a replacement in the same transaction.

        Lock the current unrevoked, unexpired session. Preserve absolute expiration
        and refresh idle expiration without exceeding that deadline.

        Args:
            session: Active database session.
            token: Raw opaque bearer token for the current session.
            csrf_token: CSRF token to associate with the replacement session.
            mfa_verified: Whether the replacement session has satisfied MFA.

        Returns:
            The replacement raw bearer token, or None when the old session is invalid.
        """
        digest = hashlib.sha256(token.encode("utf-8")).hexdigest()
        record = await session.scalar(
            select(AuthSession)
            .where(
                AuthSession.token_digest == digest,
                AuthSession.revoked_at.is_(None),
                AuthSession.expires_at > datetime.now(UTC),
                AuthSession.idle_expires_at > datetime.now(UTC),
            )
            .with_for_update()
        )
        if record is None:
            return None
        now = datetime.now(UTC)
        record.revoked_at = now
        raw_token = secrets.token_urlsafe(48)
        session.add(
            AuthSession(
                user_id=record.user_id,
                token_digest=hashlib.sha256(raw_token.encode("utf-8")).hexdigest(),
                csrf_digest=hashlib.sha256(csrf_token.encode("utf-8")).hexdigest(),
                expires_at=record.expires_at,
                idle_expires_at=min(record.expires_at, now + self._idle_timeout),
                last_seen_at=now,
                mfa_verified=mfa_verified,
            )
        )
        await session.flush()
        return raw_token
