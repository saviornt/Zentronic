# Phase 1 Implementation and Acceptance Status

**Status: In progress — Phase 1 is not yet accepted.**

This document is an implementation snapshot and acceptance evidence register. It does not replace the authoritative requirements in `docs/development/01_Platform_Foundation.md`, the Architecture Baseline, or the owning specifications. A capability is not accepted merely because its source code or database schema exists.

## 1. Implementation present in the repository

The Phase 1 branch currently contains the following implementation areas:

- **Engineering foundation:** Python 3.14+ package, Pydantic Settings, Ruff, pytest, mypy configuration, Bandit, pip-audit, Gitleaks, Dependency Review, and Trivy workflows.
- **Application lifecycle:** FastAPI factory, lifespan-managed dependency container, subsystem registry, dependency validation, request correlation, health/readiness routes, and standard API error handling.
- **Persistence:** SQLAlchemy async PostgreSQL infrastructure and Alembic migration chain for identity, authorization, audit, secrets, artifacts, tasks, attempts, and event delivery state.
- **Human identity:** Argon2id password hashing, local login, generic invalid-credential responses, digest-only opaque sessions, cookie security settings, CSRF validation, session expiry/rotation/revocation, password recovery, and audit events.
- **MFA and abuse prevention:** Encrypted TOTP enrollment and verification, replay prevention, single-use recovery codes, privileged-account enrollment enforcement, and PostgreSQL-backed shared authentication throttling.
- **Service identity:** Separate service principals, digest-only client credentials, HTTP client-credential token exchange, scoped short-lived JWT issuance/verification, shared throttling, credential rotation/revocation, and active-identity checks.
- **Authorization:** Persisted organization-scoped roles, permissions, membership-role assignments, subject grants, deny-by-default policy evaluation, and service-layer authorization checks.
- **Secrets:** AES-256-GCM encrypted local secret material, context binding, key identifiers, keyring-based decryption, rotation helpers, organization-scoped authorization, and access auditing.
- **Storage:** Filesystem adapter, bounded/atomic streaming, artifact metadata and versions, organization-scoped authorization, and soft-delete/retention support.
- **Durable execution:** PostgreSQL task submission, idempotency, explicit initiator/delegation metadata, leases, retries, cancellation, attempt records, supervised platform worker process, and bounded shutdown behavior.
- **Events:** Transactional outbox, leased dispatcher, at-least-once delivery, per-consumer inbox deduplication, retry, retention, and encrypted password-reset event payload handling.
- **Operations:** Docker Compose PostgreSQL topology, key-generation and rotation entrypoints, maintenance process, and PostgreSQL backup/restore scripts.
- **Observability:** Structured request logs, metrics hooks, optional OTLP tracing exporter, and sensitive-field filtering in task payloads.

These bullets describe code that exists. They do not imply that every lifecycle, failure mode, security property, or operational procedure has passed acceptance testing.

## 2. Acceptance evidence register

