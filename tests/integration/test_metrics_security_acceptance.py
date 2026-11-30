"""HTTP acceptance coverage for protected Prometheus metrics."""

import asyncio
import os
from pathlib import Path
from secrets import token_urlsafe
import shutil
import socket
import subprocess  # noqa: S404 - disposable reference collector

import httpx
import pytest
import uvicorn
from pydantic import SecretStr

from zentronic.bootstrap.application import create_app
from zentronic.core.config import Settings


@pytest.mark.asyncio
async def test_metrics_endpoint_requires_configured_bearer_token() -> None:
    """Metrics are unavailable without the configured scrape credential."""
    settings = Settings(
        environment="test",
        metrics_enabled=True,
        metrics_auth_token=SecretStr("metrics-scrape-token-for-acceptance"),
    )
    app = create_app(settings)

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://zentronic.test",
    ) as client:
        missing = await client.get("/metrics")
        incorrect = await client.get(
            "/metrics", headers={"Authorization": "Bearer incorrect-token"}
        )
        accepted = await client.get(
            "/metrics",
            headers={"Authorization": "Bearer metrics-scrape-token-for-acceptance"},
        )

    assert missing.status_code == 401
    assert incorrect.status_code == 401
    assert accepted.status_code == 200
    assert accepted.headers["cache-control"] == "no-store"
    assert accepted.headers["x-content-type-options"] == "nosniff"


@pytest.mark.asyncio
@pytest.mark.skipif(
    os.environ.get("ZENTRONIC_REFERENCE_METRICS") != "1",
    reason="Reference collector runs with ZENTRONIC_REFERENCE_METRICS=1 and Docker",
)
async def test_reference_prometheus_scrapes_and_evaluates_alert(tmp_path: Path) -> None:
    """A real collector distinguishes authorized scrapes from rejected scrapes."""
    docker = shutil.which("docker")
    if docker is None:
        raise RuntimeError("Docker is required for the reference metrics check")

    async def run_docker(*args: str) -> str:
        """Run a bounded command against the disposable reference container."""
        result = await asyncio.to_thread(
            subprocess.run,  # noqa: S603 - fixed Docker commands and isolated resources
            [docker, *args],
            check=True,
            capture_output=True,
            text=True,
            timeout=120,
        )
        return result.stdout.strip()

    credential = token_urlsafe(32)
    app = create_app(
        Settings(
            environment="test",
            metrics_enabled=True,
            metrics_auth_token=SecretStr(credential),
        )
    )
    with socket.socket() as api_socket, socket.socket() as collector_socket:
        api_socket.bind(("127.0.0.1", 0))
        collector_socket.bind(("127.0.0.1", 0))
        api_port = api_socket.getsockname()[1]
        collector_port = collector_socket.getsockname()[1]
        config = tmp_path / "prometheus.yml"
        rules = tmp_path / "reference-rules.yml"
        config.write_text(
            "global:\n  scrape_interval: 1s\n  evaluation_interval: 1s\n"
            "rule_files: [/etc/prometheus/reference-rules.yml]\n"
            "scrape_configs:\n"
            "  - job_name: zentronic-reference-authorized\n"
            f"    authorization:\n      credentials: {credential}\n"
            f"    static_configs:\n      - targets: ['127.0.0.1:{api_port}']\n"
            "  - job_name: zentronic-reference-denied\n"
            f"    static_configs:\n      - targets: ['127.0.0.1:{api_port}']\n",
            encoding="utf-8",
        )
        rules.write_text(
            "groups:\n  - name: reference\n    rules:\n"
            "      - alert: ReferenceMetricsUnavailable\n"
            '        expr: up{job=~"zentronic-reference-.*"} == 0\n',
            encoding="utf-8",
        )
        server = uvicorn.Server(uvicorn.Config(app, lifespan="off", access_log=False))
        serving = asyncio.create_task(server.serve(sockets=[api_socket]))
        container_id = None
        try:
            container_id = await run_docker(
                "create",
                "--network",
                "host",
                "prom/prometheus:v3.5.0",
                "--config.file=/etc/prometheus/prometheus.yml",
                "--storage.tsdb.path=/prometheus",
                f"--web.listen-address=127.0.0.1:{collector_port}",
                "--log.level=warn",
            )
            await run_docker("cp", str(config), f"{container_id}:/etc/prometheus/prometheus.yml")
            await run_docker("cp", str(rules), f"{container_id}:/etc/prometheus/reference-rules.yml")
            collector_socket.close()
            await run_docker("start", container_id)
            async with httpx.AsyncClient(
                base_url=f"http://127.0.0.1:{collector_port}", trust_env=False
            ) as client:
                async with asyncio.timeout(45):
                    while True:
                        try:
                            targets = await client.get("/api/v1/targets")
                            alerts = await client.get("/api/v1/alerts")
                            samples = await client.get(
                                "/api/v1/query",
                                params={"query": "zentronic_http_requests_total"},
                            )
                            if all(r.status_code == 200 for r in (targets, alerts, samples)):
                                health = {
                                    t["labels"]["job"]: t["health"]
                                    for t in targets.json()["data"]["activeTargets"]
                                }
                                firing = {
                                    a["labels"]["job"]
                                    for a in alerts.json()["data"]["alerts"]
                                    if a["state"] == "firing"
                                }
                                collected = samples.json()["data"]["result"]
                                if (
                                    health.get("zentronic-reference-authorized") == "up"
                                    and health.get("zentronic-reference-denied") == "down"
                                    and firing == {"zentronic-reference-denied"}
                                    and collected
                                ):
                                    assert all(
                                        s["metric"]["job"] == "zentronic-reference-authorized"
                                        for s in collected
                                    )
                                    assert all(
                                        credential not in response.text
                                        for response in (targets, alerts, samples)
                                    )
                                    break
                        except httpx.ConnectError:
                            pass
                        await asyncio.sleep(0.25)
        finally:
            server.should_exit = True
            try:
                if container_id is not None:
                    await run_docker("rm", "-f", "-v", container_id)
            finally:
                await serving
                config.unlink(missing_ok=True)
                rules.unlink(missing_ok=True)
