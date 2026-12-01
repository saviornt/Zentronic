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

## Dispatch scope

Set `ZENTRONIC_WORKER_ORGANIZATION_ID` to the tenant assigned to the process.
Its worker leases and recovers only that tenant's tasks. Configure
`ZENTRONIC_WORKER_CROSS_TENANT_DISPATCH=true` only for a platform process
authorized to claim tasks across tenants, with an independently controlled
worker identity. A task worker without either scope refuses startup.

The supervised outbox defaults to platform events, including password-reset
delivery. A tenant outbox process sets `ZENTRONIC_OUTBOX_ORGANIZATION_ID`
and receives only that tenant's events. Configure an appropriate transport
for that tenant. Claim and settlement both use the deployment scope.
Privilege and data access of the underlying database credentials remain a
separate deployment responsibility.

PostgreSQL row policies also require the dispatcher's tenant or explicit
platform context. The platform dispatcher handles events whose organization
is absent. Provision a distinct `zentronic_outbox_maintenance` NOLOGIN group
for approved cleanup or recovery operations that must span scopes.
Ordinary runtime identities must never hold that group membership.
