"""Local account authentication, session, CSRF, and TOTP API routes."""

import hashlib
import hmac
import secrets
from collections.abc import AsyncIterator
from urllib.parse import quote
from uuid import UUID
from typing import cast

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field, SecretStr
from sqlalchemy.ext.asyncio import AsyncSession

from zentronic.bootstrap.container import ApplicationContainer
from zentronic.subsystems.identity.service import ResolvedSessionProjection

router = APIRouter(prefix="/auth", tags=["authentication"])


class LoginRequest(BaseModel):
    """Local password and optional second-factor credentials."""

    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=1024)
    totp_code: str | None = Field(default=None, min_length=6, max_length=6)
    recovery_code: str | None = Field(default=None, min_length=8, max_length=64)


class MFAConfirmRequest(BaseModel):
    """TOTP code used to confirm a pending enrollment."""

    code: str = Field(min_length=6, max_length=6)


class PasswordResetRequest(BaseModel):
    """Request an account recovery message without disclosing account existence."""

    email: str = Field(min_length=3, max_length=320)


class ServiceTokenRequest(BaseModel):
    """Confidential service client credential exchange request."""

    client_id: str = Field(min_length=8, max_length=80)
    client_secret: SecretStr = Field(min_length=32, max_length=128)


class PasswordResetCompleteRequest(BaseModel):
    """Consume a one-time password reset token."""

    token: str = Field(min_length=32, max_length=128)
    new_password: str = Field(min_length=12, max_length=1024)


class MFADisableRequest(BaseModel):
    """Fresh credentials required to disable TOTP."""

    password: str = Field(min_length=12, max_length=1024)
    code: str = Field(min_length=6, max_length=6)


SessionContext = ResolvedSessionProjection


async def get_database_session(request: Request) -> AsyncIterator[AsyncSession]:
    """Yield one database session for the request.

    Close the session when the dependency exits; callers own transaction boundaries.

    Args:
        request: Incoming HTTP request containing cookies, headers and client context.

    Yields:
        An asynchronous session for the request.

    """
    container: ApplicationContainer = request.app.state.container
    async with container.session_factory() as session:
        yield session


def get_container(request: Request) -> ApplicationContainer:
    """Return the lifespan-owned dependency container.

    Require the container to have completed initialization.

    Args:
        request: Incoming HTTP request containing cookies, headers and client context.

    Returns:
        Ready application dependency container.

    Raises:
        HTTPException: 503 if the container is absent or not ready.

    """
    container = getattr(request.app.state, "container", None)
    if container is None or not container.ready:
        raise HTTPException(status_code=503, detail="Service unavailable")
    return cast(ApplicationContainer, container)


async def resolve_session(
    request: Request,
    session: AsyncSession,
    *,
    allow_mfa_setup: bool = False,
) -> SessionContext:
    """Resolve cookie session and enforce MFA assurance by default.

    Resolve the opaque cookie and commit session touch only after assurance checks. The
    setup exception applies only to administrators without a confirmed factor.

    Args:
        request: Incoming HTTP request containing cookies, headers and client context.
        session: Request-scoped database session.
        allow_mfa_setup: Whether to allow the restricted administrator enrollment session.

    Returns:
        Validated user and session projection.

    Raises:
        HTTPException: 401 for missing or invalid session, 403 for insufficient assurance,
            or 503 for unavailable application.

    """
    container = get_container(request)
    token = request.cookies.get(container.settings.session_cookie_name)
    if not token:
        raise HTTPException(status_code=401, detail="Authentication required")
    async with session.begin():
        resolved = await container.identity.resolve_session_context(session, token=token)
        if resolved is not None:
            flags = await container.identity.authentication_flags(session, user_id=resolved.user.id)
            if flags.has_confirmed_mfa and not resolved.record.mfa_verified:
                raise HTTPException(status_code=403, detail="Additional authentication required")
            if flags.is_admin and not flags.has_confirmed_mfa and not allow_mfa_setup:
                raise HTTPException(status_code=403, detail="Administrator MFA enrollment required")
            if not resolved.record.mfa_verified and not (
                flags.is_admin and not flags.has_confirmed_mfa and allow_mfa_setup
            ):
                raise HTTPException(status_code=403, detail="Additional authentication required")
    if resolved is None:
        raise HTTPException(status_code=401, detail="Authentication required")
    return resolved


