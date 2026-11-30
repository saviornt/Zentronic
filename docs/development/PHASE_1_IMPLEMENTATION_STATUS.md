# Phase 1 Implementation and Acceptance Status

**Status: In progress — Phase 1 is not yet accepted.**

This register reconciles implementation and test evidence on `main` with the Phase 1 requirements in `docs/development/01_Platform_Foundation.md`, the Architecture Baseline, and the owning specifications. It distinguishes code presence, automated test coverage, and verified CI results. A capability is not accepted merely because its implementation or a test file exists.

## 1. Audit baseline

- **Audited baseline:** `main` at `d0b3d21520e914836d4a17ba6865150f512d0914`.
- **Baseline CI:** [CI run 46344163879](https://github.com/saviornt/Zentronic/actions/runs/46344163879) completed successfully.
- **Verified in that run:** locked dependency installation, Python compilation, Ruff formatting and lint, strict mypy, Alembic migrations, PostgreSQL backup/restore marker verification, test suite, Bandit, dependency audit, secret detection, and Trivy repository security analysis.
- **Important limitation:** the baseline CI result predates the additional acceptance tests on the reconciliation branch. Those tests require a fresh successful run on the final PR head before they count as verified evidence.

## 2. Acceptance evidence register

| Acceptance area | Implementation and evidence present | Remaining work |
|---|---|---|
| Reproducible installation and quality gates | Committed `uv.lock`; locked CI install; non-mutating Ruff format check; Ruff, strict mypy, pytest, Bandit, pip-audit, Gitleaks, Trivy, and dependency review workflows. Baseline CI passed. | Re-run on the final reconciliation PR head and retain that run as evidence. |
| Application bootstrap and lifecycle | FastAPI factory, typed settings, lifespan-owned container, mandatory database connection check, registry dependency ordering/cycle detection, reverse-order cleanup. A registry startup-failure cleanup test is added in this reconciliation. | Verify the new test; add full application-lifespan tests for successful start/stop, database/startup failure cleanup, readiness transition, and bounded process shutdown. |
| PostgreSQL and migrations | Async SQLAlchemy engine/session factory; Alembic migration chain; CI migration upgrade; backup/restore script round trip. | Add data-preserving migration upgrade/recovery coverage and explicit persistence-across-application-restart evidence. |
| Local authentication and sessions | Argon2id password hashing; generic login failure; opaque digest-only sessions; secure cookie flags; CSRF; session rotation/expiry service coverage; logout and revocation. HTTP acceptance covers login, CSRF, privileged MFA enrollment, and recovery-code single use. | Add/verify HTTP session expiry and rotation/revocation cases, plus password-reset delivery and completion acceptance added in this reconciliation. |
| MFA and abuse prevention | Encrypted TOTP persistence, replay watermark, single-use recovery codes, privileged enrollment enforcement, and PostgreSQL-backed shared throttling. Integration tests cover replay and shared throttle state. | Verify password-reset HTTP test; add HTTP TOTP challenge/replay/disable and explicit lockout/429 behavior coverage. |
| Password recovery | Digest-only expiring tokens, prior-token invalidation, encrypted outbox delivery payload, SMTP transport, password replacement, and session revocation. | New HTTP acceptance test covers generic account-existence response, encrypted outbox token, digest persistence, one-time consumption, session revocation, and replacement-password login. Must pass on the PR head; add expiry and delivery-failure cases. |
| Service identity and API tokens | Separate service principals; digest-only client credentials; short-lived scoped JWT exchange; shared throttling; credential rotation/revocation. HTTP acceptance covers exchange, task submission, rotation, and immediate identity revocation. | Add negative scope, cross-tenant, and explicit HTTP throttling cases; verify the existing acceptance test on the reconciliation PR head. |
| Authorization and tenant isolation | Persisted organization-scoped grants and policy checks; service-level secret/artifact tenant-denial coverage; service-identity HTTP authorization. New HTTP storage acceptance covers authorized operations and cross-tenant denial. | Add negative authorization and revocation tests for role/grant administration and other protected resources; verify the new HTTP test. |
| Audit | Transactional audit writer and calls from authentication, authorization, secret, and other security-sensitive paths. | Add integration evidence for event persistence, required event coverage, sensitive-value redaction, transaction rollback, and audit failure behavior. |
| Secrets | AES-256-GCM encrypted local storage, context binding, key identifiers/keyring decryption, rotation helpers, organization authorization, and service-level ciphertext/tenant tests. New HTTP test covers create/read/update/delete and cross-tenant denial. | Verify HTTP test; add key-rotation/recovery acceptance and audit verification. |
| Artifact storage | Filesystem adapter, bounded streaming, metadata/versioning, soft delete, and service-level tenant isolation. New HTTP test covers streaming, immutable versions, and cross-tenant denial. | Verify HTTP test; exercise retention cleanup and storage/database failure compensation. |
| Durable task submission and execution | PostgreSQL queue, idempotency, cancellation, attempts, leases, retries, and platform/harness target separation. Existing integration coverage verifies idempotency, cancellation, and that platform workers do not claim or recover harness tasks. New worker test exercises handler execution, durable attempt history, and retry. | Verify worker test; add crash/expired-lease recovery, cancellation during active execution, heartbeat loss, and graceful-shutdown acceptance. |
| Transactional outbox | Caller-transaction append, leased dispatcher, retry/backoff, stale-token fencing, inbox deduplication, and retention helpers. Existing tests cover retry/delivery and per-consumer deduplication. New tests cover transaction rollback, expired lease reclaim, and stale-dispatcher fencing. | Verify new tests; add terminal failure and retention cleanup acceptance, including inbox-marker retention. |
| Harness execution boundary | Harness identity/delegation metadata exists. Phase 1 worker claim/recovery and handler registration are platform-only; integration coverage checks harness tasks are not claimed or recovered. New static checks prevent platform worker imports of harness runtime and API lifespan ownership of worker/dispatcher processes. | Verify architecture tests and preserve this boundary as Phase 5 adds isolated harness execution. |
| Health and observability | Liveness/readiness routes, structured request logs, metrics hooks, optional OTLP tracing, and task payload sensitive-field filtering. | Verify readiness against live dependencies, metrics endpoint protection, telemetry export, correlation, and sensitive-data redaction. |
| Backup and restore | Custom-format PostgreSQL backup, checksum/manifest verification, explicit-target restore, and CI restore marker check passed on baseline. An operator runbook is added in this reconciliation. | Verify runbook against the scripts; rehearse restore with representative deployment data and coordinated artifact/key recovery. CI alone does not establish production RTO/RPO. |
| Architecture boundaries | Modular packages, service contracts, platform/harness separation. New AST guardrails cover worker/runtime imports and prohibit API lifespan from owning worker/dispatcher processes. | Broader subsystem ownership, forbidden cross-subsystem persistence access, transaction boundaries, and dependency-layer checks remain open. |

## 3. Reconciliation changes under review

The current reconciliation branch adds acceptance coverage for:

1. Password-reset request and completion through HTTP, including encrypted outbox payload, digest-only token persistence, one-time use, session revocation, and replacement-password login.
2. Real PostgreSQL-backed platform worker execution, failed-attempt persistence, retry, and successful completion.
3. Outbox transactional rollback, expired lease reclaim, and stale dispatcher fencing.
4. Secret and artifact HTTP contracts, CSRF, streaming/versioning, and cross-tenant denial.
5. Subsystem registry cleanup when startup fails.
6. Static platform/harness execution-boundary guardrails.
7. A PostgreSQL backup/restore operator runbook.

These are proposed evidence additions until the full CI workflow passes on the final PR head.

## 4. Blocking acceptance work

Phase 1 remains open while any applicable item below lacks repeatable evidence:

1. Complete application-lifespan and shutdown failure-path acceptance.
2. Verify migration upgrade/data preservation and persistence across application restart.
3. Complete HTTP-level MFA challenge/replay/disable and authentication throttle coverage.
4. Complete negative-scope and cross-tenant service-identity tests.
5. Verify audit persistence, coverage, redaction, and transaction semantics.
6. Verify secret key rotation/recovery and artifact retention/compensation.
7. Exercise worker crash recovery, lease expiry, heartbeat loss, cancellation, and bounded shutdown.
8. Exercise outbox terminal failure and retention cleanup.
9. Verify live readiness, metrics protection, tracing, and sensitive-data redaction.
10. Add broader architecture checks for subsystem ownership and persistence boundaries.
11. Re-run the entire CI/security/backup-restore suite on the final reconciliation PR head and review the results.

## 5. Architectural boundaries

The following phase boundaries are intentional:

- **Platform orchestration vs. harness orchestration:** Zentronic owns platform identity, authorization, task submission, durable task state, worker supervision, and platform-level coordination. A harness retains ownership of its internal agent loops, tools, memory, and internal execution decisions.
- **Phase 1 vs. Phase 2:** Phase 1 delivers durable task, worker, lease, retry, and outbox infrastructure. Native Workflow definitions, workflow state, graph execution, scheduling, and workflow orchestration belong to Phase 2.
- **Phase 1 vs. Phase 5:** Phase 1 delivers the OCI-compatible runtime contract and harness identity/delegation boundary. Actual isolated harness provisioning and execution belong to Phase 5. A platform worker must not execute a harness-targeted task inside the platform process.
- **Identity separation:** Human, service, harness, worker, workflow, component, and node identities are distinct. Authority must be explicitly delegated; no identity inherits a user's permissions implicitly.
- **Local-first operation:** Normal self-hosted operation must not require a Zentronic-hosted identity, security, or orchestration service.

## 6. Completion rule

Phase 1 is complete only when every applicable acceptance criterion in `docs/development/01_Platform_Foundation.md` has implementation evidence and repeatable validation evidence. Any deliberately deferred capability must be identified as out of scope by the governing specifications, not silently treated as complete.

A green CI run is necessary but not sufficient. The final Phase 1 handoff must include the verified dependency/install procedure, migration and deployment instructions, interface contracts, acceptance-test results, backup/restore evidence, audit findings, and known limitations.
