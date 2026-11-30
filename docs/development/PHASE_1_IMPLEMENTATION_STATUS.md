# Phase 1 Implementation and Acceptance Status

**Status: In progress — Phase 1 is not yet accepted.**  
**Source of truth:** current `main` branch.  
**Last audited baseline:** `d0b3d21520e914836d4a17ba6865150f512d0914`.  
**Current-main CI evidence:** [Run #46344163879](https://github.com/saviornt/Zentronic/actions/runs/46344163879) — passed.  
**Post-merge remediation CI:** [Run #46351671047](https://github.com/saviornt/Zentronic/actions/runs/46351671047) — passed (55 tests). **Latest PR #10 acceptance CI:** [Run #46364577912](https://github.com/saviornt/Zentronic/actions/runs/46364577912) — passed (103 tests, no SQLAlchemy connection-cleanup warning); [PR-event CI #46364583028](https://github.com/saviornt/Zentronic/actions/runs/46364583028) also passed. **PR #11 audit-integrity CI:** [Run #46364788832](https://github.com/saviornt/Zentronic/actions/runs/46364788832) — passed (105 tests); [PR-event CI #46364794804](https://github.com/saviornt/Zentronic/actions/runs/46364794804) also passed.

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
| Application startup/shutdown | Lifespan acceptance covers readiness transitions, mandatory database failure, telemetry/engine cleanup, subsystem initialization failure, and cleanup after registry shutdown errors; registry tests verify reverse-order cleanup after an individual stop failure, preservation of startup plus rollback errors, and registered subsystem health; CI #46360449999 passed (82 tests). | Additional real application subsystem health and shutdown-failure observability scenarios. |
| Subsystem registration | Dependency graph ordering, cycle/missing-dependency checks, reverse stop and cleanup implementation. | Lifespan-level dependency-order and failure-cleanup acceptance evidence. |
| PostgreSQL and migrations | Async engine, Alembic migration chain, CI migration upgrade, and PostgreSQL acceptance that committed records survive database-engine recreation; CI #46356163548 passed (70 tests). | Migration failure/recovery and upgrade-from-supported-older-schema matrix. |
| Local authentication and sessions | HTTP coverage for generic failure, cookie flags, CSRF, privileged MFA enrollment, logout, recovery-code use, encrypted password-reset delivery, one-time completion, session revocation, password replacement, replay rejection, generic unknown-account response, idle-session expiry, reset-token expiry, request/completion throttle boundaries and window expiry, revoke-others, session rotation, and absolute-expiry enforcement; CI #46356163548 passed (70 tests). | Production SMTP delivery and deployment-specific policy tuning; one SQLAlchemy connection-cleanup warning remains in reset-completion throttle acceptance. |
| MFA and abuse prevention | TOTP replay rejection, encrypted persistence, one-time recovery codes, shared throttle state, and HTTP-level lockout/window recovery; CI #46356163548 passed (70 tests). | Cross-worker abuse scenarios and operator alerting/response. |
| Service identity and API tokens | HTTP coverage for digest-only credentials, exchange, scoped task submission, rotation, immediate revocation, insufficient-scope rejection, and cross-tenant task-read denial; CI #46356163548 passed (70 tests). | Broader service-principal resource ownership and cross-organization matrix. |
| Authorization and tenant isolation | PostgreSQL coverage for organization-scoped role membership, role removal, and direct-grant tenant isolation; HTTP acceptance verifies non-admin organization-role access and cross-tenant secret reads are denied, with persisted request-correlated audit events; CI #46359373138 passed (77 tests). | Broader role/grant administration and revocation matrix, service-principal tenant boundary, and resource ownership matrix. |
| Audit | PostgreSQL acceptance verifies committed persistence, rollback atomicity, fail-closed behavior, SHA-256 hash-chain integrity, and rejection of UPDATE/DELETE; migration backfills existing audit rows and database triggers reject UPDATE/DELETE/TRUNCATE; writer serializes concurrent appends with a transaction-scoped advisory lock; PR #11 CI #46364788832 passed (105 tests). | Remaining denied-event coverage across subsystems; external signed checkpoints, retention, and export remain open. Hash chaining does not protect against a database superuser rewriting the entire chain. |
| Secrets | PostgreSQL coverage for CRUD, ciphertext-at-rest, tenant denial, and old/new keyring rotation with audit-event verification; CI #46356163548 passed (70 tests). | Missing-old-key recovery and operational key backup/restore drills remain open. |
| Artifact storage | PostgreSQL coverage for streamed content, versions, tenant denial, soft deletion, permanent retention cleanup, and audit events for create/version/read/delete/purge; HTTP acceptance covers upload/download, versions, CSRF mutations, and cross-tenant denial; CI #46359721823 passed (77 tests). | Multipart/large-stream limits and broader ownership/resource-policy matrix. |
| Durable task execution | Queue integration for idempotency, cancellation, and platform/harness separation; worker acceptance covers handler success/failure, attempts, retry, handler-type isolation, bounded shutdown, expired-lease recovery, heartbeat lease loss, cancellation, stale-worker fencing, and replacement-worker recovery of a running attempt left by a vanished process; CI #46360449999 passed (82 tests). | Multi-process contention/restart matrix and real process-kill integration. |
| Harness execution boundary | Platform queue claim/recovery excludes harness tasks; handler registration rejects harness targets; new AST architecture checks enforce platform-only imports and queue/handler/model constraints. | Worker-level regression for legacy/corrupt harness-targeted queue state. Actual isolated harness execution remains Phase 5. |
| Transactional outbox | PostgreSQL coverage for retry, delivery, per-consumer deduplication, expired-lease recovery, stale fencing, rollback, terminal failure, retention, concurrent dispatcher lease exclusivity, and inbox-handler rollback; CI #46356163548 passed (70 tests). | External transport guarantees and production broker integration. |
| Health and observability | Lifecycle tests verify database-backed readiness; metrics tests verify bearer authentication and no-store responses; middleware tests verify credentials and payloads do not enter logs or span attributes; CI #46356163548 passed (70 tests). | OTLP exporter delivery/flush behavior and real metrics scrape integration remain open. |
| Backup and restore | CI performs custom-format backup, restores to a separate database, and verifies a restored marker record; `POSTGRES_BACKUP_RESTORE_RUNBOOK.md` documents operator steps, encryption-key recovery, and post-restore validation. | Deployment owner must define RPO/RTO, retention, access controls, and periodic full-environment restore drills. |
| Architecture boundaries | Modular packages and explicit service contracts; `tests/architecture/test_platform_harness_boundary.py` enforces key platform/harness boundaries; CI #46356163548 passed (70 tests). | Expand automated checks to subsystem import ownership, DB/table ownership, and transaction boundaries. |

## 3. Architectural boundaries

- **Platform orchestration vs. harness orchestration:** Zentronic owns platform identity, authorization, task submission, durable task state, worker supervision, and platform-level coordination. A harness retains ownership of its internal agent loops, tools, memory, and internal execution decisions.
- **Phase 1 vs. Phase 2:** Phase 1 delivers durable task, worker, lease, retry, and outbox infrastructure. Native Workflow definitions, workflow state, graph execution, scheduling, and workflow orchestration belong to Phase 2.
- **Phase 1 vs. Phase 5:** Phase 1 delivers the OCI-compatible runtime contract and harness identity/delegation boundary. Actual isolated harness provisioning and execution belong to Phase 5. A platform worker must not execute a harness-targeted task inside the platform process.
- **Identity separation:** Human, service, harness, worker, workflow, component, and node identities are distinct. Authority must be explicitly delegated; no identity inherits a user's permissions implicitly.
- **Local-first operation:** Normal self-hosted operation must not require a Zentronic-hosted identity, security, or orchestration service.

## 4. Current blocking work

The open findings are tracked by ID in `docs/development/PHASE_1_POST_MERGE_AUDIT.md`. Current PR #10 CI passes 82 tests, including shutdown-failure cleanup, registry health, process-loss lease recovery, audit denial persistence, and secret/artifact lifecycle auditing. Remaining gaps include migration upgrade/recovery matrices, broader authorization and service-principal ownership tests, audit tamper evidence/retention/export, missing-old-key recovery, large-stream limits, multi-process worker contention, legacy queue-state injection, OTLP delivery, real metrics scraping, and expanded architecture checks.

## 5. Completion rule

Phase 1 is complete only when every applicable acceptance criterion in `docs/development/01_Platform_Foundation.md` has implementation evidence and repeatable validation evidence. Any deliberately deferred capability must be identified as out of scope by the governing specifications, not silently treated as complete.

A green CI run is necessary but not sufficient. The final Phase 1 handoff must include verified dependency/install procedures, migration and deployment instructions, interface contracts, acceptance-test results, backup/restore evidence, audit findings, and known limitations.