def require_csrf(request: Request, context: SessionContext) -> None:
    """Enforce a session-bound double-submit token on cookie-authenticated mutations.

    Compare the header and cookie and verify their digest against the session record.

    Args:
        request: Incoming HTTP request containing cookies, headers and client context.
        context: Resolved session projection containing the stored CSRF digest.

    Raises:
        HTTPException: 403 if the session-bound double-submit proof does not match.

    """
    presented = request.headers.get("x-csrf-token", "")
    cookie = request.cookies.get("zentronic_csrf", "")
    if (
        not presented
        or not cookie
        or not hmac.compare_digest(presented, cookie)
        or context.record.csrf_digest is None
        or not hmac.compare_digest(
            hashlib.sha256(presented.encode("utf-8")).hexdigest(),
            context.record.csrf_digest,
        )
    ):
        raise HTTPException(status_code=403, detail="CSRF validation failed")


def set_session_cookies(
    response: Response,
    container: ApplicationContainer,
    *,
    session_token: str,
    csrf_token: str,
) -> None:
    """Set the opaque HttpOnly session cookie and readable CSRF cookie.

    Use configured security, SameSite and lifetime settings with the API path. Never log
    either bearer value.

    Args:
        response: Response whose cookies or status are updated.
        container: Ready application container providing cookie settings.
        session_token: Raw opaque session token; keep confidential.
        csrf_token: Raw session-bound CSRF token.

    """
    settings = container.settings
    response.set_cookie(
        settings.session_cookie_name,
        session_token,
        max_age=settings.session_absolute_timeout_seconds,
        path="/api/v1",
        secure=settings.session_cookie_secure,
        httponly=True,
        samesite=settings.session_cookie_samesite,
    )
    response.set_cookie(
        "zentronic_csrf",
        csrf_token,
        max_age=settings.session_absolute_timeout_seconds,
        path="/api/v1",
        secure=settings.session_cookie_secure,
        httponly=False,
        samesite=settings.session_cookie_samesite,
    )


def clear_session_cookies(response: Response, container: ApplicationContainer) -> None:
    """Clear both browser cookies using the same scope as issuance.

    Expire the session and CSRF cookies at their original API path.

    Args:
        response: Response whose cookies or status are updated.
        container: Ready application container providing cookie settings.

    """
    response.delete_cookie(
        container.settings.session_cookie_name,
        path="/api/v1",
        secure=container.settings.session_cookie_secure,
        httponly=True,
        samesite=container.settings.session_cookie_samesite,
    )
    response.delete_cookie(
        "zentronic_csrf",
        path="/api/v1",
        secure=container.settings.session_cookie_secure,
        httponly=False,
        samesite=container.settings.session_cookie_samesite,
    )


