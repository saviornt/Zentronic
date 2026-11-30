"""Optional OpenTelemetry OTLP tracing provider configuration."""

from collections.abc import Callable

from zentronic.core.config import Settings


def configure_tracing(settings: Settings) -> Callable[[], None] | None:
    """Configure OTLP export only when explicitly enabled by operator settings.

    Args:
        settings: Operator configuration including endpoint and optional secret headers.

    Returns:
        Provider shutdown callback, or None when tracing is disabled. The caller
        owns shutdown and must invoke the callback to flush pending spans.

    Raises:
        RuntimeError: If optional observability dependencies are unavailable.
        ValueError: If configured exporter headers are malformed.

    """
    if settings.otlp_endpoint is None:
        return None
    try:
        from opentelemetry import trace
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor
    except ImportError as exc:
        raise RuntimeError("Install the 'observability' extra to enable OTLP trace export") from exc

    headers: dict[str, str] = {}
    if settings.otlp_headers is not None:
        for pair in settings.otlp_headers.get_secret_value().split(","):
            key, separator, value = pair.partition("=")
            if not separator or not key.strip() or not value.strip():
                raise ValueError("OTLP headers must use comma-separated key=value pairs")
            headers[key.strip()] = value.strip()

    provider = TracerProvider(resource=Resource.create({"service.name": "zentronic-platform"}))
    exporter = OTLPSpanExporter(endpoint=settings.otlp_endpoint, headers=headers or None)
    provider.add_span_processor(BatchSpanProcessor(exporter))
    trace.set_tracer_provider(provider)
    return provider.shutdown
