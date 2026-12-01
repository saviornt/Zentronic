"""Concrete lifecycle adapters for platform infrastructure subsystems."""

from zentronic.infrastructure.storage.interfaces import ArtifactStorage


class ArtifactStorageSubsystem:
    """Manage health and lifecycle reporting for the configured artifact store."""

    name = "artifact_storage"
    dependencies: tuple[str, ...] = ()

    def __init__(self) -> None:
        """Create an artifact storage module awaiting its adapter at initialization."""

        self._storage: ArtifactStorage | None = None

    async def initialize(self, container: object) -> None:
        """Bind the already-constructed storage adapter owned by the container.

        Args:
            container: Application container providing the storage adapter.

        Raises:
            TypeError: If the container lacks a compatible adapter.

        """
        storage = getattr(container, "storage", None)
        if not isinstance(storage, ArtifactStorage):
            raise TypeError("Application container has no compatible artifact storage adapter")
        self._storage = storage

    async def start(self) -> None:
        """Fail startup if the required artifact store cannot accept writes.

        Raises:
            RuntimeError: If storage is unbound or fails its health check.

        """
        if self._storage is None or not await self._storage.health_check():
            raise RuntimeError("Artifact storage is unavailable")

    async def stop(self) -> None:
        """Release no resources; storage ownership remains with the application container."""

    async def health_check(self) -> dict[str, object]:
        """Report storage availability without exposing its filesystem path.

        Returns:
            Mapping containing the boolean healthy result.

        """
        healthy = self._storage is not None and await self._storage.health_check()
        return {"healthy": healthy}
