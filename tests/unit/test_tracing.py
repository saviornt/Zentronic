"""Acceptance tests for optional OTLP tracing configuration and shutdown flush."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from secrets import token_urlsafe
from threading import Thread
from typing import cast

import pytest
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http import trace_exporter
from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import ExportTraceServiceRequest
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


def test_reference_otlp_receiver_authenticates_and_receives_shutdown_flush(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """Send actual OTLP protobuf over loopback and flush queued traces on shutdown."""
    credential = token_urlsafe()
    captured: list[bytes] = []

    class Receiver(BaseHTTPRequestHandler):
        """Accept only authenticated OTLP trace export requests."""

        def do_POST(self) -> None:
            """Capture authenticated OTLP trace bytes without logging the request."""
            if self.path != "/v1/traces":
                self.send_error(404)
                return
            if self.headers.get("Authorization") != f"Bearer {credential}":
                self.send_error(401)
                return
            if self.headers.get("Content-Type") != "application/x-protobuf":
                self.send_error(415)
                return

            captured.append(self.rfile.read(int(self.headers["Content-Length"])))
            self.send_response(200)
            self.send_header("Content-Type", "application/x-protobuf")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, format: str, *args: object) -> None:
            """Keep test receiver diagnostics out of the test output."""

    providers: list[TracerProvider] = []
    monkeypatch.setattr(trace, "set_tracer_provider", providers.append)
    caplog.set_level("INFO")
    with ThreadingHTTPServer(("127.0.0.1", 0), Receiver) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            settings = Settings(
                environment="test",
                otlp_endpoint=f"http://127.0.0.1:{server.server_port}/v1/traces",
                otlp_headers=SecretStr(f"Authorization=Bearer {credential}"),
            )
            shutdown = configure_tracing(settings)
            assert shutdown is not None
            try:
                with (
                    providers[0]
                    .get_tracer("zentronic.reference")
                    .start_as_current_span("reference-shutdown-flush")
                ):
                    pass
            finally:
                shutdown()
        finally:
            server.shutdown()
            thread.join(timeout=5)

    assert len(captured) == 1
    request = ExportTraceServiceRequest.FromString(captured[0])
    assert [
        span.name
        for resource in request.resource_spans
        for scope in resource.scope_spans
        for span in scope.spans
    ] == ["reference-shutdown-flush"]
    assert credential.encode() not in captured[0]
    assert credential not in caplog.text
