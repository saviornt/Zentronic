# Phase 1 Implementation Status

This document records the implementation state of the Phase 1 branch. It does not supersede `01_Platform_Foundation.md` and must not be interpreted as declaring Phase 1 complete.

## Implemented and validated in the current branch

- Python 3.14+ package metadata, Ruff and pytest configuration.
- Validated Pydantic Settings, FastAPI application factory/lifespan, request correlation, health/readiness, dependency container, and subsystem registry.
- SQLAlchemy async PostgreSQL infrastructure and Alembic migrations.
- Initial organization, user, membership, opaque session, audit, task, task-attempt, and outbox schema.
- Argon2id password hashing, one-time administrator bootstrap, digest-only opaque session issuance/revocation/resolution primitives.
- PyJWT dependency and strict short-lived JWT issue/verification helper (not yet wired to API authentication).
- RFC 6238 TOTP and single-use recovery-code cryptographic primitives; PostgreSQL schema for MFA factors, replay watermark, recovery-code digests, shared throttle state, roles, permissions, role assignments, and explicit subject grants (end-to-end flows and enforcement remain outstanding).
- Deny-by-default in-memory authorization primitive and transactional audit writer.
- UUID-keyed filesystem adapter and AES-256-GCM local encryption primitive.
- PostgreSQL task claiming/leasing/recovery/retry and transactional outbox/dispatcher primitives.
- OCI runtime interface and Docker Compose PostgreSQL development topology.
- CI checks for Python 3.14, PostgreSQL 18 migrations, pytest, Ruff, Bandit, pip-audit, Gitleaks, Dependency Review, and Trivy.

## Security reconciliation decisions

- `pwdlib[argon2]` / Argon2id is the password hashing baseline.
- `PyJWT[crypto]` is for short-lived API/service JWTs only; opaque server-side sessions remain the browser-session default.
- OAuth 2.0 Resource Owner Password Credentials is prohibited. Authorization Code with PKCE is the direction for delegated third-party user access.
- TOTP MFA is a Phase 1 requirement; privileged human accounts require MFA. WebAuthn/passkeys are preferred but are not considered implemented without complete relying-party flows and tests.
- RBAC/ABAC must use persisted roles, permissions, assignments, organization-scoped grants, and enforcement at application-service boundaries.

## Not yet implemented or not acceptance evidence

The following work remains open; a primitive, schema declaration, or dependency alone is not acceptance evidence:

1. End-to-end HTTP authentication routes, secure cookie/CSRF handling, logout, session rotation, password reset, and account recovery.
2. TOTP enrollment/challenge/disablement endpoints, encrypted MFA secret persistence, replay prevention, recovery-code lifecycle, and privileged-account enforcement.
3. Shared-state authentication rate limiting and brute-force protections.
4. PyJWT issuer/audience/type/algorithm validation integration, signing-key configuration/rotation, and protected API/service token flows.
5. Persisted RBAC/ABAC role/grant administration and application-service/API enforcement with cross-organization tests.
6. Reproducible dependency lockfile and strict type-checking CI gate.
7. Encrypted-secret persistence, authorization, rotation, and tested recovery.
8. Supervised long-running worker and outbox dispatcher processes, task cancellation, and bounded shutdown.
9. Outbox consumer deduplication and retention.
10. Storage streaming, version metadata, and authorization enforcement.
11. API-wide error contracts, authentication middleware, and CSRF/CORS configuration.
12. Metrics/tracing exporters and sensitive-data redaction verification.
13. PostgreSQL integration/failure-injection tests, backup/restore demonstration, and end-to-end acceptance suite.

## Operational and security requirements

- Never commit `.env`, live credentials, signing keys, MFA secrets, recovery codes, or the secrets master key.
- Generate encryption and signing keys outside source control; document key backup, rotation, and recovery.
- Use TLS for remote PostgreSQL connections and restrict database network exposure.
- The filesystem adapter is not an authorization boundary; callers must authorize access before reading or writing artifacts.
- Outbox consumers must deduplicate by immutable event ID because delivery is at-least-once.
- Run Alembic migrations as an explicit deployment operation before starting the application.

## Phase boundary

The OCI runtime contract is an interface only; actual isolated harness execution remains Phase 5. Durable task/outbox infrastructure is Phase 1; native Workflow orchestration remains Phase 2. OAuth/OIDC federation and enterprise identity lifecycle integrations are deferred; local-first identity, authentication, MFA, authorization, and audit are Phase 1.
