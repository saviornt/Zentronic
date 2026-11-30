"""Authenticated Prometheus scrape endpoint."""

import hmac

from fastapi import HTTPException, Request
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from starlette.responses import Response


async def metrics_endpoint(request: Request) -> Response:
    """Expose process metrics only to callers holding the configured bearer token."""
    settings = request.app.state.settings
    if settings.metrics_auth_token is not None:
        authorization = request.headers.get("authorization", "")
        scheme, separator, presented = authorization.partition(" ")
        expected = settings.metrics_auth_token.get_secret_value()
        if (
            scheme.casefold() != "bearer"
            or not separator
            or not hmac.compare_digest(presented, expected)
        ):
            raise HTTPException(status_code=401, detail="Metrics authentication required")
    return Response(
        generate_latest(),
        media_type=CONTENT_TYPE_LATEST,
        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"},
    )
