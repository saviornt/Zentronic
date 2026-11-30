"""Acceptance tests for provider-neutral infrastructure adapter contracts."""

import base64
from collections.abc import AsyncIterable, AsyncIterator
from types import SimpleNamespace
from typing import cast
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from zentronic.bootstrap.modules import ArtifactStorageSubsystem
from zentronic.infrastructure.database.models import TaskRecord
from zentronic.infrastructure.events.outbox import EventTransport
from zentronic.infrastructure.secrets.local import LocalEncryptedSecrets
from zentronic.infrastructure.runtime.interfaces import ContainerRuntime, RuntimeInstance
from zentronic.infrastructure.secrets.interfaces import SecretEncryption
from zentronic.infrastructure.storage.filesystem import FilesystemStorage
from zentronic.infrastructure.storage.interfaces import ArtifactStorage
from zentronic.infrastructure.tasks.interfaces import TaskQueue
from zentronic.infrastructure.tasks.postgres import PostgresTaskQueue
from zentronic.infrastructure.tasks.worker import TaskWorker
from zentronic.subsystems.audit.service import AuditService
from zentronic.subsystems.authorization.service import PersistentAuthorizationService
from zentronic.subsystems.identity.recovery import PasswordResetService
from zentronic.subsystems.identity.security import MFAService
from zentronic.subsystems.identity.service import IdentityService
from zentronic.subsystems.secrets.service import SecretService
from zentronic.subsystems.storage.service import ArtifactService
from zentronic.subsystems.tasks.service import TaskSubmissionService


class InMemoryArtifactStorage:
    """Small non-filesystem adapter used to prove storage substitutability."""

    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}

    async def put_stream(self, key: str, chunks: AsyncIterable[bytes]) -> tuple[str, int]:
        import hashlib

        value = b"".join([chunk async for chunk in chunks])
        self.objects[key] = value
        return hashlib.sha256(value).hexdigest(), len(value)

    async def get_stream(self, key: str, *, chunk_size: int = 1024 * 1024) -> AsyncIterator[bytes]:
        value = self.objects[key]
        for offset in range(0, len(value), chunk_size):
            yield value[offset : offset + chunk_size]

    async def delete(self, key: str) -> None:
        self.objects.pop(key, None)

    async def health_check(self) -> bool:
        return True


class StubSecretEncryption:
    """Test encryption provider satisfying the backend-neutral secret contract."""

    @property
    def active_key_id(self) -> str:
        return "test"

    def ciphertext_key_id(self, ciphertext: bytes) -> str | None:
        return "test" if ciphertext.startswith(b"test:") else None

    def encrypt(self, secret: bytes, *, context: bytes) -> bytes:
        return b"test:" + context + b":" + secret

    def decrypt(self, ciphertext: bytes, *, context: bytes) -> bytes:
        prefix = b"test:" + context + b":"
        if not ciphertext.startswith(prefix):
            raise ValueError("Invalid test ciphertext context")
        return ciphertext[len(prefix) :]

    def reencrypt(self, ciphertext: bytes, *, context: bytes) -> bytes:
        return self.encrypt(self.decrypt(ciphertext, context=context), context=context)


