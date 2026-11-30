# Reference worker supervision

Use a disposable PostgreSQL database and the Linux reference environment.
The reference supervisor starts the normal Zentronic worker and stops after
a clean exit or after exhausting its restart budget. The default policy allows
four restarts with delays of 1, 2, 4 and 8 seconds. SIGTERM is forwarded to
the worker and shutdown is bounded. Leave the worker ID unset so each process
receives a distinct lease identity.

From the repository root, with the usual worker configuration loaded:

```bash
uv run --locked python scripts/reference_worker_supervisor.py
```

To reproduce the process-loss verification, configure a fresh test database,
apply migrations, and run:

```bash
uv run --locked alembic upgrade head
uv run --locked pytest -q tests/integration/test_task_worker_acceptance.py
```

The integration test kills the first worker after it claims a task, expires the
lease in the disposable database, and observes a different worker after the
backoff. It checks the original abandoned attempt, the replacement's completed
attempt, and rejection of a settlement using the original worker identity.
The [target-environment checklist](PHASE_1_DEPLOYMENT_ACCEPTANCE.md) governs
the actual supervisor settings, alerts, lease timing, and deployment approval.
