# Phase 1 Implementation and Acceptance Status

**Status: In progress — Phase 1 is not yet accepted.**  
**Source of truth:** current `main` branch.  
**Last audited baseline:** `d0b3d21520e914836d4a17ba6865150f512d0914`.  
**Current-main CI evidence:** [Run #46344163879](https://github.com/saviornt/Zentronic/actions/runs/46344163879) — passed.

This is an implementation and acceptance evidence register. It does not replace the authoritative requirements in `docs/development/01_Platform_Foundation.md`, the Architecture Baseline, or the owning specifications. A capability is not accepted merely because source code or a database schema exists. The detailed post-merge audit is recorded in `docs/development/PHASE_1_POST_MERGE_AUDIT.md`.

## 1. Implementation present on main

- **Engineering foundation:** Python 3.14+ package, Pydantic Settings, Ruff, pytest, mypy, Bandit, pip-audit, Gitleaks, Dependency Review, Trivy, committed `uv.lock`, and locked CI installation.
- **Application lifecycle:** FastAPI factory, lifespan-managed dependency container, subsystem registry, dependency validation, request correlation, health/readiness routes, and standard API error handling.
- **Persistence:** SQLAlchemy async PostgreSQL infrastructure and Alembic migration chain for identity, authorization, audit, secrets, artifacts, tasks, attempts, and event delivery state.
- **Human identity:** Argon2id password hashing, local login, generic invalid-credential responses, digest-only opaque sessions, cookie security settings, CSRF validation, session expiry/rotation/revocation, password recovery, and audit events.
- **MFA and abuse prevention:** Encrypted TOTP enrollment and verification, replay prevention, single-use recovery codes, privileged-account enrollment enforcement, and PostgreSQL-backed shared authentication throttling.
- **Service identity:** Separate service principals, digest-only client credentials, HTTP client-credential token exchange, scoped short-lived JWT issuance/verification, shared throttling, credential rotation/revocation, and active-identity checks.
- **Authorization:** Persisted organization-scoped roles, permissions, membership-role assignments, subject grants, deny-by-default policy evaluation, and service-layer authorization checks.
- **Secrets:** AES-256-GCM encrypted local secret material, context binding, key identifiers, keyring-based decryption, rotation helpers, organization-scoped authorization, and access auditing.
- **Storage:** Filesystem adapter, bounded/atomic streaming, artifact metadata and versions, organization-scoped authorization, and soft-delete/retention support.
- **Durable execution:** PostgreSQL task submission, idempotency, explicit initiator/delegation metadata, leases, retries, cancellation, attempt records, supervised platform worker process, and bounded shutdown behavior.
- **Events:** Transactional outbox, leased dispatcher, at-least-once delivery, per-consumer inbox deduplication, retry, retention helpers, and encrypted password-reset event payload handling.
- **Operations:** Docker Compose PostgreSQL topology, key-generation and rotation entrypoints, maintenance process, and PostgreSQL backup/restore scripts.
- **Observability:** Structured request logs, metrics hooks, optional OTLP tracing exporter, and sensitive-field filtering in task payloads.

These bullets describe implementation present on `main`; they do not imply that every lifecycle, failure mode, security property, or operational procedure has passed acceptance testing.

## 2. Acceptance evidence register

| Acceptance area | Evidence currently present | Remaining acceptance work |
|---|---|---|
| Reproducible installation and quality | Current-main CI run #46344163879 passed locked installation, formatting, lint, strict typing, tests, Bandit, pip-audit, and configured security jobs. | Retain this exact-main evidence; revalidate after subsequent changes. |
| Application startup/shutdown | Factory and lifespan implementation; application construction and registry unit tests. | Integration coverage for startup, mandatory dependency failure, partial-startup cleanup, readiness transition, and bounded shutdown. |
| Subsystem registration | Dependency graph ordering, cycle/missing-dependency checks, reverse stop and cleanup implementation. | Lifespan-level dependency-order and failure-cleanup acceptance evidence. |
| PostgreSQL and migrations | Async engine, Alembic migration chain, and CI migration upgrade. | Migration upgrade/recovery and persistence-across-restart acceptance tests. |
| Local authentication and sessions | HTTP coverage for generic failure, cookie flags, CSRF, privileged MFA enrollment, logout, and recovery-code use; session rotation integration coverage. | HTTP expiry/rotation/revocation matrix and end-to-end password-reset delivery, consumption, expiry, replay, and throttling. |
| MFA and abuse prevention | TOTP replay rejection, encrypted persistence, one-time recovery codes, and shared throttle state across service instances. | HTTP-level throttle/lockout and throttle expiry/boundary coverage. |
| Service identity and API tokens | HTTP coverage for digest-only credentials, exchange, scoped token, task submission, rotation, and revocation. | Wrong-scope, inactive/revoked identity, cross-organization, and resource-owner denial matrix. |
| Authorization and tenant isolation | PostgreSQL coverage for organization-scoped role membership, role removal, and direct-grant tenant isolation. | API role/grant administration, deny/revocation, service-principal tenant boundary, and resource ownership matrix. |
| Audit | Transactional audit service and security-sensitive call sites. | Required event coverage, committed persistence, redaction, and failure behavior through integration tests. |
| Secrets | PostgreSQL coverage for CRUD, ciphertext-at-rest, and tenant denial. | Old/new keyring rotation and recovery plus audit verification. |
| Artifact storage | PostgreSQL coverage for streamed content, versions, tenant denial, and soft deletion. | HTTP-level response/authorization and retention-cleanup coverage. |
| Durable task execution | Queue integration for idempotency, cancellation, and platform/harness claim/recovery separation; worker implementation exists. | Real supervised worker execution, success/failure attempts, retry, lease expiry/crash recovery, heartbeat loss, and graceful shutdown. |
| Harness execution boundary | Platform queue claim/recovery excludes harness tasks; handler registration rejects harness targets. | Worker-level regression for legacy/corrupt harness-targeted queue state. Actual isolated harness execution remains Phase 5. |
| Transactional outbox | PostgreSQL coverage for retry, delivery, and per-consumer deduplication; implementation includes leases, fencing, and retention helpers. | Expired-lease recovery, stale fencing, transaction rollback, terminal failure, and retention coverage. |
| Health and observability | Health/readiness routes, metrics, structured logs, optional tracing. | Dependency-backed readiness, metrics authentication, telemetry export, and sensitive-data redaction acceptance. |
| Backup and restore | CI performs custom-format backup, restores to a separate database, and verifies a restored marker record. | Operational restore runbook with recovery assumptions and post-restore checks. |
| Architecture boundaries | Modular packages and explicit service contracts. | Automated forbidden-import, data ownership, transaction-boundary, and platform/harness separation tests. |

## 3. Architectural boundaries

- **Platform orchestration vs. harness orchestration:** Zentronic owns platform identity, authorization, task submission, durable task state, worker supervision, and platform-level coordination. A harness retains ownership of its internal agent loops, tools, memory, and internal execution decisions.
- **Phase 1 vs. Phase 2:** Phase 1 delivers durable task, worker, lease, retry, and outbox infrastructure. Native Workflow definitions, workflow state, graph execution, scheduling, and workflow orchestration belong to Phase 2.
- **Phase 1 vs. Phase 5:** Phase 1 delivers the OCI-compatible runtime contract and harness identity/delegation boundary. Actual isolated harness provisioning and execution belong to Phase 5. A platform worker must not execute a harness-targeted task inside the platform process.
- **Identity separation:** Human, service, harness, worker, workflow, component, and node identities are distinct. Authority must be explicitly delegated; no identity inherits a user's permissions implicitly.
- **Local-first operation:** Normal self-hosted operation must not require a Zentronic-hosted identity, security, or orchestration service.

## 4. Current blocking work

The open findings are tracked by ID in `docs/development/PHASE_1_POST_MERGE_AUDIT.md`. They include lifecycle/migration acceptance, password recovery and authorization negative cases, audit and key-rotation verification, artifact API/retention, real worker/outbox failure testing, readiness/observability, architecture tests, and the restore runbook.

## 5. Completion rule

Phase 1 is complete only when every applicable acceptance criterion in `docs/development/01_Platform_Foundation.md` has implementation evidence and repeatable validation evidence. Any deliberately deferred capability must be identified as out of scope by the governing specifications, not silently treated as complete.

A green CI run is necessary but not sufficient. The final Phase 1 handoff must include verified dependency/install procedures, migration and deployment instructions, interface contracts, acceptance-test results, backup/restore evidence, audit findings, and known limitations.