@router.post("/login")
async def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_database_session),
) -> dict[str, object]:
    """Authenticate a local account and issue an opaque, digest-only session.

    Throttle by normalized email and client IP. Verify a second factor when enrolled;
    administrators without one receive a restricted setup session. Commit credential checks,
    counters and audit before setting cookies.

    Args:
        payload: Validated request body; protect any credentials from logging.
        request: Incoming HTTP request containing cookies, headers and client context.
        response: Response whose cookies or status are updated.
        session: Request-scoped database session.

    Returns:
        Authentication success and whether MFA setup is required.

    Raises:
        HTTPException: 401 for invalid credentials, 429 for throttling, 503 for unavailable
            authentication, or 500 if session creation fails.

    """
    container = get_container(request)
    identifier = payload.email.strip().casefold()
    failure_status: int | None = None
    ip_identifier = f"ip:{request.client.host}" if request.client is not None else "ip:unknown"
    session_token: str | None = None
    csrf_token: str | None = None
    mfa_setup_required = False

    async with session.begin():
        if await container.throttle.is_locked(
            session, identifier=f"email:{identifier}"
        ) or await container.throttle.is_locked(session, identifier=ip_identifier):
            failure_status = status.HTTP_429_TOO_MANY_REQUESTS
        else:
            user = await container.identity.authenticate_user(
                session, email=identifier, password=payload.password
            )
            if user is None:
                locked = await container.throttle.record_failure(
                    session, identifier=f"email:{identifier}"
                )
                ip_locked = await container.throttle.record_failure(
                    session, identifier=ip_identifier
                )
                locked = locked or ip_locked
                await container.audit.record(
                    session,
                    action="identity.login",
                    outcome="failure",
                    request_id=getattr(request.state, "request_id", None),
                )
                failure_status = (
                    status.HTTP_429_TOO_MANY_REQUESTS if locked else status.HTTP_401_UNAUTHORIZED
                )
            else:
                flags = await container.identity.authentication_flags(session, user_id=user.id)
                has_mfa = flags.has_confirmed_mfa
                mfa_valid = not has_mfa
                if has_mfa and container.mfa is not None:
                    if payload.totp_code:
                        mfa_valid = await container.mfa.verify_totp_challenge(
                            session, user_id=user.id, code=payload.totp_code
                        )
                    elif payload.recovery_code:
                        mfa_valid = await container.mfa.consume_recovery_code(
                            session, user_id=user.id, code=payload.recovery_code
                        )
                if has_mfa and (container.mfa is None or not mfa_valid):
                    locked = await container.throttle.record_failure(
                        session, identifier=f"email:{identifier}"
                    )
                    ip_locked = await container.throttle.record_failure(
                        session, identifier=ip_identifier
                    )
                    locked = locked or ip_locked
                    await container.audit.record(
                        session,
                        action="identity.mfa_challenge",
                        outcome="failure",
                        principal_id=user.id,
                        request_id=getattr(request.state, "request_id", None),
                    )
                    failure_status = (
                        status.HTTP_429_TOO_MANY_REQUESTS
                        if locked
                        else status.HTTP_401_UNAUTHORIZED
                    )
                else:
                    is_admin = flags.is_admin
                    mfa_setup_required = is_admin and not has_mfa
                    if mfa_setup_required and container.mfa is None:
                        failure_status = status.HTTP_503_SERVICE_UNAVAILABLE
                    else:
                        await container.throttle.clear(session, identifier=f"email:{identifier}")
                        await container.throttle.clear(session, identifier=ip_identifier)
                        csrf_token = secrets.token_urlsafe(32)
                        session_token = await container.identity.create_session(
                            session,
                            user_id=user.id,
                            csrf_token=csrf_token,
                            mfa_verified=not mfa_setup_required,
                        )
                        await container.audit.record(
                            session,
                            action="identity.login",
                            outcome="success",
                            principal_id=user.id,
                            request_id=getattr(request.state, "request_id", None),
                        )

    if failure_status is not None:
        if failure_status == status.HTTP_429_TOO_MANY_REQUESTS:
            raise HTTPException(
                status_code=failure_status,
                detail="Authentication temporarily unavailable",
            )
        if failure_status == status.HTTP_503_SERVICE_UNAVAILABLE:
            raise HTTPException(
                status_code=failure_status, detail="Authentication service unavailable"
            )
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")
    if session_token is None or csrf_token is None:
        raise HTTPException(status_code=500, detail="Session creation failed")
    set_session_cookies(response, container, session_token=session_token, csrf_token=csrf_token)
    return {"authenticated": True, "mfa_setup_required": mfa_setup_required}


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_database_session),
) -> Response:
    """Revoke the current session after CSRF validation.

    Allow the restricted MFA setup session, require CSRF, commit revocation and audit, then
    clear both cookies.

    Args:
        request: Incoming HTTP request containing cookies, headers and client context.
        response: Response whose cookies or status are updated.
        session: Request-scoped database session.

    Returns:
        HTTP 204 response with expired cookies.

    Raises:
        HTTPException: 401, 403 or 503 for invalid session, assurance or CSRF failure, or
            unavailable application.

    """
    container = get_container(request)
    context = await resolve_session(request, session, allow_mfa_setup=True)
    require_csrf(request, context)
    token = request.cookies.get(container.settings.session_cookie_name, "")
    async with session.begin():
        await container.identity.revoke_session(session, token=token)
        await container.audit.record(
            session,
            action="identity.logout",
            outcome="success",
            principal_id=context.user.id,
            request_id=getattr(request.state, "request_id", None),
        )
    clear_session_cookies(response, container)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.get("/me")
