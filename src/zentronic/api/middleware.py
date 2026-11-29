"""Request correlation, safe request logging, and response cache controls."""

import logging
from time import perf_counter
from uuid import uuid4

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

REQUEST_ID_HEADER = "X-Request-ID"
logger = logging.getLogger("zentronic.api")


class CorrelationIdMiddleware(BaseHTTPMiddleware):
    """Assign server request IDs and log route metadata without request payloads."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        request_id = str(uuid4())
        request.state.request_id = request_id
        started = perf_counter()
        status_code = 500
        try:
            response = await call_next(request)
            status_code = response.status_code
            if request.url.path.startswith(
                (
                    "/api/v1/auth",
                    "/api/v1/authorization",
                    "/api/v1/secrets",
                    "/api/v1/artifacts",
                )
            ):
                response.headers["Cache-Control"] = "no-store"
                response.headers["Pragma"] = "no-cache"
            response.headers[REQUEST_ID_HEADER] = request_id
            return response
        finally:
            route = request.scope.get("route")
            route_path = getattr(route, "path", request.url.path)
            logger.info(
                "http_request method=%s route=%s status_code=%d duration_ms=%.2f request_id=%s",
                request.method,
                route_path,
                status_code,
                (perf_counter() - started) * 1000,
                request_id,
            )
