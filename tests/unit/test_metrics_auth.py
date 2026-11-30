"""Authentication and cache-control acceptance for the metrics endpoint."""

import pytest
from fastapi import FastAPI, HTTPException
from pydantic import SecretStr
from starlette.requests import Request

from zentronic.api.metrics import metrics_endpoint
from zentronic.core.config import Settings


def _request(settings: Settings, authorization: str | None = None) -> Request:
    """Construct a minimal Starlette request with isolated application settings."""
    app = FastAPI()
    app.state.settings = settings
    headers = []
    if authorization is not None:
        headers.append((b"authorization", authorization.encode("ascii")))
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": "/metrics",
        "raw_path": b"/metrics",
        "query_string": b"",
        "headers": headers,
        "client": ("127.0.0.1", 12345),
        "server": ("zentronic.test", 80),
        "app": app,
    }
    return Request(scope)


@pytest.mark.asyncio
async def test_metrics_requires_configured_bearer_token() -> None:
    """Missing, malformed, and incorrect credentials are denied."""
    settings = Settings(
        environment="test",
        metrics_enabled=True,
        metrics_auth_token=SecretStr("metrics-scrape-token-with-at-least-32-bytes"),
    )
    for authorization in (
        None,
        "Basic metrics-scrape-token-with-at-least-32-bytes",
        "Bearer incorrect",
    ):
        with pytest.raises(HTTPException) as raised:
            await metrics_endpoint(_request(settings, authorization))
        assert raised.value.status_code == 401


@pytest.mark.asyncio
async def test_metrics_returns_no_store_response_for_valid_bearer() -> None:
    """An authorized scrape is not cacheable and is served as Prometheus text."""
    settings = Settings(
        environment="test",
        metrics_enabled=True,
        metrics_auth_token=SecretStr("metrics-scrape-token-with-at-least-32-bytes"),
    )
    response = await metrics_endpoint(
        _request(settings, "Bearer metrics-scrape-token-with-at-least-32-bytes")
    )
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert "text/plain" in response.headers["content-type"]
