"""Explicit process-scoped dependency container."""

from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from zentronic.bootstrap.registry import SubsystemRegistry
from zentronic.core.config import Settings
from zentronic.infrastructure.secrets.interfaces import SecretEncryption
from zentronic.infrastructure.security.tokens import TokenPolicy
from zentronic.infrastructure.storage.interfaces import ArtifactStorage
from zentronic.subsystems.audit.service import AuditService
from zentronic.subsystems.harnesses.service import HarnessRegistryService
from zentronic.subsystems.authorization.service import PersistentAuthorizationService
from zentronic.subsystems.identity.security import (
    AuthenticationThrottleService,
    MFAService,
)
from zentronic.subsystems.identity.service import IdentityService
from zentronic.subsystems.identity.recovery import PasswordResetService
from zentronic.subsystems.identity.service_identity import ServiceIdentityService
from zentronic.subsystems.secrets.service import SecretService
from zentronic.subsystems.storage.service import ArtifactService
from zentronic.subsystems.tasks.service import TaskSubmissionService


@dataclass(slots=True)
class ApplicationContainer:
    """Own process-scoped infrastructure and subsystem services.

    The application lifespan constructs the container and disposes its engine.
    Optional cryptographic services are unavailable when their required keys
    are not configured. Request handlers obtain sessions from the factory.

    Attributes:
        secrets: Configured encryption adapter, if available.
        token_policy: JWT policy, if signing configuration is available.
        secret_service: Secret application service, if encryption is available.
        mfa: MFA service, if encryption is available.
        ready: True only after startup completes and until shutdown begins.

    """

    settings: Settings
    database_engine: AsyncEngine
    session_factory: async_sessionmaker[AsyncSession]
    storage: ArtifactStorage
    secrets: SecretEncryption | None
    identity: IdentityService
    recovery: PasswordResetService
    token_policy: TokenPolicy | None
    service_identity: ServiceIdentityService
    secret_service: SecretService | None
    artifact_service: ArtifactService
    task_submission: TaskSubmissionService
    harness_registry: HarnessRegistryService
    mfa: MFAService | None
    throttle: AuthenticationThrottleService
    authorization: PersistentAuthorizationService
    audit: AuditService
    registry: SubsystemRegistry
    ready: bool = False
