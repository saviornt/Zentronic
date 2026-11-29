"""Filesystem artifact adapter with path traversal and symlink protections."""

import asyncio
import hashlib
import os
from pathlib import Path
from uuid import UUID


class FilesystemStorage:
    """Store opaque artifact identifiers beneath a dedicated root directory."""

    def __init__(self, root: str | Path) -> None:
        self._root = Path(root).expanduser().resolve()
        self._root.mkdir(mode=0o700, parents=True, exist_ok=True)
        self._root.chmod(0o700)

    def _path(self, key: str) -> Path:
        """Resolve only canonical UUID artifact identifiers."""

        try:
            artifact_id = UUID(key)
        except (ValueError, TypeError) as exc:
            raise ValueError("Artifact key must be a UUID") from exc
        path = self._root / str(artifact_id)
        if path.parent != self._root:
            raise ValueError("Invalid artifact key")
        return path

    async def put(self, key: str, content: bytes) -> str:
        """Atomically persist bytes and return their SHA-256 digest."""

        path = self._path(key)
        digest = hashlib.sha256(content).hexdigest()

        def write() -> None:
            temporary = path.with_name(f".{path.name}.{os.urandom(8).hex()}.tmp")
            flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
            descriptor = os.open(temporary, flags, 0o600)
            try:
                with os.fdopen(descriptor, "wb") as stream:
                    stream.write(content)
                    stream.flush()
                    os.fsync(stream.fileno())
                os.replace(temporary, path)
            finally:
                temporary.unlink(missing_ok=True)

        await asyncio.to_thread(write)
        return digest

    async def get(self, key: str) -> bytes:
        """Read artifact bytes without following a final-component symlink."""

        path = self._path(key)

        def read() -> bytes:
            flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
            descriptor = os.open(path, flags)
            with os.fdopen(descriptor, "rb") as stream:
                return stream.read()

        return await asyncio.to_thread(read)

    async def delete(self, key: str) -> None:
        """Delete an artifact if present."""

        await asyncio.to_thread(self._path(key).unlink, missing_ok=True)

    async def exists(self, key: str) -> bool:
        """Check whether an artifact exists as a regular file."""

        path = self._path(key)
        return await asyncio.to_thread(lambda: path.is_file() and not path.is_symlink())
