"""Provider-neutral artifact storage contract."""

from collections.abc import AsyncIterable, AsyncIterator
from typing import Protocol, runtime_checkable


@runtime_checkable
class ArtifactStorage(Protocol):
    """Storage operations required by the artifact subsystem and lifecycle."""

    async def put_stream(
        self, key: str, chunks: AsyncIterable[bytes]
    ) -> tuple[str, int]: ...

    async def get_stream(
        self, key: str, *, chunk_size: int = 1024 * 1024
    ) -> AsyncIterator[bytes]: ...

    async def delete(self, key: str) -> None: ...

    async def health_check(self) -> bool: ...
