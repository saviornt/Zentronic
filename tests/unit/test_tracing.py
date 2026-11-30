"""Acceptance tests for optional OTLP tracing configuration and shutdown flush."""

from typing import cast

import pytest
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http import trace_exporter
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from pydantic import SecretStr

from zentronic.core.config import Settings
from zentronic.observability.tracing import configure_tracing


def test_otlp_batch_processor_flushes_spans_on_shutdown(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The configured provider exports queued spans when application shutdown runs."""
    captured: dict[str, object] = {}

    class RecordingExporter(InMemorySpanExporter):
        def __init__(self, *, endpoint: str, headers: dict[str, str] | None) -> None:
            super().__init__()
            captured["endpoint"] = endpoint
            captured["headers"] = headers
            captured["exporter"] = self

    monkeypatch.setattr(trace_exporter, "OTLPSpanExporter", RecordingExporter)
    monkeypatch.setattr(
        trace,
        "set_tracer_provider",
        lambda provider: captured.update(provider=provider),
    )
    settings = Settings(
        environment="test",
        otlp_endpoint="https://collector.example.test/v1/traces",
        otlp_headers=SecretStr("Authorization=Bearer test-otlp-secret, x-tenant=zentronic"),
    )

    shutdown = configure_tracing(settings)
    assert shutdown is not None
    assert captured["endpoint"] == "https://collector.example.test/v1/traces"
    assert captured["headers"] == {
        "Authorization": "Bearer test-otlp-secret",
        "x-tenant": "zentronic",
    }

    provider = cast(TracerProvider, captured["provider"])
    with provider.get_tracer("zentronic.otlp-acceptance").start_as_current_span(
        "shutdown-flush-acceptance"
    ):
        pass

    shutdown()
    configured_exporter = cast(InMemorySpanExporter, captured["exporter"])
    assert len(configured_exporter.get_finished_spans()) == 1
    assert configured_exporter.get_finished_spans()[0].name == "shutdown-flush-acceptance"


def test_tracing_is_disabled_without_an_otlp_endpoint() -> None:
    """Self-hosted deployments do not initialize an exporter unless configured."""
    assert configure_tracing(Settings(environment="test")) is None


def test_otlp_headers_reject_malformed_entries() -> None:
    """Malformed operator-provided exporter headers fail configuration explicitly."""
    settings = Settings(
        environment="test",
        otlp_endpoint="https://collector.example.test/v1/traces",
        otlp_headers=SecretStr("Authorization-without-separator"),
    )
    with pytest.raises(ValueError, match="comma-separated key=value"):
        configure_tracing(settings)
