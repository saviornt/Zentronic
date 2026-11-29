# Phase 1 Implementation Status

This status describes the implementation increment in this branch. It does not supersede `01_Platform_Foundation.md` or declare Phase 1 acceptance complete.

## Implemented

- Python 3.14+ project metadata, dependency groups, Ruff and pytest configuration.
- Validated Pydantic Settings with production database credential checks.
- FastAPI application factory, process lifespan, request correlation IDs, and liveness/readiness endpoints.
- Explicit application dependency container and deterministic trusted-subsystem dependency graph/lifecycle registry.
- SQLAlchemy 2 async PostgreSQL engine/session factory and Alembic migration chain.
- Initial schema for organizations, users, memberships, revocable sessions, audit events, durable tasks/attempts, and outbox events.
- One-time local administrator bootstrap script; Argon2id password hashing and digest-only opaque session tokens.
- Deny-by-default authorization policy primitive and transactional audit writer.
- UUID-keyed filesystem artifact adapter with restrictive permissions, atomic writes, and symlink-safe reads.
- AES-256-GCM local secrets encryption primitive with externally supplied 32-byte key and authenticated context.
- PostgreSQL task submission, claiming, lease renewal, retry/failure/completion, expired-lease recovery, attempt history, and a single-iteration worker.
- Transactional outbox append and lease-based dispatcher that performs transport I/O outside database transactions.
- Provider-neutral OCI runtime protocol.
- Unit tests for configuration, route registration, subsystem dependency graphs, authorization, password hashing, encryption, and filesystem storage.
- CI workflow for Python 3.14, PostgreSQL 18 migrations, unit tests, Ruff, Bandit, pip-audit, Gitleaks, Dependency Review, and Trivy.

## Not yet complete / not acceptance evidence

This branch is a substantial foundation increment, but not a claim that every Phase 1 acceptance item is production-ready. Remaining work includes persisted role/grant administration and enforcement wiring at protected domain/API boundaries; authentication API endpoints and login throttling/account recovery; encrypted-secret persistence, access policy, key rotation and tested recovery; a supervised long-running worker service and outbox dispatcher process; task cancellation and stronger worker shutdown semantics; outbox consumer deduplication and retention; storage streaming/version metadata and access enforcement; API-wide error contracts and authentication middleware; metrics/tracing exporters; PostgreSQL integration and failure-injection tests; backup/restore demonstration; and end-to-end acceptance tests.

The OCI runtime contract is an interface only; actual isolated runtime execution is Phase 5. Durable task/outbox infrastructure is Phase 1; native Workflow orchestration remains Phase 2.

## Operational and security requirements

- Never commit `.env`, live credentials, or the secrets master key.
- Generate a random 32-byte AES key and encode it as URL-safe base64 outside source control.
- Back up the key separately using an operator-controlled recovery process; losing it makes ciphertext unrecoverable.
- Use TLS for remote PostgreSQL connections and restrict database network exposure.
- The filesystem adapter is not itself an authorization boundary; callers must authorize access before reading or writing artifacts.
- Outbox consumers must deduplicate by immutable event ID because delivery is at-least-once.
- Run Alembic migrations as an explicit deployment operation before starting the application.
