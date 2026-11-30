# Phase 1 Implementation and Acceptance Status

**Status: Automated Phase 1 acceptance suite is green; final sign-off remains subject to the operational follow-ups below.**

This register reconciles the Phase 1 foundation requirements with implementation and repeatable evidence on the merged `main` branch and the current acceptance-reconciliation PR. It distinguishes code presence, test coverage, and successful validation. A feature is not accepted merely because its implementation or a test file exists.

## 1. Audit baseline and validation

- **Audited baseline:** `main` at `d0b3d21520e914836d4a17ba6865150f512d0914`.
- **Reconciliation PR:** [#9 — Phase 1 acceptance evidence](https://github.com/saviornt/Zentronic/pull/9).
- **Current audited PR head:** `58b24b8bd05759266ec13be908e4c3a34883179a`.
- **Current-head CI:** [run 46348455779](https://github.com/saviornt/Zentronic/actions/runs/46348455779) completed successfully.
- **Automated test result:** 55 passed.
- **Verified checks:** locked dependency installation; Python compilation; Ruff formatting and lint; strict mypy; data-preserving Alembic upgrade from `0001_platform_foundation` to `head`; PostgreSQL backup/restore marker verification; pytest; Bandit; pip-audit; Gitleaks; Trivy; and dependency review.
- The migration-upgrade job seeds organization, user, membership, audit, task, and outbox records at the initial revision, upgrades through all migrations, and verifies the records remain intact. It marks its task/outbox markers complete/delivered after verification so they do not pollute application tests.

## 2. Acceptance evidence register

| Acceptance area | Verified implementation and evidence |
|---|---|
| Reproducible installation and quality gates | Committed `uv.lock`; locked CI installation; non-mutating Ruff format check; Ruff, strict mypy, pytest, Bandit, pip-audit, Gitleaks, Trivy, and dependency review. Current-head CI passed. |
| Application bootstrap and lifecycle | FastAPI factory and lifespan-owned container; mandatory database connection check; registry dependency ordering/cycle detection; reverse-order cleanup; registry startup-failure cleanup test; application startup/shutdown and engine-disposal acceptance; readiness transition checks. |
| PostgreSQL and migrations | Async SQLAlchemy engine/session factory; full Alembic chain; clean upgrade and data-preserving upgrade from the initial platform revision; persistence across application restarts. |
| Local authentication and sessions | Argon2id password hashing; generic login failures; opaque digest-only sessions; secure cookie flags; CSRF; session rotation and expiry service coverage; HTTP expiry rejection; logout and session revocation. |
| MFA and abuse prevention | Encrypted TOTP persistence; HTTP TOTP challenge; replay rejection; one-time recovery codes; privileged enrollment; member TOTP disable with fresh credentials; administrator MFA-disable denial; shared PostgreSQL throttling; HTTP 401-to-429 lockout. |
| Password recovery | Generic account-existence response; digest-only expiring token; encrypted outbox delivery payload; one-time consumption; password replacement; session revocation; replacement-password login. |
| Service identity and API tokens | Separate service principals; digest-only client credentials; short-lived scoped JWT exchange; positive task-submit scope; negative insufficient-scope denial; credential rotation; immediate identity revocation. |
| Authorization and tenant isolation | Organization-scoped roles and grants; HTTP role creation/assignment/revocation; immediate loss of authorization after revocation; cross-tenant secret/artifact denial; service-level policy and tenant tests. |
| Audit | Transactional persistence and rollback behavior; authentication success/failure events; generic failed-login audit without principal disclosure; role create/assign/revoke audit events; tests that passwords, TOTP secrets, and recovery codes are not written into event details. |
| Secrets | AES-256-GCM encryption, context binding, key identifiers/decryption keyring, organization authorization, HTTP create/read/update/delete, and persisted encryption-key rotation from the old key ID to the new active key. |
| Artifact storage | Filesystem adapter with atomic bounded streaming and size enforcement; HTTP streaming, immutable versions, tenant isolation, soft deletion, and retention cleanup. |
| Durable task submission and execution | PostgreSQL queue, idempotency, cancellation, attempts, leases, retry, platform/harness target separation; real worker execution/retry; bounded worker shutdown; expired lease and abandoned-attempt recovery; optional organization-scoped worker claim/recovery. |
| Transactional outbox | Caller-transaction append; delivery retry/backoff; expired lease reclaim; stale-token fencing; rollback behavior; terminal failure; inbox deduplication; delivered/failed/inbox retention cleanup. |
| Harness execution boundary | Platform worker claim/recovery and handler registration remain platform-only; tests verify harness tasks are not claimed or recovered; static checks prevent worker-to-harness-runtime imports and API-lifespan ownership of worker/dispatcher processes. |
| Health and observability | Liveness/readiness HTTP checks against the database; metrics endpoint bearer authentication; request correlation and privacy-safe request logging; metrics labels and sensitive-field filtering unit coverage. |
| Backup and restore | Custom-format PostgreSQL backup, checksum/manifest verification, explicit-target restore, CI round-trip marker check, and operator runbook covering artifact/key recovery boundaries. |
| Architecture boundaries | Static dependency-layer checks prevent core-to-outer-layer, infrastructure-to-API/bootstrap/subsystem, and subsystem-to-API/bootstrap imports; platform/harness execution ownership is separately guarded. |

## 3. Added reconciliation evidence

The reconciliation adds these focused acceptance suites:

- `tests/integration/test_application_lifecycle_acceptance.py`
- `tests/integration/test_audit_acceptance.py`
- `tests/integration/test_auth_throttle_acceptance.py`
- `tests/integration/test_authorization_api_acceptance.py`
- `tests/integration/test_metrics_security_acceptance.py`
- `tests/integration/test_mfa_disable_acceptance.py`
- `tests/integration/test_outbox_recovery_acceptance.py`
- `tests/integration/test_password_reset_acceptance.py`
- `tests/integration/test_session_expiry_acceptance.py`
- `tests/integration/test_storage_api_acceptance.py`
- `tests/integration/test_task_worker_acceptance.py`
- `tests/architecture/test_execution_boundaries.py`

The CI workflow now validates data preservation during schema upgrades, not only an empty-database migration. The PostgreSQL backup/restore runbook is at `docs/operations/POSTGRES_BACKUP_RESTORE.md`.

## 4. Remaining operational and engineering follow-ups

These items are not represented as passed merely because the automated suite is green:

1. **Coordinated production recovery:** rehearse PostgreSQL plus artifact-filesystem restore and compatible encryption/signing-key recovery in a deployment-representative environment; define and verify operational RTO/RPO. CI proves the database script round trip, not a production disaster-recovery exercise.
2. **Artifact transaction compensation:** add an explicit test and recovery behavior for a filesystem artifact write whose enclosing database transaction later rolls back or fails at commit. Atomic file writes and service-level pre-commit cleanup are covered; outer-transaction compensation is not yet demonstrated.
3. **Audit completeness:** continue expanding event-coverage and redaction assertions for service-credential lifecycle, secret access, artifact access, and worker/outbox administrative actions. Current evidence covers authentication and role lifecycle, not every security-sensitive operation.
4. **Telemetry deployment integration:** verify OTLP export, collector outage behavior, and production metrics scrape configuration in a deployment environment. The endpoint's configured bearer gate is covered by HTTP acceptance.
5. **Broader subsystem ownership:** add deeper static or contract checks for persistence ownership and transaction boundaries. Current AST tests enforce package layering and the platform/harness execution boundary, but the repository still centralizes ORM models in the infrastructure database package.

Items 1 and 4 require deployment infrastructure and operator participation; they cannot be truthfully certified by a repository-only CI run. Items 2, 3, and 5 remain engineering follow-ups and should be tracked before treating the platform as operationally complete.

## 5. Architectural boundaries

The following phase boundaries are intentional and remain unchanged:

- **Platform orchestration vs. harness orchestration:** Zentronic owns platform identity, authorization, task submission, durable task state, worker supervision, and platform-level coordination. A harness retains ownership of its internal agent loops, tools, memory, and internal execution decisions.
- **Phase 1 vs. Phase 2:** Phase 1 delivers durable task, worker, lease, retry, and outbox infrastructure. Native Workflow definitions, workflow state, graph execution, scheduling, and workflow orchestration belong to Phase 2.
- **Phase 1 vs. Phase 5:** Phase 1 delivers the OCI-compatible runtime contract and harness identity/delegation boundary. Actual isolated harness provisioning and execution belong to Phase 5. A platform worker must not execute a harness-targeted task inside the platform process.
- **Identity separation:** Human, service, harness, worker, workflow, component, and node identities are distinct. Authority must be explicitly delegated; no identity inherits a user's permissions implicitly.
- **Local-first operation:** Normal self-hosted operation must not require a Zentronic-hosted identity, security, or orchestration service.

## 6. Completion rule

The automated Phase 1 acceptance suite is green. Final Phase 1 sign-off must still account for the operational and engineering follow-ups in §4. Any item intentionally deferred must be explicitly recorded in the governing specification or deployment plan, rather than silently treated as complete.

A green CI run is necessary but not sufficient. The final handoff must include the verified dependency/install procedure, migration and deployment instructions, interface contracts, acceptance-test results, backup/restore evidence, audit findings, and known operational limitations.