async def current_identity(
    request: Request,
    session: AsyncSession = Depends(get_database_session),
) -> dict[str, str]:
    """Return the authenticated principal without exposing session credentials.

    Require a fully assured browser session.

    Args:
        request: Incoming HTTP request containing cookies, headers and client context.
        session: Request-scoped database session.

    Returns:
        User identifier and registered email.

    Raises:
        HTTPException: 401, 403 or 503 for invalid session, insufficient assurance or
            unavailable application.

    """
    context = await resolve_session(request, session)
    return {"user_id": str(context.user.id), "email": context.user.email}


@router.post("/mfa/totp/enroll")
async def begin_totp_enrollment(
    request: Request,
    session: AsyncSession = Depends(get_database_session),
) -> dict[str, str]:
    """Begin TOTP enrollment; the secret is returned once over the authenticated channel.

    Allow restricted setup sessions and require CSRF. Commit pending encrypted enrollment
    and audit before returning the seed.

    Args:
        request: Incoming HTTP request containing cookies, headers and client context.
        session: Request-scoped database session.

    Returns:
        Plaintext seed and authenticator URI; neither belongs in logs.

    Raises:
        HTTPException: 401, 403, 409 or 503 for authentication, assurance or CSRF failure,
            enrollment conflict or unavailable MFA.

    """
    container = get_container(request)
    context = await resolve_session(request, session, allow_mfa_setup=True)
    require_csrf(request, context)
    if container.mfa is None:
        raise HTTPException(status_code=503, detail="MFA encryption is not configured")
    enrollment_conflict = False
    secret = ""
    async with session.begin():
        try:
            secret = await container.mfa.begin_totp_enrollment(session, user_id=context.user.id)
        except ValueError:
            enrollment_conflict = True
        if not enrollment_conflict:
            await container.audit.record(
                session,
                action="identity.mfa.enrollment_started",
                outcome="success",
                principal_id=context.user.id,
                request_id=getattr(request.state, "request_id", None),
            )
    if enrollment_conflict:
        raise HTTPException(status_code=409, detail="A TOTP factor is already enabled")
    label = quote(context.user.email, safe="")
    issuer = quote("Zentronic", safe="")
    uri = (
        f"otpauth://totp/{issuer}:{label}?secret={secret}&issuer={issuer}"
        "&algorithm=SHA1&digits=6&period=30"
    )
    return {"secret": secret, "otpauth_uri": uri}


@router.post("/mfa/totp/confirm")
async def confirm_totp_enrollment(
    payload: MFAConfirmRequest,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_database_session),
) -> dict[str, object]:
    """Confirm TOTP, issue recovery codes once, and rotate into an MFA-assured session.

    Require CSRF, enforce account and IP throttles, then commit confirmation, other-session
    revocation and rotation together. Commit failure counters and audit before reporting
    invalid codes.

    Args:
        payload: Validated request body; protect any credentials from logging.
        request: Incoming HTTP request containing cookies, headers and client context.
        response: Response whose cookies or status are updated.
        session: Request-scoped database session.

    Returns:
        Enabled flag and one-time plaintext recovery codes; replacement cookies are set
        separately.

    Raises:
        HTTPException: 400, 401, 403, 429 or 503 for invalid code, authentication, assurance
            or CSRF failure, throttling or unavailable MFA.

    """
    container = get_container(request)
    context = await resolve_session(request, session, allow_mfa_setup=True)
    require_csrf(request, context)
    if container.mfa is None:
        raise HTTPException(status_code=503, detail="MFA encryption is not configured")
    user_identifier = f"mfa-enrollment:{context.user.id}"
    ip_identifier = (
        f"mfa-enrollment-ip:{request.client.host}"
        if request.client
        else "mfa-enrollment-ip:unknown"
    )
    old_token = request.cookies.get(container.settings.session_cookie_name, "")
    new_csrf = secrets.token_urlsafe(32)
    enrollment_invalid = False
    replacement: str | None = None
    recovery_codes: tuple[str, ...] = ()
    async with session.begin():
        if await container.throttle.is_locked(
            session, identifier=user_identifier
        ) or await container.throttle.is_locked(session, identifier=ip_identifier):
            raise HTTPException(status_code=429, detail="MFA enrollment is temporarily unavailable")
        try:
            recovery_codes = await container.mfa.confirm_totp_enrollment(
                session, user_id=context.user.id, code=payload.code
            )
        except ValueError:
            enrollment_invalid = True
            await container.throttle.record_failure(session, identifier=user_identifier)
            await container.throttle.record_failure(session, identifier=ip_identifier)
            await container.audit.record(
                session,
                action="identity.mfa.enrollment",
                outcome="failure",
                principal_id=context.user.id,
                request_id=getattr(request.state, "request_id", None),
            )
        if not enrollment_invalid:
            await container.throttle.clear(session, identifier=user_identifier)
            await container.throttle.clear(session, identifier=ip_identifier)
            await container.identity.revoke_other_sessions(
                session, user_id=context.user.id, current_token=old_token
            )
            replacement = await container.identity.rotate_session(
                session,
                token=old_token,
                csrf_token=new_csrf,
                mfa_verified=True,
            )
        if not enrollment_invalid and replacement is None:
            raise HTTPException(status_code=401, detail="Authentication required")
        if not enrollment_invalid:
            await container.audit.record(
                session,
                action="identity.mfa.enrollment",
                outcome="success",
                principal_id=context.user.id,
                request_id=getattr(request.state, "request_id", None),
            )
    if enrollment_invalid:
        raise HTTPException(status_code=400, detail="Invalid enrollment code")
    if replacement is None:
        raise HTTPException(status_code=401, detail="Authentication required")
    set_session_cookies(response, container, session_token=replacement, csrf_token=new_csrf)
    return {"enabled": True, "recovery_codes": list(recovery_codes)}


