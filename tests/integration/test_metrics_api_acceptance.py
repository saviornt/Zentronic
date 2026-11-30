"""HTTP acceptance for the authenticated Prometheus scrape endpoint."""

import base64
import os

import httpx
import pytest
from pydantic import SecretStr

from zentronic.bootstrap.application import create_app
from zentronic.core.config import Settings


pytestmark = pytest.mark.skipif(
    not os.environ.get("ZENTRONIC_DATABASE_URL"),
    reason="Metrics API acceptance requires PostgreSQL",
)


@pytest.mark.asyncio
async def test_prometheus_scrape_route_requires_bearer_and_returns_metrics(tmp_path) -> None:
    """The mounted API route enforces scrape auth and returns uncached Prometheus text."""
    token = "metrics-scrape-acceptance-token-with-32-bytes"  # noqa: S105 - test credential
    settings = Settings(
        environment="test",
        database_url=SecretStr(os.environ["ZENTRONIC_DATABASE_URL"]),
        storage_root=str(tmp_path),
        secrets_master_key=SecretStr(
            base64.urlsafe_b64encode(b"zentronic-test-encryption-key!!!").decode("ascii")
        ),
        auth_throttle_key=SecretStr("test-throttle-key-with-more-than-32-bytes"),
        metrics_enabled=True,
        metrics_auth_token=SecretStr(token),
    )
    app = create_app(settings)

    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://zentronic.test",
        ) as client:
            missing = await client.get("/metrics")
            assert missing.status_code == 401

            invalid = await client.get(
                "/metrics",
                headers={"Authorization": "Bearer incorrect-metrics-token"},
            )
            assert invalid.status_code == 401

            scraped = await client.get(
                "/metrics",
                headers={"Authorization": f"Bearer {token}"},
            )
            assert scraped.status_code == 200
            assert "text/plain" in scraped.headers["content-type"]
            assert scraped.headers["cache-control"] == "no-store"
            assert scraped.headers["x-content-type-options"] == "nosniff"
            assert "# HELP" in scraped.text
            assert "# TYPE" in scraped.text
