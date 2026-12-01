"""Verify the pinned hybrid-only reverse proxy against the real API."""

import asyncio
import os
from pathlib import Path
import shutil
import socket
import subprocess  # noqa: S404 - runs disposable reference infrastructure
import tempfile
from uuid import uuid4

from pydantic import SecretStr
import pytest

from zentronic.core.config import Settings
from zentronic.serve_main import create_server

_ROOT = Path(__file__).resolve().parents[2]
_COMPOSE = _ROOT / "deployment/compose/docker-compose.pqc-ingress.yml"
_CLIENT = "alpine/openssl@sha256:42c7389ef077aed0eb4e96d0abbd094083d701bbaff1313073b061c0c9cd8278"

pytestmark = pytest.mark.skipif(
    os.environ.get("ZENTRONIC_REFERENCE_PQC") != "1"
    or not os.environ.get("ZENTRONIC_DATABASE_URL"),
    reason="Reference hybrid TLS requires Docker and PostgreSQL",
)


@pytest.mark.asyncio
async def test_hybrid_ingress_routes_to_private_api_socket(tmp_path: Path) -> None:
    """The required listener verifies its peer and refuses classical-only handshakes."""
    docker = shutil.which("docker")
    openssl = shutil.which("openssl")
    if docker is None or openssl is None:
        raise RuntimeError("Reference hybrid TLS requires Docker and OpenSSL")

    async def run(
        binary: str,
        *args: str,
        check: bool = True,
        data: str | None = None,
        env: dict[str, str] | None = None,
    ) -> subprocess.CompletedProcess[str]:
        return await asyncio.to_thread(
            subprocess.run,  # noqa: S603 - fixed commands and disposable credentials
            [binary, *args],
            check=check,
            capture_output=True,
            text=True,
            timeout=90,
            input=data,
            env=env,
        )

    cert_directory = tmp_path / "tls"
    cert_directory.mkdir(mode=0o700)
    public_cert = cert_directory / "fullchain.pem"
    private_key = cert_directory / "privkey.pem"
    await run(
        openssl,
        "req",
        "-x509",
        "-newkey",
        "rsa:2048",
        "-nodes",
        "-keyout",
        str(private_key),
        "-out",
        str(public_cert),
        "-days",
        "1",
        "-subj",
        "/CN=localhost",
        "-addext",
        "subjectAltName=DNS:localhost",
    )
    private_key.chmod(0o600)
    project = f"zt-pqc-{uuid4().hex}"
    with tempfile.TemporaryDirectory(prefix="zt-pqc-") as socket_dir:
        server = create_server(
            Settings(
                environment="test",
                database_url=SecretStr(os.environ["ZENTRONIC_DATABASE_URL"]),
                storage_root=str(tmp_path / "artifacts"),
                metrics_enabled=False,
                crypto_profile="pqc-beta",
                api_socket_path=f"{socket_dir}/api.sock",
            )
        )
        serving = asyncio.create_task(server.serve())
        compose = ("compose", "-f", str(_COMPOSE), "-p", project)
        compose_env = {
            **os.environ,
            "ZENTRONIC_PQC_INGRESS_UID": str(os.getuid()),
            "ZENTRONIC_PQC_INGRESS_GID": str(os.getgid()),
            "ZENTRONIC_PQC_BIND_ADDRESS": "127.0.0.1",
            "ZENTRONIC_PQC_HOST_PORT": "0",
            "ZENTRONIC_API_SOCKET_DIR": socket_dir,
            "ZENTRONIC_PQC_CERT_DIR": str(cert_directory),
        }
        try:
            async with asyncio.timeout(10):
                while not server.started:
                    if serving.done():
                        await serving
                        raise RuntimeError("Reference API did not start")
                    await asyncio.sleep(0.05)
            assert all(
                listener.family == socket.AF_UNIX
                for worker in server.servers
                for listener in (worker.sockets or ())
            )

            await run(docker, *compose, "up", "-d", env=compose_env)
            endpoint = (
                await run(docker, *compose, "port", "pqc-ingress", "8443", env=compose_env)
            ).stdout.strip()

            async def client(
                protocol: str, group: str, hostname: str = "localhost"
            ) -> subprocess.CompletedProcess[str]:
                return await run(
                    docker,
                    "run",
                    "--rm",
                    "--interactive",
                    "--network",
                    "host",
                    "--mount",
                    f"type=bind,src={public_cert},dst=/trusted.pem,readonly",
                    _CLIENT,
                    "s_client",
                    "-brief",
                    "-ign_eof",
                    "-connect",
                    endpoint,
                    "-servername",
                    "localhost",
                    "-verify_hostname",
                    hostname,
                    "-verify_return_error",
                    "-CAfile",
                    "/trusted.pem",
                    protocol,
                    "-groups",
                    group,
                    check=False,
                    data=(
                        "GET /api/v1/health/ready HTTP/1.1\r\n"
                        "Host: localhost\r\nConnection: close\r\n\r\n"
                    ),
                )

            for _ in range(5):
                accepted = await client("-tls1_3", "X25519MLKEM768")
                if accepted.returncode == 0:
                    break
                await asyncio.sleep(0.20)
            if accepted.returncode != 0:
                logs = await run(docker, *compose, "logs", check=False, env=compose_env)
                pytest.fail(f"{accepted.stderr}\n{logs.stdout}\n{logs.stderr}")
            assert "Verification: OK" in accepted.stderr
            assert "X25519MLKEM768" in accepted.stderr
            assert "200 OK" in accepted.stdout
            for protocol, group, hostname in (
                ("-tls1_3", "X25519", "localhost"),
                ("-tls1_2", "X25519", "localhost"),
                ("-tls1_3", "X25519MLKEM768", "different.example"),
            ):
                rejected = await client(protocol, group, hostname)
                assert rejected.returncode != 0
                assert "200 OK" not in rejected.stdout
        finally:
            server.should_exit = True
            try:
                await run(docker, *compose, "down", check=False, env=compose_env)
            finally:
                await serving
