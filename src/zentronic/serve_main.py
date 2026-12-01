"""Launch the API using the transport boundary required by its profile."""

from pathlib import Path
import stat

import uvicorn

from zentronic.bootstrap.application import create_app
from zentronic.core.config import Settings, get_settings


def create_server(settings: Settings) -> uvicorn.Server:
    """Build a server listening on TCP for Standard or a private socket for beta.

    Args:
        settings: Validated application and transport settings.

    Returns:
        A Uvicorn server that has yet to bind its listener.

    Raises:
        ValueError: If beta socket configuration cannot provide a private boundary.

    """
    if settings.crypto_profile == "standard":
        return uvicorn.Server(
            uvicorn.Config(create_app(settings), host=settings.api_host, port=settings.api_port)
        )

    path = Path(settings.api_socket_path or "")
    if not path.is_absolute() or path.is_symlink() or (path.exists() and not path.is_socket()):
        raise ValueError("PQC-[beta] requires an absolute private API socket path")
    parent = path.parent
    if parent.resolve() != parent or not parent.is_dir():
        raise ValueError("PQC-[beta] socket directory must exist without symlink components")
    mode = stat.S_IMODE(parent.stat().st_mode)
    if mode & 0o027:
        raise ValueError("PQC-[beta] socket directory must exclude public access and group writes")
    return uvicorn.Server(uvicorn.Config(create_app(settings, private_ingress=True), uds=str(path)))


def main() -> None:
    """Run the configured server without falling back to TCP in PQC-[beta]."""
    create_server(get_settings()).run()


if __name__ == "__main__":
    main()
