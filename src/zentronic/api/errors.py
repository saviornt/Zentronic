"""Consistent, non-sensitive API error responses."""

import logging
from typing import Any

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.responses import JSONResponse

logger = logging.getLogger(__name__)

_STATUS_CODES = {
    400: "BAD_REQUEST",
    401: "AUTHENTICATION_REQUIRED",
    403: "FORBIDDEN",
    404: "NOT_FOUND",
    409: "CONFLICT",
    413: "PAYLOAD_TOO_LARGE",
    422: "VALIDATION_ERROR",
    429: "RATE_LIMITED",
    503: "SERVICE_UNAVAILABLE",
}


def _request_id(request: Request) -> str | None:
    """Return the server-generated request identifier, when available."""
    value = getattr(request.state, "request_id", None)
    return value if isinstance(value, str) else None


def _error(
    request: Request,
    *,
    status_code: int,
    code: str,
    message: str,
    details: dict[str, Any] | None = None,
) -> JSONResponse:
    """Build the platform's stable error envelope."""
    return JSONResponse(
        status_code=status_code,
        content={
            "error": {
                "code": code,
                "message": message,
                "request_id": _request_id(request),
                "details": details or {},
            }
        },
    )


async def http_exception_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    """Translate expected HTTP failures into the platform error contract.

    Args:
        request: Request providing the server-generated correlation identifier.
        exc: HTTP failure whose string detail is safe for client disclosure.

    Returns:
        Error envelope with the original status and mapped platform error code.

    """
    detail = exc.detail if isinstance(exc.detail, str) else "The request could not be completed."
    return _error(
        request,
        status_code=exc.status_code,
        code=_STATUS_CODES.get(exc.status_code, "HTTP_ERROR"),
        message=detail,
        details={},
    )


async def validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    """Return field locations and validation types without echoing submitted values.

    Args:
        request: Request providing the correlation identifier.
        exc: Validation failure containing field locations and error types.

    Returns:
        HTTP 422 response with sanitized validation diagnostics.

    """
    issues = [
        {
            "location": [str(part) for part in error.get("loc", ())],
            "type": str(error.get("type", "invalid")),
        }
        for error in exc.errors()
    ]
    return _error(
        request,
        status_code=422,
        code="VALIDATION_ERROR",
        message="The request contains invalid fields.",
        details={"issues": issues},
    )


async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Hide internal exception details and log only non-sensitive diagnostic metadata.

    Args:
        request: Request providing the correlation identifier.
        exc: Unexpected exception; only its class name is logged.

    Returns:
        Generic HTTP 500 error envelope without exception details.

    """
    logger.error(
        "Unhandled API exception request_id=%s exception_type=%s",
        _request_id(request),
        type(exc).__name__,
    )
    return _error(
        request,
        status_code=500,
        code="INTERNAL_ERROR",
        message="An unexpected error occurred.",
    )