| Acceptance area | Current evidence | Remaining acceptance work |
|---|---|---|
| Reproducible installation | A committed `uv.lock` is generated from `pyproject.toml`; CI installs with `uv sync --locked` and runs tools with `uv run --locked`. A lock-refresh workflow opens a reviewable PR when dependency declarations change. | Verify the locked install on the final PR head and retain the successful CI run. |
| Quality gates | Ruff, pytest, mypy, Bandit, and pip-audit are configured. | Verify the new non-mutating formatter and strict typing gates pass on the current PR head; retain the exact run as evidence. |
| Application startup/shutdown | Factory and lifespan implementation; application construction tests. | Add integration coverage for successful startup, mandatory dependency failure, partial-startup cleanup, and bounded shutdown. |
| Subsystem registration | Registry and unit tests exist. | Add dependency-order and failure-cleanup acceptance evidence at application lifespan level. |
| PostgreSQL and migrations | Async engine, Alembic migrations, and CI migration upgrade. | Add migration upgrade/recovery coverage and persistence-across-restart evidence. |
| Local authentication and sessions | HTTP routes and identity/session service implementation. | Run and retain end-to-end evidence for login, generic failure, cookies, CSRF, expiry, rotation, logout, and revocation. |
| MFA and account recovery | MFA lifecycle integration tests and HTTP acceptance coverage for privileged enrollment, CSRF, and one-time recovery-code use. | Complete end-to-end password-reset delivery, replay, recovery, and abuse-throttle acceptance. |
| Service identity and API tokens | Separate service identity lifecycle, one-time credential creation/rotation, HTTP token exchange, shared throttling, scoped JWT validation, and revocation. An HTTP acceptance test covers exchange, task submission, rotation, and immediate identity revocation. | Verify the new HTTP acceptance test on the final PR head and add broader negative-scope and cross-tenant cases. |
| Authorization and tenant isolation | Persisted authorization implementation and organization-scoped integration test. | Expand positive/negative service and HTTP tests for role administration, direct grants, revocation, resource ownership, and cross-tenant denial. |
| Audit | Transactional audit service and calls from security-sensitive operations. | Verify required event coverage, persistence, redaction, and failure behavior through integration tests. |
| Secrets | Encryption unit tests, MFA encrypted persistence, and a new PostgreSQL acceptance test for secret create/read/update/delete, ciphertext-at-rest, and tenant denial. | Verify the new acceptance test and add key-rotation recovery and audit verification. |
| Artifact storage | Filesystem streaming/size-limit unit tests and a new PostgreSQL acceptance test for tenant isolation, streamed content, immutable versions, and soft deletion. | Verify the new acceptance test and add API-level response/authorization and retention-cleanup coverage. |
| Durable task submission | PostgreSQL idempotency and cancellation integration tests. | Add actual supervised worker integration tests for execution, retry, lease expiry, crash recovery, and graceful shutdown. |
| Harness execution boundary | Harness identity/registration and explicit task delegation are represented. | Harness-targeted tasks must remain outside the platform worker. Actual isolated harness execution is deferred to Phase 5; test that platform workers neither claim nor recover harness leases. |
| Transactional outbox | New PostgreSQL integration tests cover retry/backoff, successful delivery, and per-consumer inbox deduplication. | Verify the new tests and add expired-lease recovery, stale lease fencing, transactional rollback, and retention coverage. |
| Health and observability | Health/readiness routes, metrics, logging, and optional tracing implementation exist. | Verify readiness against actual dependencies, metrics authentication, telemetry export, and sensitive-data redaction. |
| Backup and restore | PostgreSQL backup, restore, and verification scripts exist; CI now creates a marker record, performs a custom-format backup, restores into a separate database, and checks the restored marker. | Verify the new end-to-end CI demonstration and document the operational restore runbook. |
| Architecture boundaries | Modular packages and explicit service contracts exist. | **Open:** add automated architecture checks for subsystem ownership, forbidden imports, transaction boundaries, and platform/harness execution separation. |

## 3. Current blocking work

Phase 1 remains open until the following work is implemented and verified:

1. Verify the committed lockfile and locked CI installation on the final PR head.
2. Make the CI quality gates verify committed formatting and strict typing without mutating the checkout or suppressing real errors.
3. Complete HTTP-level acceptance tests for authentication, MFA, password recovery, service identity, and authorization; service-level acceptance tests now cover encrypted secrets and tenant-scoped artifacts.
4. Add integration/failure-injection tests for actual worker execution, lease recovery, outbox dispatch, retry, deduplication, and bounded shutdown.
5. Demonstrate PostgreSQL backup and restore, including validation of restored records.
6. Add architecture tests for subsystem ownership and security boundaries.
7. Reconcile this document with the final test evidence after each remediation cycle; do not mark an item complete based on implementation presence alone.

## 4. Architectural boundaries

The following phase boundaries are intentional and must remain explicit:

- **Platform orchestration vs. harness orchestration:** Zentronic owns platform identity, authorization, task submission, durable task state, worker supervision, and platform-level coordination. A harness retains ownership of its internal agent loops, tools, memory, and internal execution decisions.
- **Phase 1 vs. Phase 2:** Phase 1 delivers durable task, worker, lease, retry, and outbox infrastructure. Native Workflow definitions, workflow state, graph execution, scheduling, and workflow orchestration belong to Phase 2.
- **Phase 1 vs. Phase 5:** Phase 1 delivers the OCI-compatible runtime contract and harness identity/delegation boundary. Actual isolated harness provisioning and execution belong to Phase 5. A platform worker must not execute a harness-targeted task inside the platform process.
- **Identity separation:** Human, service, harness, worker, workflow, component, and node identities are distinct. Authority must be explicitly delegated; no identity inherits a user's permissions implicitly.
- **Local-first operation:** Normal self-hosted operation must not require a Zentronic-hosted identity, security, or orchestration service.

## 5. Completion rule

Phase 1 is complete only when every applicable acceptance criterion in `docs/development/01_Platform_Foundation.md` has implementation evidence and repeatable validation evidence. Any deliberately deferred capability must be identified as out of scope by the governing specifications, not silently treated as complete.

A green CI run is necessary but not sufficient. The final Phase 1 handoff must include the verified dependency/install procedure, migration and deployment instructions, interface contracts, acceptance-test results, backup/restore evidence, audit findings, and known limitations.
