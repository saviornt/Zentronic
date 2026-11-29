"""Low-cardinality Prometheus metrics for platform process operations."""

from prometheus_client import Counter, Histogram

HTTP_REQUESTS = Counter(
    "zentronic_http_requests_total",
    "HTTP requests handled by the platform API.",
    ("method", "route", "status"),
)
HTTP_REQUEST_DURATION = Histogram(
    "zentronic_http_request_duration_seconds",
    "HTTP request duration in seconds.",
    ("method", "route"),
)
TASK_EXECUTIONS = Counter(
    "zentronic_task_executions_total",
    "Durable task execution outcomes.",
    ("task_type", "outcome"),
)
OUTBOX_DELIVERIES = Counter(
    "zentronic_outbox_deliveries_total",
    "Transactional outbox delivery outcomes.",
    ("event_type", "outcome"),
)