@router.post("/mfa/totp/disable")
async def disable_totp(
    payload: MFADisableRequest,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_database_session),
) -> dict[str, bool]:
    """Disable TOTP after password and fresh-factor verification for non-admin users.

    Require CSRF, current password and fresh TOTP; deny administrators. Commit successful
    factor removal, session revocation and audit, then clear cookies.

    Args:
        payload: Validated request body; protect any credentials from logging.
        request: Incoming HTTP request containing cookies, headers and client context.
        response: Response whose cookies or status are updated.
        session: Request-scoped database session.

    Returns:
        Enabled flag set to False.

    Raises:
        HTTPException: 400, 401, 403, 429 or 503 for invalid factor, credentials, policy or
            CSRF failure, throttling or unavailable MFA.

    """
    container = get_container(request)
    context = await resolve_session(request, session)
    require_csrf(request, context)
    async with session.begin():
        flags = await container.identity.authentication_flags(session, user_id=context.user.id)
        is_admin = flags.is_admin
    if is_admin:
        async with session.begin():
            await container.audit.record(
                session,
                action="identity.mfa.disabled",
                outcome="denied",
                principal_id=context.user.id,
                request_id=getattr(request.state, "request_id", None),
            )
        raise HTTPException(
            status_code=403,
            detail="Administrator MFA cannot be disabled without an alternate factor",
        )
    if container.mfa is None:
        raise HTTPException(status_code=503, detail="MFA encryption is not configured")
    throttle_identifier = f"mfa-disable:{context.user.id}"
    ip_identifier = (
        f"mfa-disable-ip:{request.client.host}" if request.client else "mfa-disable-ip:unknown"
    )
    async with session.begin():
        if await container.throttle.is_locked(
            session, identifier=throttle_identifier
        ) or await container.throttle.is_locked(session, identifier=ip_identifier):
            raise HTTPException(status_code=429, detail="MFA management is temporarily unavailable")
    async with session.begin():
        password_valid = await container.identity.verify_user_password(
            session, user_id=context.user.id, password=payload.password
        )
    if not password_valid:
        async with session.begin():
            await container.throttle.record_failure(session, identifier=throttle_identifier)
            await container.throttle.record_failure(session, identifier=ip_identifier)
            await container.audit.record(
                session,
                action="identity.mfa.disabled",
                outcome="failure",
                principal_id=context.user.id,
                request_id=getattr(request.state, "request_id", None),
            )
        raise HTTPException(status_code=401, detail="Invalid credentials")
    disable_failed = False
    async with session.begin():
        disabled = await container.mfa.disable_totp(
            session, user_id=context.user.id, code=payload.code
        )
        if not disabled:
            disable_failed = True
            await container.throttle.record_failure(session, identifier=throttle_identifier)
            await container.throttle.record_failure(session, identifier=ip_identifier)
            await container.audit.record(
                session,
                action="identity.mfa.disabled",
                outcome="failure",
                principal_id=context.user.id,
                request_id=getattr(request.state, "request_id", None),
            )
        else:
            await container.throttle.clear(session, identifier=throttle_identifier)
            await container.throttle.clear(session, identifier=ip_identifier)
            await container.identity.revoke_all_sessions(session, user_id=context.user.id)
            await container.audit.record(
                session,
                action="identity.mfa.disabled",
                outcome="success",
                principal_id=context.user.id,
                request_id=getattr(request.state, "request_id", None),
            )
    if disable_failed:
        raise HTTPException(status_code=400, detail="Invalid authentication code")
    clear_session_cookies(response, container)
    return {"enabled": False}


