# Phase 1 — Platform Foundation

**Document ID:** 01_Platform_Foundation  
**Version:** 0.1.0  
**Status:** Implementation acceptance complete — 2026-11-30
**Accepted main baseline:** `f2a31c983c580d4710c9590f1300956ab11b177e` ([full CI #1294](https://github.com/saviornt/Zentronic/actions/runs/46469609929)); PR-event Dependency Review passed in [CI #1290](https://github.com/saviornt/Zentronic/actions/runs/46467981627). [#55](https://github.com/saviornt/Zentronic/issues/55) tracks repository-owned follow-through and reproducible reference deployment acceptance. [#105](https://github.com/saviornt/Zentronic/issues/105) tracks target-environment operational acceptance under the [Milestones Task List](Milestones%20Task%20List.md#phase-1-deployment-acceptance--per-environment).

**Parent Plan:** [Development plan](00_DEVELOPMENT_PLAN.md)

**Governing Specifications:** [06 - Architecture Baseline](../specs/06%20-%20Architecture%20Baseline.md); [07 - Technical Architecture Decision Register](../specs/07%20-%20Technical%20Architecture%20Decision%20Register.md); [08 - Platform Foundation Implementation Specification](../specs/08%20-%20Platform%20Foundation%20Implementation%20Specification.md); [05 - Security Specification](../specs/05%20-%20Security%20Specification.md); [10 - Platform Backend API Specification](../specs/10%20-%20Platform%20Backend%20API%20Specification.md)  
**Phase Scope:** Establish the runnable modular-monolith application foundation, foundational security and persistence, shared infrastructure contracts, and the durable task/outbox primitives required by subsequent phases.

---

## 1. Purpose

This document decomposes Phase 1 of the master development roadmap into implementation workstreams, dependencies, acceptance criteria, and a proposed pull-request sequence.

Phase 1 establishes the platform substrate. It is not intended to implement every domain subsystem. The goal is to create a stable, secure, testable application foundation and the interfaces that later subsystems will use.

The phase must follow the Platform Foundation Implementation Specification (Document 08). Where that specification's milestones include task persistence and outbox delivery, those foundational execution primitives are included here. The native Workflow subsystem's definitions, orchestration semantics, and durable workflow coordination are expanded in Phase 2.

## 2. Objectives

1. Establish a reproducible Python development and runtime environment.
2. Implement the modular-monolith application structure and lifecycle.
3. Provide typed configuration, dependency injection, and subsystem registration.
4. Establish PostgreSQL persistence, SQLAlchemy async sessions, and Alembic migrations.
5. Implement foundational local identity, authentication, authorization, organization context, and audit interfaces.
6. Provide replaceable storage, secrets, runtime, task, and event contracts with initial adapters where required.
7. Establish versioned backend API foundations and internal subsystem communication boundaries.
8. Implement the durable task and transactional outbox primitives required by Document 08.
9. Establish baseline health, logging, test automation, and deployment tooling.

## 3. Scope

### 3.1 In scope

- Repository/package structure, dependency pinning and lockfile, linting, formatting, type checking, tests, and CI.
- Python 3.14+ compatibility validation for critical dependencies as required by TADR-002.
- FastAPI application factory, lifespan, startup/shutdown, health and readiness.
- Pydantic v2 typed settings and request/response contracts.
- Explicit dependency container and subsystem module registration/dependency validation.
- PostgreSQL, SQLAlchemy 2 async engine/session factory, transaction boundaries, and Alembic conventions.
- Initial organization, user, session, membership, role/grant, audit, task, task-attempt, outbox, and required idempotency persistence.
- Native local identity and authentication baseline.
- Native RBAC/ABAC authorization interface and deterministic enforcement integration.
- Encrypted local secrets interface and key-management design.
- Filesystem-first storage adapter behind the storage abstraction.
- OCI-compatible runtime interface and initial Docker/Compose development environment direction; runtime execution implementation is delivered in Phase 5.
- PostgreSQL-backed task persistence, worker lifecycle, leasing, retry/recovery foundations, transactional outbox, and event dispatcher.
- Versioned REST API foundation, standard error handling, request/correlation identifiers, OpenAPI, API authentication/authorization integration points.
- Internal typed application-service contracts and dependency injection.
- Structured logs, initial metrics/tracing hooks, liveness/readiness, and operational configuration.
- Unit, integration, architecture, migration, and foundation acceptance test scaffolding.

### 3.2 Out of scope

- Full workflow definition format, workflow registry, workflow graph execution, approvals, schedules, and workflow-specific recovery orchestration (Phase 2).
- Full component registry, package installation, and lifecycle manager (Phase 3).
- Full Data Plane catalog, Data Access Gateway, dataset lifecycle, and advanced artifact governance (Phase 3).
- Model registry, provider adapters, Model Gateway, and model deployments (Phase 4).
- Harness container provisioning and runtime supervision (Phase 5).
- Optional OIDC integration, external policy engine, OpenBao, S3, Redis, pgvector, analytical processing, and distributed infrastructure except for interfaces or explicit validation needed now.
- Frontend application implementation. The API foundation is backend work; substantial UI work requires a separate frontend architecture specification.

## 4. Governing decisions and constraints

The phase implements the P0 baseline recorded in Document 07 and the required foundation milestones in Document 08. Document 07 groups durable execution decisions TADR-007 and TADR-008 under its second dependency phase, while Document 08 includes an initial durable execution foundation in its platform-foundation milestones and completion criteria. To preserve both documents, Phase 1 delivers the foundational PostgreSQL task/worker/lease and outbox/dispatcher infrastructure; Phase 2 builds the native Workflow domain and orchestration semantics on top of it. In particular:

- TADR-001 modular monolith.
- TADR-002 Python 3.14+.
- TADR-003 FastAPI and TADR-004 Pydantic v2.
- TADR-005 PostgreSQL and TADR-006 SQLAlchemy 2 async/Alembic.
- TADR-007 PostgreSQL-backed initial task queue and TADR-008 transactional outbox.
- TADR-013 native RBAC/ABAC authorization.
- TADR-015 native local identity.
- TADR-017 native secrets interface with encrypted local backend.
- TADR-019 replaceable storage abstraction.
- TADR-024 OCI-compatible runtime interface and TADR-025 Docker/Compose initial deployment.
- TADR-030 versioned REST API.
- TADR-031 layered typed configuration.
- TADR-032 organization-scoped logical isolation.

Mandatory constraints from Document 08 include: no unrestricted global DB sessions; no direct cross-subsystem database access; no secrets in manifests or images; no Redis-only authoritative execution state; no uncontrolled schema creation at application startup; no unbounded API-process background tasks; no synchronous CPU-intensive work on the API event loop; no hidden authorization via prompts or model output; no silent startup success when mandatory dependencies fail; and no required vendor-cloud connection for normal self-hosted operation.

## 5. Workstreams and implementation sequence

### 5.1 Repository and engineering foundation

- Establish the agreed source tree and package naming, reconciling Document 08's proposed structure with repository conventions.
- Configure Python package metadata, supported interpreter constraints, dependency lock, and reproducible install commands.
- Configure Ruff, static type checking, pytest/pytest-asyncio, and CI checks.
- Establish test directory conventions for unit, integration, architecture, acceptance, and migration tests.
- Add contributor/development instructions and local environment configuration examples without secrets.

**Exit evidence:** clean environment setup is reproducible; package installs; tests, lint, formatting, and typing checks run in CI.

### 5.2 Application bootstrap and subsystem registration

- Implement FastAPI application factory and explicit lifespan manager.
- Load and validate layered typed configuration before dependent services initialize.
- Create a dependency container with explicit ownership and lifecycle.
- Define subsystem module contract, registration rules, dependency graph validation, initialization, health, and shutdown.
- Fail startup deterministically when mandatory dependencies or subsystem initialization fail.
- Keep process roles explicit; do not create unmanaged long-lived work in the API process.

**Exit evidence:** application starts and shuts down cleanly; invalid configuration and dependency-order errors fail predictably; partial startup cleans up acquired resources.

### 5.3 Database and migration foundation

- Implement async PostgreSQL engine and scoped session factory.
- Define transaction boundaries and repository ownership rules.
- Establish migration naming, review, upgrade, downgrade where safe, and data-preservation conventions.
- Run migrations as a dedicated deployment/admin operation, not automatically on every application/worker startup.
- Create only foundational tables needed for Phase 1; later subsystem tables belong to their owning subsystem.

**Initial schema candidates:** organizations, users, authentication sessions, memberships, roles/grants, audit events, task records/attempts, outbox events, and idempotency records where required.

**Exit evidence:** empty database migrates; records persist/retrieve; sessions are scoped and closed; migration tests validate schema evolution.

### 5.4 Identity, authorization, and audit

- Implement local identity bootstrap and user authentication without mandatory external identity services.
- Store passwords using a modern password-hashing algorithm (Argon2id is the proposed default); never store or log plaintext passwords.
- Apply authentication rate limits and brute-force protections; define password reset and account-recovery behavior.
- Implement session expiration, logout, revocation, rotation, idle timeout, and maximum lifetime.
- Establish organization context and membership boundaries.
- Define identity and principal types needed by human and service operations.
- Integrate deterministic authorization checks at protected API/application-service boundaries.
- Establish RBAC defaults with ABAC/resource-context extension points, following Document 05.
- Record security-relevant events through the audit interface.
- Ensure unauthorized access fails closed and that audit records persist.

**Boundary:** Authentication establishes identity; it does not grant authorization. Component, harness, workflow, worker, and node identities will be introduced by their owning subsystems without inheriting user privileges implicitly.

### 5.5 Shared infrastructure contracts

- Storage contract and filesystem adapter; keep binary payloads outside PostgreSQL.
- Secrets contract and reviewed encrypted local backend; separate secret metadata, encrypted material, encryption keys, policies, and access history; define key separation, recovery, rotation, and access control before production use.
- OCI-compatible runtime interface; do not expose Docker-specific objects to domain services.
- Task and event contracts, including durable task persistence and event publication.
- Health contracts for mandatory infrastructure and subsystem dependencies.

Adapters must be replaceable without forcing subsystem domain logic to depend on vendor-specific APIs.

### 5.6 Durable task and outbox foundation

Implement the infrastructure-level execution primitives from Document 08:

- PostgreSQL-backed task records and attempts.
- Worker identity, lifecycle, task claiming/leasing, lease expiry, and recovery.
- Bounded retry policy and idempotency support.
- Transactional outbox records committed with authoritative domain changes.
- Dispatcher lifecycle, retry, observability, and duplicate-tolerant delivery.
- Clear separation between task delivery, task execution, and workflow orchestration.

**Boundary:** This workstream supplies durable execution infrastructure. Phase 2 builds the native workflow engine on top of it. A queue is not the authoritative record of workflow state, and task execution is not workflow orchestration.

### 5.7 Backend API foundation

- Versioned REST namespace and router registration.
- Typed request/response schemas and standard validation/error behavior.
- Request and correlation identifiers.
- Authentication and authorization integration points.
- OpenAPI generation.
- Health endpoints.
- Internal typed application-service interfaces and dependency injection.
- Keep Frontend API/BFF, domain API, and internal application interfaces logically distinct, even while deployed in one modular monolith.

The API workstream must follow Document 10's own implementation stages. Its frontend aggregation layer must not own domain business rules.

### 5.8 Operational and test foundation

- Structured logging with sensitive-value redaction.
- Initial metrics and tracing integration points.
- Liveness, readiness, and subsystem health.
- Docker Compose development topology as selected by TADR-025.
- Backup/restore procedure design and a demonstrated initial PostgreSQL backup/restore as part of the foundation acceptance target.
- Failure injection for startup, database, worker, and outbox conditions.

## 6. Dependencies and sequencing

| Workstream | Prerequisites | Enables |
|---|---|---|
| Repository/toolchain | Current repository audit | All subsequent work |
| Bootstrap/config/DI | Repository foundation | Subsystem lifecycle and API |
| Database/migrations | Configuration and database service | Identity, audit, tasks, outbox, subsystem persistence |
| Identity/authz/audit | Database and bootstrap | Protected subsystem operations |
| Shared contracts | Bootstrap and security integration points | Data Plane, Model, Runtime, Workflow |
| Task/outbox | Database, transaction conventions, worker lifecycle | Phase 2 workflow engine and asynchronous subsystem work |
| API foundation | Bootstrap, typed contracts, identity integration | Domain API increments throughout platform development |
| Operational foundation | Application lifecycle and infrastructure | Reliable validation and deployment |

The phase may be delivered in parallel workstreams only after interfaces and ownership are agreed. Shared schema and contract changes require coordinated review.

## 7. Proposed pull-request sequence

The following is an initial sequencing proposal, not a fixed commit plan. Each item may be split into smaller PRs.

1. Repository/toolchain/CI and developer documentation.
2. Typed configuration and application factory/lifespan.
3. Dependency container and subsystem registry.
4. PostgreSQL engine, session management, and migration framework.
5. Foundational schema and repository conventions.
6. Local identity, authentication, organization context, and sessions.
7. Authorization interfaces/enforcement and audit persistence.
8. Storage interface and filesystem adapter.
9. Secrets interface and encrypted local backend, after key-management review.
10. OCI runtime contract and Docker Compose deployment foundation.
11. Durable task persistence, worker lifecycle, leasing, and recovery.
12. Transactional outbox and event dispatcher.
13. Versioned API foundation, OpenAPI, error contracts, and health endpoints.
14. Structured logging, telemetry hooks, integration/architecture tests, and foundation acceptance.

PR order may change where dependencies require it; the phase exit criteria remain authoritative.

## 8. Testing and validation strategy

- **Unit:** configuration validation, dependency graph, lifecycle transitions, authorization decisions, repositories, adapter behavior, task state, lease handling, outbox state.
- **Integration:** PostgreSQL persistence, migrations, local auth, protected requests, filesystem adapter, encrypted secrets, worker execution, outbox dispatch.
- **Architecture:** no cross-subsystem database access; no infrastructure imports from domain logic; no unmanaged background tasks; API/domain boundary enforcement.
- **Failure/recovery:** startup failure cleanup, database interruption, worker crash, expired leases, duplicate dispatch, interrupted shutdown.
- **Security:** fail-closed authorization, organization scoping, secret redaction, encrypted storage, audit persistence.
- **Acceptance:** clean environment can run the application and satisfy the foundation completion checklist below.

## 9. Phase acceptance criteria

Phase 1 repository implementation acceptance is complete on the baseline recorded above. The final audit maps each criterion to implementation and repeatable validation evidence. These bullets state acceptance requirements; progress and evidence are tracked in the [Milestones Task List](Milestones%20Task%20List.md), which distinguishes repository implementation acceptance from production deployment acceptance.

A clean installation can:

- Install the application reproducibly and pass CI quality gates.
- Validate configuration and start/shut down cleanly.
- Register and initialize enabled subsystems in dependency order.
- Connect to PostgreSQL and apply reviewed migrations.
- Persist and retrieve foundational records across restarts.
- Authenticate a local user without an external identity provider.
- Enforce authorization for protected operations and reject unauthorized requests.
- Record security-relevant audit events.
- Store and retrieve an artifact through the storage abstraction.
- Store and retrieve an authorized secret through the secrets interface.
- Submit and execute a durable background task.
- Recover expired task leases and handle duplicate delivery safely.
- Publish and dispatch an event through the transactional outbox.
- Report accurate application and subsystem health.
- Demonstrate initial PostgreSQL backup and restore; coordinated database-plus-artifact recovery is expanded in Phase 5.
- Shut down without unmanaged resources.
- Pass automated unit, integration, architecture, migration, and acceptance tests.

These criteria reproduce the foundation acceptance direction in Document 08; they do not imply that the complete Workflow, Data Plane, Model, or Harness Runtime subsystems are finished.

## 10. Risks and controls

| Risk | Control |
|---|---|
| Python 3.14 dependency incompatibility | Validate critical dependencies and pin reproducible versions before relying on them |
| Excessive foundation scope | Keep domain-specific schema and business logic in later owning subsystems |
| Weak module boundaries | Add architecture tests and prohibit direct cross-subsystem DB access |
| Secret-key loss or leakage | Review key hierarchy, backup/recovery, rotation, and separation before production use |
| Duplicate task/event delivery | Use durable state, leases, idempotency, and duplicate-tolerant consumers |
| Unsafe migrations | Require review and migration tests; do not migrate automatically at service startup |
| Premature runtime coupling | Implement the runtime contract now; defer full harness provisioning to Phase 5 |
| Security postponed | Deliver local identity, authorization, secrets, and audit foundations now; extend controls in every phase |

## 11. Open implementation decisions

Resolve these during implementation without reopening accepted TADR directions:

- Final package naming and source-tree adjustments.
- Dependency container implementation.
- Static versus controlled dynamic subsystem registration.
- Supported PostgreSQL version/install modes.
- Task queue schema, polling/claim strategy, lease duration, and worker process topology.
- Outbox schema, dispatcher scheduling, retry, and retention.
- Secrets key hierarchy, recovery, and rotation.
- Filesystem storage layout and permissions.
- Local session/token implementation details.
- API error and pagination conventions.
- Initial telemetry exporter configuration.
- Development and production Compose profiles.

Record material changes in the TADR or linked implementation ADRs.

## 12. Completion and handoff

Phase 1 repository implementation acceptance is complete on `f2a31c983c580d4710c9590f1300956ab11b177e`. The final audit and CI evidence are recorded in `Milestones Task List.md` (Phase 1 acceptance and evidence section).

On completion, publish the actual implementation status, migration and deployment instructions, interface contracts, test evidence, and known limitations. Update Document 00 only if the phase scope or sequencing materially changes.

**Handoff to Phase 2:** Phase 2 may build the native Workflow subsystem on the durable task, worker, idempotency, event, and outbox foundations. It must retain its own authoritative workflow definitions, execution state, scheduler/coordinator responsibilities, and recovery semantics. Target-environment checks remain open under #105. They gate operational approval for each deployment and only gate Phase 2 or later development when a specific technical or security dependency requires them.


---

## 13. Identity and Security Reconciliation Addendum

This addendum resolves the Phase 1 implementation choices against Security Specification 05 and Platform Foundation Implementation Specification 08. It is authoritative where earlier wording says only "integration points" or leaves token/session/MFA details open.

### 13.1 Decisions

1. Use `pwdlib[argon2]` with Argon2id for password hashing.
2. Use `PyJWT[crypto]` only for explicitly scoped, short-lived API/service JWTs. Keep opaque, digest-only server-managed sessions for first-party browser authentication.
3. Do not implement OAuth 2.0 Resource Owner Password Credentials. When delegated third-party user access is implemented, use Authorization Code with PKCE.
4. Implement TOTP MFA end-to-end in Phase 1, including pending enrollment, verification, challenge, disablement, replay prevention, and one-time recovery codes. Require MFA for platform and security administrators; organization policy controls organization administrators, with secure default required.
5. Keep WebAuthn/passkeys as the preferred phishing-resistant factor. Do not claim it is implemented until the full relying-party lifecycle and security tests pass.
6. Persist roles, permissions, role assignments, resource grants, MFA factors, recovery-code digests, and shared authentication rate-limit state in PostgreSQL. Secrets used for MFA must be encrypted at rest.
7. Enforce RBAC/ABAC at application-service boundaries. API route dependencies are an additional control, not a substitute.
8. Use generic login failures, shared rate limiting, session expiry/rotation/revocation, CSRF protection for cookie-authenticated mutations, and security audit events.

### 13.2 Scope boundary

Phase 1 delivers local identity and security primitives for Zentronic's platform. It does not deliver a complete OAuth/OIDC identity provider, enterprise federation, SAML, SCIM, or a full external developer authorization portal. The authentication system is platform-level identity and access management; harnesses, workflows, components, workers, and nodes retain distinct execution identities and must receive explicit delegated permissions.

### 13.3 Acceptance criteria additions

The Phase 1 acceptance criteria include successful and negative end-to-end tests for:
- Local login and generic invalid-credential responses.
- MFA enrollment, challenge, replay rejection, recovery-code use, and privileged-account enforcement.
- Session cookie flags, CSRF rejection, expiry, rotation, logout, and revocation.
- Cross-organization access denial and resource-level authorization.
- Role/grant administration and immediate effect of revocation.
- Shared rate limiting across independent application workers.
- JWT algorithm confusion rejection and issuer/audience/type/expiry validation.
- Security audit persistence for authentication and permission changes.

