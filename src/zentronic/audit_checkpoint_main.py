"""Create and verify offline audit exports with externally held signing keys."""

import argparse
import asyncio
import json
import os
from pathlib import Path
import stat
import tempfile

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from zentronic.core.config import get_settings
from zentronic.infrastructure.database.engine import create_database_engine
from zentronic.infrastructure.database.models_identity import AuditEvent
from zentronic.subsystems.audit.checkpoint import (
    AuditSignatureAlgorithm,
    create_signed_export,
    verify_signed_export,
)


def _atomic_write(path: Path, content: bytes) -> None:
    """Write a complete file atomically without following an existing destination symlink.

    Create a private temporary file in the destination directory, flush it and
    replace the destination. Remove the temporary file on failure.

    Args:
        path: Operator-controlled destination path.
        content: Complete serialized export bytes.

    Raises:
        ValueError: If the destination is an existing symbolic link.
        OSError: If directory creation, writing or replacement fails.

    """
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink():
        raise ValueError("Audit export destination must not be a symbolic link")
    descriptor, temporary_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary_name, path)
    except BaseException:
        Path(temporary_name).unlink(missing_ok=True)
        raise


async def _export(args: argparse.Namespace) -> None:
    """Export the complete verified audit chain to operator-controlled external storage.

    Read the persisted event history and sign it with the operator's private key.
    Reject symbolic-link keys and keys with group or other permission bits.

    Args:
        args: Parsed export arguments containing private_key and output paths.

    Raises:
        ValueError: If key permissions, key material or chain verification fail.
        OSError: If key or export files cannot be accessed.

    """
    key_path = Path(args.private_key)
    if (
        key_path.is_symlink()
        or not key_path.is_file()
        or stat.S_IMODE(key_path.stat().st_mode) & 0o077
    ):
        raise ValueError(
            "Audit signing key must be a regular file with permissions 0600 or stricter"
        )
    settings = get_settings()
    required = settings.crypto_profile == "pqc-beta"
    algorithm: AuditSignatureAlgorithm = "ml-dsa-65" if required else "ed25519"
    if args.algorithm is not None:
        algorithm = args.algorithm
    if required and algorithm != "ml-dsa-65":
        raise ValueError("PQC-[beta] requires ML-DSA-65 audit exports")
    engine = create_database_engine(settings)
    factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    try:
        async with factory() as session:
            events = list(
                (
                    await session.scalars(
                        select(AuditEvent).order_by(AuditEvent.created_at, AuditEvent.id)
                    )
                ).all()
            )
        document = create_signed_export(events, key_path.read_bytes(), algorithm=algorithm)
        content = (json.dumps(document, sort_keys=True, indent=2) + "\n").encode("utf-8")
        _atomic_write(Path(args.output), content)
    finally:
        await engine.dispose()


def _verify(args: argparse.Namespace) -> None:
    """Verify an exported chain without access to the source database.

    Args:
        args: Parsed verification arguments containing input and public_key paths.

    Raises:
        SystemExit: With status 1 when verification reports failure.
        ValueError: If JSON or configured public key material is invalid.
        OSError: If the input or public key cannot be read.

    """
    document = json.loads(Path(args.input).read_text(encoding="utf-8"))
    valid, message = verify_signed_export(
        document, Path(args.public_key).read_bytes(), algorithm=args.algorithm
    )
    print(message)
    if not valid:
        raise SystemExit(1)


def main() -> None:
    """Parse and dispatch the signed audit export or offline verification command."""
    parser = argparse.ArgumentParser(description="Export or verify signed Zentronic audit history")
    subparsers = parser.add_subparsers(dest="command", required=True)
    export_parser = subparsers.add_parser("export", help="create a signed full-chain export")
    export_parser.add_argument("--private-key", required=True)
    export_parser.add_argument("--output", required=True)
    export_parser.add_argument("--algorithm", choices=("ed25519", "ml-dsa-65"))
    export_parser.set_defaults(handler=lambda args: asyncio.run(_export(args)))
    verify_parser = subparsers.add_parser("verify", help="verify an export offline")
    verify_parser.add_argument("--public-key", required=True)
    verify_parser.add_argument("--input", required=True)
    verify_parser.add_argument("--algorithm", choices=("ed25519", "ml-dsa-65"), default="ed25519")
    verify_parser.set_defaults(handler=_verify)
    args = parser.parse_args()
    args.handler(args)


if __name__ == "__main__":
    main()