@router.get("/sessions")
async def list_sessions(
    request: Request,
    session: AsyncSession = Depends(get_database_session),
) -> list[dict[str, object]]:
    """List the current user's active sessions without exposing bearer material.

    Permit restricted MFA setup sessions and list only the authenticated account's unexpired
    sessions.

    Args:
        request: Incoming HTTP request containing cookies, headers and client context.
        session: Request-scoped database session.

    Returns:
        Session metadata and a flag identifying the current session.

    Raises:
        HTTPException: 401, 403 or 503 for invalid session, assurance failure or unavailable
            application.

    """
    context = await resolve_session(request, session, allow_mfa_setup=True)
    async with session.begin():
        records = await get_container(request).identity.list_active_sessions(
            session, user_id=context.user.id
        )
    return [
        {
            "session_id": str(record.id),
            "created_at": record.created_at.isoformat(),
            "last_seen_at": (record.last_seen_at.isoformat() if record.last_seen_at else None),
            "expires_at": record.expires_at.isoformat(),
            "current": record.id == context.record.id,
        }
        for record in records
    ]


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_session_by_id(
    session_id: UUID,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_database_session),
) -> Response:
    """Revoke one of the caller's sessions, clearing cookies when revoking itself.

    Permit restricted setup sessions, require CSRF and commit revocation and audit.

    Args:
        session_id: Identifier of the caller-owned session to revoke.
        request: Incoming HTTP request containing cookies, headers and client context.
        response: Response whose cookies or status are updated.
        session: Request-scoped database session.

    Returns:
        HTTP 204 response, clearing cookies if the revoked session is current.

    Raises:
        HTTPException: 401, 403, 404 or 503 for authentication, assurance or CSRF failure,
            missing session or unavailable application.

    """
    container = get_container(request)
    context = await resolve_session(request, session, allow_mfa_setup=True)
    require_csrf(request, context)
    async with session.begin():
        revoked = await container.identity.revoke_session_by_id(
            session, user_id=context.user.id, session_id=session_id
        )
        if not revoked:
            raise HTTPException(status_code=404, detail="Session not found")
        await container.audit.record(
            session,
            action="identity.session.revoked",
            outcome="success",
            principal_id=context.user.id,
            request_id=getattr(request.state, "request_id", None),
        )
    if session_id == context.record.id:
        clear_session_cookies(response, container)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.post("/sessions/revoke-others")
async def revoke_other_sessions(
    request: Request,
    session: AsyncSession = Depends(get_database_session),
) -> dict[str, int]:
    """Revoke all sessions except the currently authenticated session.

    Permit restricted setup sessions and require CSRF. Commit revocation of all other
    unrevoked sessions and audit.

    Args:
        request: Incoming HTTP request containing cookies, headers and client context.
        session: Request-scoped database session.

    Returns:
        Number of other sessions revoked.

    Raises:
        HTTPException: 401, 403 or 503 for authentication, assurance or CSRF failure or
            unavailable application.

    """
    container = get_container(request)
    context = await resolve_session(request, session, allow_mfa_setup=True)
    require_csrf(request, context)
    token = request.cookies.get(container.settings.session_cookie_name, "")
    async with session.begin():
        revoked = await container.identity.revoke_other_sessions(
            session, user_id=context.user.id, current_token=token
        )
        await container.audit.record(
            session,
            action="identity.sessions.revoked_others",
            outcome="success",
            principal_id=context.user.id,
            request_id=getattr(request.state, "request_id", None),
            detail=f"revoked_sessions={revoked}",
        )
    return {"revoked": revoked}


