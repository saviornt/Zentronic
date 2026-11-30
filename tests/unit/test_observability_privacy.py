"""Privacy acceptance for HTTP request logs and trace attributes."""

import logging

import httpx
import pytest
from fastapi import FastAPI
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

import zentronic.api.middleware as middleware
from zentronic.api.middleware import CorrelationIdMiddleware


@pytest.mark.asyncio
async def test_request_logs_and_spans_exclude_credentials_and_payloads(
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Sensitive headers and body values never enter request logs or span attributes."""
    provider = TracerProvider()
    exporter = InMemorySpanExporter()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    monkeypatch.setattr(middleware, "tracer", provider.get_tracer("zentronic.privacy-test"))

    app = FastAPI()
    app.add_middleware(CorrelationIdMiddleware)

    @app.post("/sensitive")
    async def sensitive_endpoint(payload: dict[str, str]) -> dict[str, bool]:
        assert payload["password"] == "sensitive-password-secret"  # noqa: S105 - test sentinel
        return {"accepted": True}

    caplog.set_level(logging.INFO, logger="zentronic.api")
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://zentronic.test",
    ) as client:
        response = await client.post(
            "/sensitive",
            headers={
                "Authorization": "Bearer sensitive-bearer-secret",
                "Cookie": "session=sensitive-cookie-secret",
            },
            json={
                "password": "sensitive-password-secret",
                "token": "sensitive-body-token",
            },
        )

    assert response.status_code == 200
    for sensitive_value in (
        "sensitive-bearer-secret",
        "sensitive-cookie-secret",
        "sensitive-password-secret",
        "sensitive-body-token",
    ):
        assert sensitive_value not in caplog.text

    spans = exporter.get_finished_spans()
    assert len(spans) == 1
    attributes = spans[0].attributes or {}
    assert attributes["http.request.method"] == "POST"
    assert attributes["http.response.status_code"] == 200
    assert attributes["http.route"] == "/sensitive"
    serialized_attributes = repr(attributes)
    for sensitive_value in (
        "sensitive-bearer-secret",
        "sensitive-cookie-secret",
        "sensitive-password-secret",
        "sensitive-body-token",
    ):
        assert sensitive_value not in serialized_attributes
    provider.shutdown()