class StubTaskQueue:
    """Minimal in-memory queue implementing the task application contract."""

    async def submit(
        self,
        session: AsyncSession,
        *,
        organization_id: UUID,
        task_type: str,
        payload: dict[str, object],
        idempotency_key: str | None = None,
        max_attempts: int = 5,
        submitted_by_user_id: UUID | None = None,
        submitted_by_service_identity_id: UUID | None = None,
        execution_target: str = "platform",
        delegated_scopes: list[str] | None = None,
    ) -> TaskRecord:
        raise NotImplementedError

    async def request_cancel(
        self, session: AsyncSession, *, task_id: UUID, organization_id: UUID
    ) -> str | None:
        raise NotImplementedError

    async def claim(
        self,
        session: AsyncSession,
        *,
        worker_id: str,
        lease_seconds: int = 60,
        organization_id: UUID | None = None,
        task_types: tuple[str, ...] | None = None,
    ) -> TaskRecord | None:
        raise NotImplementedError

    async def recover_expired(
        self, session: AsyncSession, *, organization_id: UUID | None = None
    ) -> int:
        raise NotImplementedError

    async def cancellation_requested(
        self, session: AsyncSession, *, task_id: UUID, worker_id: str
    ) -> bool:
        raise NotImplementedError

    async def renew(
        self, session: AsyncSession, *, task_id: UUID, worker_id: str, lease_seconds: int = 60
    ) -> bool:
        raise NotImplementedError

    async def complete(self, session: AsyncSession, *, task_id: UUID, worker_id: str) -> bool:
        raise NotImplementedError

    async def fail(
        self,
        session: AsyncSession,
        *,
        task_id: UUID,
        worker_id: str,
        error_code: str,
        retry_delay_seconds: int = 30,
    ) -> bool:
        raise NotImplementedError


class StubRuntime:
    """Provider-neutral runtime test double."""

    async def create(
        self, *, image: str, name: str, cpu_limit: float, memory_bytes: int
    ) -> RuntimeInstance:
        return RuntimeInstance(instance_id="runtime-1", state="created")

    async def start(self, instance_id: str) -> None:
        return None

    async def stop(self, instance_id: str, *, timeout_seconds: int) -> None:
        return None

    async def inspect(self, instance_id: str) -> RuntimeInstance:
        return RuntimeInstance(instance_id=instance_id, state="running")

    async def remove(self, instance_id: str) -> None:
        return None


class StubEventTransport:
    """Transport test double implementing the event delivery contract."""

    async def publish(
        self, *, event_id: UUID, event_type: str, payload: dict[str, object]
    ) -> None:
        return None


def test_infrastructure_adapters_satisfy_their_provider_neutral_contracts(tmp_path) -> None:
    """Filesystem, local crypto, PostgreSQL, OCI, and event adapters are substitutable."""
    key = base64.urlsafe_b64encode(b"k" * 32).decode("ascii")
    assert isinstance(FilesystemStorage(tmp_path), ArtifactStorage)
    assert isinstance(InMemoryArtifactStorage(), ArtifactStorage)
    assert isinstance(LocalEncryptedSecrets(key), SecretEncryption)
    assert isinstance(StubSecretEncryption(), SecretEncryption)
    assert isinstance(PostgresTaskQueue(), TaskQueue)
    assert isinstance(StubTaskQueue(), TaskQueue)
    assert isinstance(StubRuntime(), ContainerRuntime)
    assert isinstance(StubEventTransport(), EventTransport)


async def test_artifact_lifecycle_accepts_a_non_filesystem_storage_adapter() -> None:
    """The lifecycle subsystem depends on the storage contract, not a local path."""
    storage = InMemoryArtifactStorage()
    subsystem = ArtifactStorageSubsystem()
    await subsystem.initialize(SimpleNamespace(storage=storage))
    await subsystem.start()
    assert await subsystem.health_check() == {"healthy": True}


def test_application_services_accept_replacement_adapters() -> None:
    """Subsystem constructors expose contracts rather than concrete local adapters."""
    storage = InMemoryArtifactStorage()
    encryption = StubSecretEncryption()
    queue = StubTaskQueue()
    authorization = cast(PersistentAuthorizationService, object())
    audit = cast(AuditService, object())

    ArtifactService(storage, authorization, audit)
    SecretService(encryption, authorization, audit)
    MFAService(encryption)
    PasswordResetService(IdentityService(), secrets=encryption)
    TaskSubmissionService(queue, authorization, audit)

    worker = TaskWorker(
        cast(async_sessionmaker[AsyncSession], object()),
        {},
        worker_id="contract-test-worker",
        queue=queue,
    )
    assert worker._queue is queue
