"""Provider-neutral artifact storage contract."""

from collections.abc import AsyncIterable, AsyncIterator
from typing import Protocol, runtime_checkable


@runtime_checkable
class ArtifactStorage(Protocol):
    """Storage operations required by the artifact subsystem and lifecycle."""

    async def put_stream(self, key: str, chunks: AsyncIterable[bytes]) -> tuple[str, int]:
        """Write streamed bytes and return the content digest and byte count.

        Args:
            key: Backend-relative object identifier.
            chunks: Asynchronous stream of bytes to store.

        Returns:
            The SHA-256 digest and size in bytes of the stored object.

        """

    def get_stream(self, key: str, *, chunk_size: int = 1024 * 1024) -> AsyncIterator[bytes]:
        """Yield the stored bytes in chunks without loading the whole object.

        Args:
            key: Backend-relative identifier of the object to read.
            chunk_size: Requested read buffer size in bytes.

        Yields:
            Consecutive chunks of the stored object.

        """

    async def delete(self, key: str) -> None:
        """Delete the object identified by the storage key.

        Args:
            key: Backend-relative identifier of the object to delete.

        """

    async def health_check(self) -> bool:
        """Return whether the storage backend is available."""