@router.post("/session/rotate")
async def rotate_current_session(
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_database_session),
) -> dict[str, bool]:
    """Rotate the current opaque token and CSRF secret without changing assurance.

    Require full assurance and CSRF. Commit rotation and audit before replacing cookies.
    Preserve the original absolute expiry.

    Args:
        request: Incoming HTTP request containing cookies, headers and client context.
        response: Response whose cookies or status are updated.
        session: Request-scoped database session.

    Returns:
        Rotation success flag.

    Raises:
        HTTPException: 401, 403 or 503 for invalid session, assurance or CSRF failure or
            unavailable application.

    """
    container = get_container(request)
    context = await resolve_session(request, session)
    require_csrf(request, context)
    old_token = request.cookies.get(container.settings.session_cookie_name, "")
    csrf_token = secrets.token_urlsafe(32)
    async with session.begin():
        replacement = await container.identity.rotate_session(
            session,
            token=old_token,
            csrf_token=csrf_token,
            mfa_verified=context.record.mfa_verified,
        )
        if replacement is None:
            raise HTTPException(status_code=401, detail="Authentication required")
        await container.audit.record(
            session,
            action="identity.session.rotated",
            outcome="success",
            principal_id=context.user.id,
            request_id=getattr(request.state, "request_id", None),
        )
    set_session_cookies(response, container, session_token=replacement, csrf_token=csrf_token)
    return {"rotated": True}


@router.post("/password-reset/request", status_code=status.HTTP_202_ACCEPTED)
async def request_password_reset(
    payload: PasswordResetRequest,
    request: Request,
    session: AsyncSession = Depends(get_database_session),
) -> dict[str, str]:
    """Queue encrypted recovery delivery without disclosing whether an account exists.

    Throttle by account and IP; enqueue only for an eligible account when encryption is
    available. Commit issuance, notification and audit together. Locked and unknown accounts
    receive the same response.

    Args:
        payload: Validated request body; protect any credentials from logging.
        request: Incoming HTTP request containing cookies, headers and client context.
        session: Request-scoped database session.

    Returns:
        Generic HTTP 202 message that does not confirm delivery or account existence.

    Raises:
        HTTPException: 503 if the application is unavailable.

    """
    container = get_container(request)
    email = payload.email.strip().casefold()
    ip = (
        f"password-reset-ip:{request.client.host}"
        if request.client
        else "password-reset-ip:unknown"
    )
    async with session.begin():
        locked = await container.throttle.is_locked(
            session, identifier=f"password-reset:{email}"
        ) or await container.throttle.is_locked(session, identifier=ip)
        if not locked and container.secrets is not None:
            await container.throttle.record_failure(session, identifier=f"password-reset:{email}")
            await container.throttle.record_failure(session, identifier=ip)
            delivery = await container.recovery.issue(session, email=email)
            if delivery is not None:
                recipient, raw_token = delivery
                await container.recovery.enqueue_delivery(
                    session,
                    recipient=recipient,
                    raw_token=raw_token,
                    endpoint=(
                        f"{container.settings.public_base_url.rstrip('/')}"
                        "/api/v1/auth/password-reset/complete"
                    ),
                )
        if locked:
            reset_outcome = "denied"
        elif container.secrets is None:
            reset_outcome = "failure"
        else:
            reset_outcome = "success"
        await container.audit.record(
            session,
            action="identity.password_reset.requested",
            outcome=reset_outcome,
            request_id=getattr(request.state, "request_id", None),
        )
    return {"message": "If the account exists, recovery instructions will be sent."}


