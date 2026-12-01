"""Filesystem artifact adapter with streaming, atomic writes, and symlink protections."""

import asyncio
import hashlib
import os
from collections.abc import AsyncIterable, AsyncIterator
from pathlib import Path
from uuid import UUID


class FilesystemStorage:
    """Store opaque artifact identifiers beneath a dedicated private root."""

    def __init__(self, root: str | Path, *, max_artifact_bytes: int = 1_073_741_824) -> None:
        """Initialize a private filesystem root and enforce an artifact-size limit.

        Args:
            root: Directory dedicated to Zentronic artifact storage.
            max_artifact_bytes: Maximum accepted artifact size, from 1 byte to 10 GiB.

        Raises:
            ValueError: If the configured artifact-size limit is outside the supported range.
            OSError: If the storage root cannot be created or secured.
        """
        if not 1 <= max_artifact_bytes <= 10_737_418_240:
            raise ValueError("Artifact size limit must be between 1 byte and 10 GiB")
        self._root = Path(root).expanduser().resolve()
        self._root.mkdir(mode=0o700, parents=True, exist_ok=True)
        self._root.chmod(0o700)
        self._max_artifact_bytes = max_artifact_bytes

    def _path(self, key: str) -> Path:
        """Normalize a UUID artifact identifier to a path beneath the private root.

        Args:
            key: UUID string identifying the artifact.

        Returns:
            The artifact path beneath the configured private storage root.

        Raises:
            ValueError: If the key is not a valid UUID or escapes the storage root.
        """
        try:
            artifact_id = UUID(key)
        except (ValueError, TypeError) as exc:
            raise ValueError("Artifact key must be a UUID") from exc
        path = self._root / str(artifact_id)
        if path.parent != self._root:
            raise ValueError("Invalid artifact key")
        return path

    async def put(self, key: str, content: bytes) -> str:
        """Atomically persist bytes and return their SHA-256 digest.

        Args:
            key: UUID string identifying the new artifact.
            content: Complete artifact payload.

        Returns:
            Lowercase SHA-256 digest of the persisted content.

        Raises:
            ValueError: If the key is invalid or the payload exceeds the size limit.
            FileExistsError: If an artifact already exists for the identifier.
            OSError: If storage writes, linking or synchronization fail.
        """
        if len(content) > self._max_artifact_bytes:
            raise ValueError("Artifact exceeds configured size limit")
        path = self._path(key)
        digest = hashlib.sha256(content).hexdigest()

        def write() -> None:
            temporary = path.with_name(f".{path.name}.{os.urandom(8).hex()}.tmp")
            descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            linked = False
            try:
                with os.fdopen(descriptor, "wb") as stream:
                    stream.write(content)
                    stream.flush()
                    os.fsync(stream.fileno())
                os.link(temporary, path)
                linked = True
                temporary.unlink()
                directory_fd = os.open(self._root, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
                try:
                    os.fsync(directory_fd)
                finally:
                    os.close(directory_fd)
            except BaseException:
                if linked:
                    path.unlink(missing_ok=True)
                raise
            finally:
                temporary.unlink(missing_ok=True)

        await asyncio.to_thread(write)
        return digest

    async def put_stream(
        self,
        key: str,
        chunks: AsyncIterable[bytes],
    ) -> tuple[str, int]:
        """Stream an artifact to an atomic temporary file with a hard size limit.

        Args:
            key: UUID string identifying the new artifact.
            chunks: Asynchronous iterable yielding byte chunks.

        Returns:
            A tuple containing the SHA-256 digest and total number of bytes written.

        Raises:
            TypeError: If the stream yields a value other than bytes.
            ValueError: If the key is invalid or the payload exceeds the size limit.
            FileExistsError: If an artifact already exists for the identifier.
            OSError: If storage writes, linking or synchronization fail.
        """
        path = self._path(key)
        temporary = path.with_name(f".{path.name}.{os.urandom(8).hex()}.tmp")
        descriptor = await asyncio.to_thread(
            os.open, temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600
        )
        stream = os.fdopen(descriptor, "wb")
        linked = False
        digest = hashlib.sha256()
        size = 0
        try:
            async for chunk in chunks:
                if not isinstance(chunk, bytes):
                    raise TypeError("Artifact stream must yield bytes")
                size += len(chunk)
                if size > self._max_artifact_bytes:
                    raise ValueError("Artifact exceeds configured size limit")
                digest.update(chunk)
                await asyncio.to_thread(stream.write, chunk)
            await asyncio.to_thread(stream.flush)
            await asyncio.to_thread(os.fsync, stream.fileno())
            await asyncio.to_thread(stream.close)
            await asyncio.to_thread(os.link, temporary, path)
            linked = True
            await asyncio.to_thread(temporary.unlink)
            directory_fd = await asyncio.to_thread(
                os.open, self._root, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0)
            )
            try:
                await asyncio.to_thread(os.fsync, directory_fd)
            finally:
                os.close(directory_fd)
            return digest.hexdigest(), size
        except BaseException:
            await asyncio.to_thread(stream.close)
            if linked:
                await asyncio.to_thread(path.unlink, missing_ok=True)
            raise
        finally:
            await asyncio.to_thread(temporary.unlink, missing_ok=True)

    async def get_stream(self, key: str, *, chunk_size: int = 1024 * 1024) -> AsyncIterator[bytes]:
        """Yield bounded chunks without following a final-component symlink.

        Args:
            key: UUID string identifying the artifact.
            chunk_size: Number of bytes requested per read.

        Yields:
            Byte chunks read from the artifact.

        Raises:
            ValueError: If the key is invalid or the chunk size is outside 4 KiB–8 MiB.
            FileNotFoundError: If the artifact does not exist.
            OSError: If the artifact cannot be opened or read safely.
        """
        if not 4096 <= chunk_size <= 8 * 1024 * 1024:
            raise ValueError("Chunk size must be between 4 KiB and 8 MiB")
        path = self._path(key)
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
        descriptor = await asyncio.to_thread(os.open, path, flags)
        stream = os.fdopen(descriptor, "rb")
        try:
            while chunk := await asyncio.to_thread(stream.read, chunk_size):
                yield chunk
        finally:
            await asyncio.to_thread(stream.close)

    async def get(self, key: str) -> bytes:
        """Read an artifact into memory; use get_stream for large objects.

        Args:
            key: UUID string identifying the artifact.

        Returns:
            Complete artifact content.

        Raises:
            ValueError: If the key is invalid.
            FileNotFoundError: If the object is absent.
            OSError: If the object cannot be opened or read safely.
        """
        return b"".join([chunk async for chunk in self.get_stream(key)])

    async def delete(self, key: str) -> None:
        """Delete an artifact if present.

        Args:
            key: UUID string identifying the artifact.

        Raises:
            ValueError: If the key is invalid.
            OSError: If removal fails for a reason other than a missing object.
        """
        await asyncio.to_thread(self._path(key).unlink, missing_ok=True)

    async def health_check(self) -> bool:
        """Check that the storage root is accessible without creating data.

        Returns:
            True for a non-symlink directory with read, write and search access.
        """

        def check() -> bool:
            if not self._root.is_dir() or self._root.is_symlink():
                return False
            return os.access(self._root, os.R_OK | os.W_OK | os.X_OK)

        return await asyncio.to_thread(check)

    async def exists(self, key: str) -> bool:
        """Check whether an artifact exists as a regular file.

        Args:
            key: UUID string identifying the artifact.

        Returns:
            True when the artifact exists as a regular non-symlink file.

        Raises:
            ValueError: If the key is invalid.
        """
        path = self._path(key)
        return await asyncio.to_thread(lambda: path.is_file() and not path.is_symlink())
