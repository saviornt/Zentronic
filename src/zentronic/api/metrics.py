"""Prometheus scrape endpoint."""

from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from starlette.responses import Response


async def metrics_endpoint() -> Response:
    """Expose process metrics without application or user payload data."""
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