@router.post("/password-reset/complete")
async def complete_password_reset(
    payload: PasswordResetCompleteRequest,
    request: Request,
    session: AsyncSession = Depends(get_database_session),
) -> dict[str, bool]:
    """Consume the reset token, update the password, and revoke all active sessions.

    Throttle by token digest and client IP. Commit token consumption, password replacement,
    session revocation and audit on success; commit failure or denial evidence before
    returning errors.

    Args:
        payload: Validated request body; protect any credentials from logging.
        request: Incoming HTTP request containing cookies, headers and client context.
        session: Request-scoped database session.

    Returns:
        Password-reset success flag.

    Raises:
        HTTPException: 400 for invalid or expired token, 429 for throttling, or 503 for
            unavailable application.

    """
    container = get_container(request)
    user_id = None
    token_identifier = (
        "password-reset-token:" + hashlib.sha256(payload.token.encode("utf-8")).hexdigest()
    )
    ip_identifier = (
        f"password-reset-complete-ip:{request.client.host}"
        if request.client
        else "password-reset-complete-ip:unknown"
    )
    blocked = False
    async with session.begin():
        blocked = await container.throttle.is_locked(
            session, identifier=token_identifier
        ) or await container.throttle.is_locked(session, identifier=ip_identifier)
        if blocked:
            await container.audit.record(
                session,
                action="identity.password_reset.completed",
                outcome="denied",
                request_id=getattr(request.state, "request_id", None),
            )
        else:
            user = await container.recovery.consume(
                session, token=payload.token, new_password=payload.new_password
            )
            if user is not None:
                user_id = user.id
                await container.throttle.clear(session, identifier=token_identifier)
                await container.throttle.clear(session, identifier=ip_identifier)
            else:
                await container.throttle.record_failure(session, identifier=token_identifier)
                await container.throttle.record_failure(session, identifier=ip_identifier)
            await container.audit.record(
                session,
                action="identity.password_reset.completed",
                outcome="success" if user is not None else "failure",
                principal_id=user_id,
                request_id=getattr(request.state, "request_id", None),
            )
    if blocked:
        raise HTTPException(
            status_code=429,
            detail="Password recovery is temporarily unavailable",
        )
    if user_id is None:
        raise HTTPException(status_code=400, detail="Invalid or expired recovery token")
    return {"password_reset": True}


@router.post("/service-token")
async def issue_service_token(
    payload: ServiceTokenRequest,
    request: Request,
    session: AsyncSession = Depends(get_database_session),
) -> dict[str, str | int]:
    """Exchange a confidential service credential for a short-lived scoped JWT.

    Throttle by client identifier and IP. Commit credential last-use and issuance audit on
    success; persist failed exchange counters and audit before reporting invalid
    credentials.

    Args:
        payload: Validated request body; protect any credentials from logging.
        request: Incoming HTTP request containing cookies, headers and client context.
        session: Request-scoped database session.

    Returns:
        Bearer access token, token type and lifetime in seconds.

    Raises:
        HTTPException: 401 for invalid credentials or throttling, or 503 when signing or
            application is unavailable.

    """
    container = get_container(request)
    if container.token_policy is None:
        raise HTTPException(status_code=503, detail="Service token issuance is unavailable")
    ip_identifier = (
        f"service-token-ip:{request.client.host}" if request.client else "service-token-ip:unknown"
    )
    failure = False
    issued: tuple[str, int] | None = None
    async with session.begin():
        if await container.throttle.is_locked(
            session, identifier=f"service-client:{payload.client_id}"
        ) or await container.throttle.is_locked(session, identifier=ip_identifier):
            failure = True
        else:
            issued = await container.service_identity.issue_token(
                session,
                client_id=payload.client_id,
                client_secret=payload.client_secret.get_secret_value(),
            )
            if issued is None:
                await container.throttle.record_failure(
                    session, identifier=f"service-client:{payload.client_id}"
                )
                await container.throttle.record_failure(session, identifier=ip_identifier)
                await container.audit.record(
                    session,
                    action="identity.service.token_exchange",
                    outcome="failure",
                    request_id=getattr(request.state, "request_id", None),
                )
                failure = True
            else:
                await container.throttle.clear(
                    session, identifier=f"service-client:{payload.client_id}"
                )
                await container.throttle.clear(session, identifier=ip_identifier)
    if failure or issued is None:
        raise HTTPException(status_code=401, detail="Invalid client credentials")
    token, expires_in = issued
    return {"access_token": token, "token_type": "Bearer", "expires_in": expires_in}
