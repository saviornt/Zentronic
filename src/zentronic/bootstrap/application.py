"""FastAPI application factory and API composition."""

from cryptography.hazmat.primitives.asymmetric.mldsa import MLDSA65PrivateKey
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.types import ExceptionHandler
from typing import cast
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException

from zentronic import __version__
from zentronic.api.errors import (
    http_exception_handler,
    unhandled_exception_handler,
    validation_exception_handler,
)
from zentronic.api.middleware import CorrelationIdMiddleware
from zentronic.api.metrics import metrics_endpoint
from zentronic.api.router import api_router
from zentronic.bootstrap.lifespan import application_lifespan
from zentronic.core.config import Settings, get_settings


def create_app(settings: Settings | None = None, *, private_ingress: bool = False) -> FastAPI:
    """Construct the API without opening connections at import time.

    The application lifespan initializes its database and storage resources and
    owns their startup and shutdown.

    Args:
        settings: Explicit configuration, or None to load environment settings.
        private_ingress: The platform launcher has selected and validated a private socket.

    Returns:
        A configured FastAPI application with platform routes and middleware.

    Raises:
        RuntimeError: If PQC-[beta] is selected without supported private ingress.

    """

    configured = settings or get_settings()
    if configured.crypto_profile == "pqc-beta":
        if not private_ingress:
            raise RuntimeError("PQC-[beta] requires the private-socket zentronic-serve launcher")
        key = MLDSA65PrivateKey.generate()
        probe = b"Zentronic ML-DSA capability probe"
        key.public_key().verify(key.sign(probe), probe)
    app = FastAPI(
        title="Zentronic Platform API",
        version=__version__,
        lifespan=lambda application: application_lifespan(application, configured),
    )
    app.state.settings = configured
    app.add_middleware(CorrelationIdMiddleware)
    if configured.trusted_hosts:
        app.add_middleware(
            TrustedHostMiddleware,
            allowed_hosts=configured.trusted_hosts,
        )
    if configured.cors_allowed_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=configured.cors_allowed_origins,
            allow_credentials=True,
            allow_methods=["GET", "POST", "PUT", "DELETE"],
            allow_headers=[
                "Accept",
                "Authorization",
                "Content-Type",
                "X-CSRF-Token",
                "X-Organization-ID",
                "X-Artifact-Name",
                "X-Request-ID",
            ],
            expose_headers=["X-Request-ID", "ETag", "X-Artifact-Version"],
        )
    app.add_exception_handler(Exception, unhandled_exception_handler)
    app.add_exception_handler(
        StarletteHTTPException, cast(ExceptionHandler, http_exception_handler)
    )
    app.add_exception_handler(
        RequestValidationError, cast(ExceptionHandler, validation_exception_handler)
    )
    app.include_router(api_router)
    if configured.metrics_enabled:
        app.add_route("/metrics", metrics_endpoint, methods=["GET"], include_in_schema=False)
    return app
