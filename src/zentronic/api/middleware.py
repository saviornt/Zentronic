"""Request correlation, privacy-safe logging, metrics, and tracing hooks."""

import logging
from time import perf_counter
from uuid import uuid4

from opentelemetry import trace
from opentelemetry.trace import Status, StatusCode
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

from zentronic.observability.metrics import HTTP_REQUEST_DURATION, HTTP_REQUESTS

REQUEST_ID_HEADER = "X-Request-ID"
logger = logging.getLogger("zentronic.api")
tracer = trace.get_tracer("zentronic.api")


class CorrelationIdMiddleware(BaseHTTPMiddleware):
    """Assign server IDs and instrument route metadata without payload logging."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        """Assign a server-generated request ID and emit telemetry from route metadata.

        Args:
            request: Incoming request whose state receives the generated ID.
            call_next: Downstream handler for the request.

        Returns:
            The downstream response with correlation and applicable API security headers.

        Raises:
            Exception: If downstream processing fails; the exception is propagated
                after recording failure telemetry.

        """

        request_id = str(uuid4())
        request.state.request_id = request_id
        started = perf_counter()
        status_code = 500
        route_path = "unmatched"
        method = request.method
        with tracer.start_as_current_span("http.server.request") as span:
            span.set_attribute("http.request.method", method)
            span.set_attribute("zentronic.request_id", request_id)
            try:
                response = await call_next(request)
                status_code = response.status_code
                route = request.scope.get("route")
                route_path = getattr(route, "path", "unmatched")
                span.set_attribute("http.route", route_path)
                span.set_attribute("http.response.status_code", status_code)
                if status_code >= 500:
                    span.set_status(Status(StatusCode.ERROR))
                if request.url.path.startswith("/api/v1/"):
                    response.headers["Cache-Control"] = "no-store"
                    response.headers["Pragma"] = "no-cache"
                    response.headers["X-Content-Type-Options"] = "nosniff"
                    response.headers["Referrer-Policy"] = "no-referrer"
                response.headers[REQUEST_ID_HEADER] = request_id
                return response
            except Exception:
                span.set_attribute("http.response.status_code", status_code)
                span.set_status(Status(StatusCode.ERROR))
                raise
            finally:
                duration = perf_counter() - started
                HTTP_REQUESTS.labels(method, route_path, str(status_code)).inc()
                HTTP_REQUEST_DURATION.labels(method, route_path).observe(duration)
                logger.info(
                    "http_request method=%s route=%s status_code=%d duration_ms=%.2f request_id=%s",
                    method,
                    route_path,
                    status_code,
                    duration * 1000,
                    request_id,
                )
