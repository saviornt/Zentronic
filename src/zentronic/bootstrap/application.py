"""FastAPI application factory and API composition."""

from fastapi import FastAPI

from zentronic import __version__
from zentronic.bootstrap.lifespan import application_lifespan
from zentronic.core.config import Settings, get_settings
from zentronic.api.middleware import CorrelationIdMiddleware
from zentronic.api.router import api_router


def create_app(settings: Settings | None = None) -> FastAPI:
    """Construct the API without opening connections at import time."""

    configured = settings or get_settings()
    app = FastAPI(
        title="Zentronic Platform API",
        version=__version__,
        lifespan=lambda application: application_lifespan(application, configured),
    )
    app.add_middleware(CorrelationIdMiddleware)
    app.include_router(api_router)
    return app
