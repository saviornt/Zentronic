"""FastAPI application factory and API composition."""

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException

from zentronic import __version__
from zentronic.api.errors import (
    http_exception_handler,
    unhandled_exception_handler,
    validation_exception_handler,
)
from zentronic.api.middleware import CorrelationIdMiddleware
from zentronic.api.router import api_router
from zentronic.bootstrap.lifespan import application_lifespan
from zentronic.core.config import Settings, get_settings


def create_app(settings: Settings | None = None) -> FastAPI:
    """Construct the API without opening connections at import time."""

    configured = settings or get_settings()
    app = FastAPI(
        title="Zentronic Platform API",
        version=__version__,
        lifespan=lambda application: application_lifespan(application, configured),
    )
    app.add_middleware(CorrelationIdMiddleware)
    app.add_exception_handler(Exception, unhandled_exception_handler)
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)
    app.add_exception_handler(RequestValidationError, validation_exception_handler)
    app.include_router(api_router)
    return app
