"""HTTP acceptance coverage for protected Prometheus metrics."""

import httpx
import pytest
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
