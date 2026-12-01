# Zentronic Platform Foundation Implementation Specification

**Product:** Zentronic — An AI Harness Platform  
**Document ID:** Platform Foundation Implementation Specification  
**Version:** 0.1.0  
**Status:** Initial technical specification draft  
**Parent Specification:** Platform Architecture Baseline  
**Scope:** Initial repository structure, application bootstrap, configuration, dependency management, persistence, database migrations, subsystem registration, shared infrastructure interfaces, API foundation, security integration points, testing, and development acceptance criteria.

---

## 1. Purpose

This specification defines the implementation foundation for Zentronic.

It translates the Platform Architecture Baseline into an actionable technical structure that developers can use to begin building the platform.

The objective is to establish a reliable, modular, testable foundation before implementing higher-level capabilities such as harness execution, workflow orchestration, model management, MCP integration, and the component marketplace.

The foundation must provide:

- A consistent application bootstrap process.
- Explicit subsystem boundaries.
- Centralized configuration and validation.
- Database infrastructure and migration management.
- Dependency injection and subsystem registration.
- Shared infrastructure interfaces.
- Authentication and authorization integration points.
- Audit infrastructure.
- Durable task and event infrastructure foundations.
- Structured logging and observability integration.
- Automated testing and development tooling.
- A predictable deployment and initialization process.

This specification does not define every subsystem's internal implementation. Each subsystem must implement its responsibilities through the interfaces and conventions established here.

## 2. Implementation principles

### 2.1 Modular monolith

The initial platform must be implemented as a modular monolith.

Subsystems are separate logical modules within one Python application.

They must not access each other's private implementation details or directly manipulate another subsystem's database tables.

Subsystem boundaries must permit future extraction into independently deployed services without requiring a fundamental redesign of their contracts.

### 2.2 Explicit dependencies

Dependencies must be declared and injected.

Subsystems must not rely on arbitrary global application state, hidden singleton objects, or implicit imports to obtain infrastructure services.

Application-scoped dependencies should be created during startup and made available through an explicit dependency container.

### 2.3 Infrastructure abstraction

Infrastructure-dependent functionality must use defined interfaces.

Initial implementations may use PostgreSQL, local filesystem storage, and Docker.

The interfaces must not expose implementation-specific behavior unless that behavior is explicitly part of the contract.

### 2.4 Asynchronous operation

The application must use asynchronous interfaces for I/O-bound operations.

The proposed baseline is:

- FastAPI.
- SQLAlchemy 2 asynchronous sessions.
- PostgreSQL asynchronous connectivity.
- Redis asynchronous connectivity when introduced.
- Async-compatible storage and provider adapters.

CPU-intensive operations must not block the API event loop.

They should be executed through suitable worker processes or external execution environments.

### 2.5 Deterministic startup and shutdown

Application startup and shutdown must be explicit.

All managed resources must have defined initialization and cleanup behavior.

The application must not report itself ready before mandatory dependencies and subsystem initialization have completed.

Optional dependencies must not prevent startup unless their absence violates an explicitly configured operational requirement.

## 3. Technology baseline

The following is the proposed initial implementation stack.

| Area | Technology |
|---|---|
| Language | Python 3.14+ |
| API framework | FastAPI |
| Data validation | Pydantic v2 |
| Settings | pydantic-settings |
| ORM | SQLAlchemy 2 async |
| Database | PostgreSQL |
| Database driver | asyncpg |
| Migrations | Alembic |
| HTTP client | HTTPX |
| Logging | Python logging with structured output |
| Observability | OpenTelemetry |
| Cache | Redis through redis.asyncio, when needed |
| Containerization | Docker |
| Development deployment | Docker Compose |
| Testing | pytest |
| Async testing | pytest-asyncio |
| Static typing | mypy or an equivalent strict type checker |
| Linting and formatting | Ruff |
| Dependency management | uv, subject to final toolchain approval |

Technology versions must be pinned through a reproducible dependency lock.

The implementation must verify compatibility with the selected Python version before adopting individual libraries.

## 4. Repository structure

The proposed initial repository structure is:

```text
zentronic/
├── pyproject.toml
├── uv.lock
├── README.md
├── LICENSE
├── CHANGELOG.md
├── .gitignore
├── .env.example
├── alembic.ini
│
├── src/
│   └── zentronic/
│       ├── __init__.py
│       ├── main.py
│       │
│       ├── bootstrap/
│       │   ├── __init__.py
│       │   ├── application.py
│       │   ├── lifespan.py
│       │   ├── container.py
│       │   ├── registry.py
│       │   └── health.py
│       │
│       ├── core/
│       │   ├── __init__.py
│       │   ├── config.py
│       │   ├── exceptions.py
│       │   ├── identifiers.py
│       │   ├── schemas.py
│       │   ├── protocols.py
│       │   ├── events.py
│       │   ├── context.py
│       │   └── version.py
│       │
│       ├── infrastructure/
│       │   ├── __init__.py
│       │   ├── database/
│       │   │   ├── __init__.py
│       │   │   ├── engine.py
│       │   │   ├── session.py
│       │   │   ├── base.py
│       │   │   └── health.py
│       │   │
│       │   ├── storage/
│       │   │   ├── __init__.py
│       │   │   ├── interfaces.py
│       │   │   ├── filesystem.py
│       │   │   └── registry.py
│       │   │
│       │   ├── secrets/
│       │   │   ├── __init__.py
│       │   │   └── interfaces.py
│       │   │
│       │   ├── tasks/
│       │   │   ├── __init__.py
│       │   │   └── interfaces.py
│       │   │
│       │   ├── events/
│       │   │   ├── __init__.py
│       │   │   └── interfaces.py
│       │   │
│       │   ├── telemetry/
│       │   │   ├── __init__.py
│       │   │   ├── logging.py
│       │   │   ├── metrics.py
│       │   │   └── tracing.py
│       │   │
│       │   └── runtime/
│       │       ├── __init__.py
│       │       └── interfaces.py
│       │
│       ├── api/
│       │   ├── __init__.py
│       │   ├── router.py
│       │   ├── dependencies.py
│       │   ├── errors.py
│       │   ├── middleware.py
│       │   └── v1/
│       │       ├── __init__.py
│       │       ├── router.py
│       │       └── health.py
│       │
│       └── subsystems/
│           ├── __init__.py
│           ├── identity/
│           ├── authorization/
│           ├── audit/
│           ├── organizations/
│           ├── components/
│           ├── data_plane/
│           ├── models/
│           ├── workflows/
│           ├── tasks/
│           ├── harnesses/
│           ├── mcp/
│           ├── connectors/
│           ├── metering/
│           └── resources/
│
├── migrations/
│   ├── env.py
│   └── versions/
│
├── tests/
│   ├── unit/
│   ├── integration/
│   ├── architecture/
│   └── acceptance/
│
├── deployment/
│   ├── docker/
│   └── compose/
│
├── scripts/
│
└── docs/
    ├── architecture/
    ├── specifications/
    └── development/
```

This is a logical starting structure, not a requirement to create empty packages for every future subsystem immediately.

Packages should be introduced as their implementation begins.

## 5. Package responsibility boundaries

### 5.1 `bootstrap`

Responsible for constructing and starting the application.

It coordinates:

- Configuration loading.
- Infrastructure initialization.
- Database connectivity.
- Dependency container construction.
- Subsystem registration.
- Router registration.
- Lifecycle management.
- Shutdown cleanup.

It must not contain business logic belonging to individual subsystems.

### 5.2 `core`

Contains small, reusable platform-wide contracts and primitives.

Examples:

- Identifier types.
- Shared exceptions.
- Request and execution context structures.
- Event envelope definitions.
- Common protocols.
- Platform version metadata.

Core must remain small.

It must not become a dumping ground for subsystem-specific functionality.

### 5.3 `infrastructure`

Contains concrete integrations and reusable infrastructure implementations.

Examples:

- Database engine creation.
- Filesystem storage.
- Redis adapters.
- Telemetry providers.
- Runtime adapters.
- Secret storage adapters.

Infrastructure implementations may depend on core contracts.

Core contracts must not depend on concrete infrastructure implementations.

### 5.4 `api`

Contains HTTP-facing infrastructure.

Responsibilities include:

- Router composition.
- Request and response handling.
- API middleware.
- Authentication integration.
- Error serialization.
- Versioned API registration.

Business rules belong in subsystem services.

### 5.5 `subsystems`

Each subsystem owns its business logic, domain models, schemas, persistence, services, and public interfaces.

A subsystem should follow a consistent internal layout.

Proposed example:

```text
subsystems/
└── identity/
    ├── __init__.py
    ├── module.py
    ├── domain/
    │   ├── entities.py
    │   ├── value_objects.py
    │   └── exceptions.py
    ├── schemas/
    │   ├── requests.py
    │   └── responses.py
    ├── services/
    │   └── identity_service.py
    ├── repositories/
    │   ├── interfaces.py
    │   └── postgres.py
    ├── api/
    │   └── router.py
    └── tests/
```

Not every subsystem needs every directory.

The objective is consistent separation of responsibilities, not directory proliferation.

## 6. Subsystem registration and dependency container

The platform must provide a central mechanism for registering subsystem modules.

### 6.1 Subsystem module contract

Each subsystem must expose a registration interface.

A proposed protocol is:

```python
from typing import Protocol


class SubsystemModule(Protocol):
    name: str

    async def initialize(self, container: "ApplicationContainer") -> None:
        ...

    async def start(self) -> None:
        ...

    async def stop(self) -> None:
        ...

    async def health_check(self) -> dict[str, object]:
        ...
```

This is a proposed initial contract.

Subsystems may need optional capabilities such as router registration, migration discovery, background worker registration, or configuration validation.

Those capabilities should be added through explicit interfaces rather than an increasingly complicated mandatory module protocol.

### 6.2 Registration rules

The registry must:

- Reject duplicate subsystem names.
- Validate required dependencies.
- Resolve initialization order.
- Detect dependency cycles.
- Track initialization state.
- Start subsystems in dependency order.
- Stop subsystems in reverse dependency order.
- Report initialization and health failures.

Registration must not silently activate untrusted executable components.

Platform subsystems are trusted application modules. Third-party components use the Component Management and Runtime systems.

### 6.3 Dependency container

The application container manages shared infrastructure and subsystem service references.

It should expose explicitly registered dependencies such as:

- Configuration.
- Database session factory.
- Storage service.
- Secret service.
- Task queue.
- Event publisher.
- Audit service.
- Identity service.
- Authorization service.
- Telemetry providers.

The container must not become a universal service locator that hides dependencies throughout the application.

Subsystem services should receive their dependencies through constructors or explicit initialization.

## 7. Application bootstrap and lifecycle

The application must use FastAPI lifespan management.

Startup must occur in a deterministic sequence.

### 7.1 Startup sequence

1. Load and validate configuration.
2. Initialize structured logging.
3. Initialize telemetry providers.
4. Construct infrastructure adapters.
5. Establish mandatory database connectivity.
6. Verify database schema compatibility.
7. Construct the application container.
8. Register enabled subsystems.
9. Validate subsystem dependency graph.
10. Initialize subsystems in dependency order.
11. Start required background services.
12. Register API routers.
13. Mark the application ready.

### 7.2 Shutdown sequence

1. Stop accepting new work where appropriate.
2. Stop background schedulers and dispatchers.
3. Allow active operations a bounded shutdown period.
4. Persist or release execution leases.
5. Stop subsystems in reverse dependency order.
6. Close storage and provider clients.
7. Dispose database engines.
8. Flush telemetry.
9. Complete application shutdown.

Shutdown must be bounded.

The platform must not wait indefinitely for an external provider or unresponsive worker.

### 7.3 Startup failure

If a mandatory subsystem fails to initialize, the application must not report readiness.

Already initialized resources must be cleaned up.

Optional subsystem failure must be recorded and reflected in health reporting.

### 7.4 Multiple processes

The API application and worker processes may share the same package and configuration system.

Each process must initialize only the resources required for its assigned role.

Database migrations must be executed by a dedicated deployment or administration operation, not independently by every application worker during startup.

## 8. Configuration management

Configuration must use Pydantic Settings or an equivalent validated configuration mechanism.

### 8.1 Configuration sources

The initial configuration precedence should be:

1. Explicit runtime overrides.
2. Environment variables.
3. Environment-specific configuration file.
4. Application defaults.

Secret values must be handled separately or supplied through protected secret references.

### 8.2 Configuration categories

- Application configuration.
- Database configuration.
- API configuration.
- Logging configuration.
- Telemetry configuration.
- Storage configuration.
- Runtime configuration.
- Security configuration.
- Subsystem configuration.

### 8.3 Validation

Invalid configuration must fail startup with actionable errors.

Configuration must not silently substitute unsafe defaults.

### 8.4 Configuration reload

Dynamic configuration reload is not mandatory for the first release.

Settings that affect active runtime behavior must have defined restart or reload semantics.

### 8.5 Example configuration

A proposed environment configuration:

```text
ZENTRONIC_ENVIRONMENT=development
ZENTRONIC_LOG_LEVEL=INFO

ZENTRONIC_DATABASE_URL=postgresql+asyncpg://user:password@localhost:5432/zentronic

ZENTRONIC_STORAGE_BACKEND=filesystem
ZENTRONIC_STORAGE_ROOT=/var/lib/zentronic/artifacts

ZENTRONIC_API_HOST=127.0.0.1
ZENTRONIC_API_PORT=8000

ZENTRONIC_TELEMETRY_ENABLED=true
```

These names are proposed and must be standardized before the first implementation release.

Real credentials must never be committed to source control.

## 9. Database infrastructure

PostgreSQL is the proposed authoritative relational database.

### 9.1 Engine management

The platform must create a centrally managed SQLAlchemy asynchronous engine.

Requirements:

- Configurable connection pool.
- Connection health checking.
- Explicit pool sizing.
- Connection lifecycle management.
- Database connectivity health checks.
- Graceful disposal on shutdown.

### 9.2 Session management

Database sessions must be scoped to a request, task, or explicit unit of work.

A session must not be shared concurrently between unrelated tasks.

Transactions must have explicit boundaries.

### 9.3 Database ownership

Each subsystem owns its tables and persistence behavior.

Shared infrastructure may provide:

- Declarative base support.
- Common metadata conventions.
- Session factories.
- Transaction helpers.
- Migration infrastructure.

Shared infrastructure must not become the owner of subsystem domain records.

### 9.4 Schema naming

Tables should use consistent naming conventions.

Proposed conventions:

- Lowercase snake_case table names.
- UUID primary keys where suitable.
- Explicit foreign keys.
- Created and updated timestamps where appropriate.
- Explicit status fields.
- Indexed foreign keys and common lookup fields.
- Organization or tenant scope where applicable.

The exact schema for each subsystem belongs in its subsystem specification.

### 9.5 Transaction boundaries

Transactions must remain as short as practical.

Network calls, model inference, and lengthy external operations must not be performed while holding database transactions open.

### 9.6 Migrations

Alembic is the proposed migration system.

Migration requirements:

- Versioned migrations.
- Reproducible schema creation.
- Explicit upgrade and downgrade behavior where possible.
- Migration testing.
- Backup requirements for risky changes.
- No uncontrolled schema creation during application startup.

Destructive migrations must require deliberate review.

## 10. Shared infrastructure contracts

The foundation must define interfaces for infrastructure that multiple subsystems depend on.

### 10.1 Storage interface

The initial storage abstraction must support:

- Object creation.
- Object retrieval.
- Object deletion.
- Object metadata.
- Existence checks.
- Streaming where supported.
- Content integrity verification.

A proposed protocol:

```python
from typing import Protocol, BinaryIO


class ArtifactStorage(Protocol):
    async def put(
        self,
        key: str,
        content: BinaryIO,
        *,
        content_type: str | None = None,
    ) -> None:
        ...

    async def get(self, key: str) -> BinaryIO:
        ...

    async def delete(self, key: str) -> None:
        ...

    async def exists(self, key: str) -> bool:
        ...
```

This is a foundational storage interface, not the complete Data Plane contract.

Authorization, namespace management, artifact versioning, provenance, and lifecycle remain Data Plane responsibilities.

### 10.2 Secrets interface

The initial secrets interface must support:

- Secret creation.
- Secret retrieval.
- Secret rotation.
- Secret deletion.
- Secret reference resolution.
- Access auditing.

Secret material must never be returned through ordinary configuration serialization.

The initial implementation must use authenticated encryption with a defined key-management and recovery model.

The encryption design must be reviewed in the Security Specification before implementation.

### 10.3 Task interface

The initial task infrastructure must support:

- Task submission.
- Task claiming.
- Lease renewal.
- Task completion.
- Task failure.
- Retry scheduling.
- Cancellation requests.
- Attempt history.
- Idempotency identifiers.

PostgreSQL is the proposed initial durable backend.

The task system must not be confused with the Workflow Engine. The queue transports work; the workflow engine owns workflow semantics and durable execution state.

### 10.4 Event interface

The event infrastructure must support:

- Event publication.
- Durable event persistence.
- Transactional outbox integration.
- Event consumption.
- Consumer deduplication.
- Retry and delivery status.
- Correlation identifiers.

The event transport must be replaceable.

### 10.5 Runtime interface

The runtime interface must eventually support:

- Instance creation.
- Instance start.
- Instance stop.
- Instance inspection.
- Resource configuration.
- Health inspection.
- Log retrieval.
- Removal.

The Harness Runtime Specification defines the full contract.

This foundation specification only requires a stable integration boundary.

## 11. API foundation

The initial API must be versioned.

The proposed base path is:

```text
/api/v1/
```

### 11.1 Router structure

The root router composes subsystem routers.

Subsystems own their endpoints and request/response schemas.

The API layer must not implement domain business logic.

### 11.2 Middleware

The initial middleware stack should support:

- Request correlation identifiers.
- Request timing.
- Structured request logging.
- Authentication integration.
- Exception handling.
- Trusted host configuration.
- CORS configuration where needed.

Middleware must not assume that every request is authenticated. Public health and bootstrap endpoints may require different access rules.

### 11.3 Error handling

The API must use consistent error responses.

A proposed structure:

```json
{
  "error": {
    "code": "RESOURCE_NOT_FOUND",
    "message": "The requested resource was not found.",
    "request_id": "uuid",
    "details": {}
  }
}
```

Error responses must not expose stack traces, secret values, database credentials, or internal implementation details.

### 11.4 Health endpoints

The initial API must distinguish:

- Liveness: the application process is alive.
- Readiness: mandatory dependencies are available and initialization is complete.
- Subsystem health: the health of individual registered subsystems.

A subsystem being unhealthy should not necessarily make the entire platform unavailable if it is optional.

The health endpoint must not disclose sensitive internal configuration.

## 12. Identity, authorization, and audit integration

The foundation must establish security integration points even before the complete security subsystem is implemented.

### 12.1 Request context

Every authenticated operation should have access to a validated request context.

The context should contain, where applicable:

- Principal identifier.
- Organization identifier.
- Authentication method.
- Session or token identifier.
- Correlation identifier.
- Relevant authorization context.

The context must not be treated as proof of authorization by itself.

### 12.2 Authorization enforcement

Subsystem services must invoke the authorization interface before performing protected operations.

Authorization must be evaluated close to the operation being protected.

The API layer may enforce coarse access requirements, but domain services must enforce resource-level authorization.

### 12.3 Audit integration

Security-sensitive actions must be recorded.

The foundation should provide a common audit interface.

Examples:

- Authentication success and failure.
- Permission changes.
- Component installation.
- Secret access.
- Workflow approvals.
- Model deployment changes.
- Data access.
- Administrative configuration changes.

Audit failures must have explicitly defined behavior according to operation criticality. Security-sensitive operations must not silently proceed when their required audit guarantees cannot be met.

## 13. Background workers and durable execution infrastructure

The platform must support worker processes independently of the API server.

### 13.1 Worker responsibilities

Workers execute tasks submitted by authorized subsystems.

They must not independently determine whether a task is authorized merely because it was placed on a queue.

The task's identity, scope, authorization context, and execution parameters must be validated.

### 13.2 Task persistence

The initial durable task backend should use PostgreSQL.

A proposed implementation uses:

- Task records.
- Task attempt records.
- Worker identity.
- Lease expiration.
- Retry scheduling.
- Idempotency keys.
- Execution result references.

Task delivery should be treated as at-least-once.

### 13.3 Worker lifecycle

Workers must support:

- Graceful startup.
- Worker registration.
- Task claiming.
- Lease renewal.
- Task execution.
- Result persistence.
- Failure reporting.
- Graceful shutdown.

A crashed worker must not permanently strand a task.

### 13.4 Separation from workflow orchestration

The task worker infrastructure provides execution capacity.

The Workflow Engine decides which tasks should execute and when.

The two systems must remain logically separate.

## 14. Event outbox foundation

The initial event system should use a transactional outbox.

A subsystem transaction that changes authoritative state and publishes an event must commit both the state change and outbox record atomically.

A dispatcher subsequently publishes pending events.

The dispatcher must support:

- Bounded retry.
- Delivery tracking.
- Failure reporting.
- Duplicate delivery tolerance.
- Event correlation.
- Operational inspection.

The outbox must not be deleted before its delivery and retention requirements have been satisfied.

## 15. Logging and observability foundation

The foundation must provide structured logging and instrumentation hooks.

### 15.1 Logging

Logs should include:

- Timestamp.
- Severity.
- Application and subsystem.
- Request or execution identifier.
- Correlation identifier.
- Event or operation name.
- Structured context.

Secrets and sensitive payloads must be redacted.

### 15.2 Metrics

Initial metrics should include:

- Application availability.
- Request volume and latency.
- Database pool usage.
- Worker count.
- Queue depth.
- Task duration and failures.
- Event dispatch failures.
- Subsystem health.

### 15.3 Tracing

Tracing should connect related operations across API requests, subsystem services, database operations, worker executions, and external calls.

Instrumentation must remain optional for local development and must not require a hosted telemetry provider.

## 16. Testing architecture

Testing is a first-class implementation requirement.

### 16.1 Unit tests

Test domain logic and service behavior without external infrastructure where practical.

### 16.2 Integration tests

Test real interactions with:

- PostgreSQL.
- Database migrations.
- Storage backends.
- Task persistence.
- Event outbox.
- API dependencies.

### 16.3 Architecture tests

Enforce architectural boundaries.

Examples:

- Core must not import concrete infrastructure implementations.
- API modules must not access subsystem private repositories.
- Subsystems must not directly query other subsystem tables.
- Infrastructure adapters must implement their declared interfaces.
- Circular subsystem dependencies must be rejected.
- All public interfaces must have explicit types.

### 16.4 Acceptance tests

Acceptance tests must validate complete platform operations rather than isolated functions.

The initial acceptance suite must include application startup, configuration validation, database persistence, authentication, authorization, audit, and restart recovery.

### 16.5 Migration tests

The database schema must be buildable from an empty database through the migration chain.

Upgrade and downgrade behavior must be tested where downgrade is supported.

## 17. Development environment and deployment

The initial development environment should use Docker Compose for infrastructure dependencies.

The Python application may run directly in the development environment for faster iteration.

Initial infrastructure services:

- PostgreSQL.
- Optional Redis.
- Optional local telemetry collector.

The application and worker processes should be independently startable.

Development and production configuration must be separate.

The deployment must not require a cloud account.

Persistent volumes must be explicitly defined.

## 18. Dependency and package management

Dependencies must be explicitly declared and locked.

The project should distinguish:

- Required production dependencies.
- Optional infrastructure integrations.
- Development dependencies.
- Testing dependencies.
- Documentation dependencies.

Subsystems must not add duplicate or conflicting dependencies without review.

New infrastructure dependencies must be evaluated for:

- License compatibility.
- Maintenance status.
- Security history.
- Python compatibility.
- Runtime footprint.
- Local deployment suitability.
- Replaceability.

Optional integrations must not become mandatory platform dependencies accidentally.

## 19. Initial implementation milestones

### Milestone 1 — Repository and development foundation

Deliverables:

- Repository structure.
- Python package configuration.
- Dependency lock.
- Linting and formatting.
- Static typing configuration.
- Test framework.
- Development documentation.

Acceptance:

- Application package installs successfully.
- Tests execute.
- Linting and formatting checks pass.
- A clean development environment can be established reproducibly.

### Milestone 2 — Application bootstrap

Deliverables:

- FastAPI application factory.
- Lifespan manager.
- Configuration loading.
- Dependency container.
- Subsystem registry.
- Health endpoints.

Acceptance:

- Application starts and shuts down cleanly.
- Invalid configuration fails predictably.
- Subsystem dependency order is validated.
- Startup failures do not leave unmanaged resources.

### Milestone 3 — Database foundation

Deliverables:

- PostgreSQL integration.
- SQLAlchemy async engine.
- Session factory.
- Alembic.
- Migration conventions.
- Database health checks.

Acceptance:

- Empty database can be migrated.
- Application can persist and retrieve records.
- Database sessions are correctly scoped.
- Database connections close during shutdown.

### Milestone 4 — Identity, authorization, and audit foundation

Deliverables:

- Initial identity service integration.
- Organization context.
- Authorization interface.
- Audit interface.
- Foundational persistence.

Acceptance:

- A user can authenticate.
- A protected operation requires authorization.
- Unauthorized access is rejected.
- Security-relevant operations produce audit records.
- The result persists across application restarts.

### Milestone 5 — Shared infrastructure contracts

Deliverables:

- Storage interface.
- Initial filesystem adapter.
- Secrets interface and reviewed initial implementation.
- Task interface.
- Event interface.
- Runtime interface.

Acceptance:

- Storage can persist and retrieve artifacts.
- Storage implementations can be replaced without changing subsystem contracts.
- Secrets are encrypted and access-controlled.
- Infrastructure interfaces have integration tests.

### Milestone 6 — Durable execution foundation

Deliverables:

- PostgreSQL-backed task persistence.
- Worker lifecycle.
- Task leasing.
- Transactional outbox.
- Event dispatcher.
- Recovery handling.

Acceptance:

- Tasks survive application restarts.
- Expired leases can be recovered.
- Duplicate deliveries are handled safely.
- Events are eventually dispatched.
- Failed dispatches remain observable.

### Milestone 7 — Operational foundation

Deliverables:

- Structured logging.
- Metrics.
- Tracing.
- Readiness and liveness.
- Backup procedures.
- Deployment configuration.

Acceptance:

- Application operations are traceable.
- Sensitive values are redacted.
- Backup and restore are demonstrated.
- Health endpoints accurately represent readiness.

## 20. Initial database scope

The foundation should not attempt to define every subsystem table before those subsystem specifications are complete.

The first migrations should contain only the infrastructure and foundational records required by the initial implementation.

Candidate initial records include:

- Organizations.
- Users.
- Authentication sessions.
- Organization memberships.
- Roles and grants.
- Audit events.
- Subsystem registrations, if persistent registration is required.
- Task records.
- Task attempts.
- Outbox events.
- Idempotency records, where required.

Additional tables must be introduced by their owning subsystem.

The final schema must be reconciled against the Security, Workflow, Data Plane, and Platform API specifications before implementation is considered stable.

## 21. Architecture constraints

The following are mandatory implementation constraints once this specification is approved:

1. No unrestricted global database sessions.
2. No shared mutable application state without explicit lifecycle ownership.
3. No direct cross-subsystem database access.
4. No hidden authorization through prompts or LLM output.
5. No secrets embedded in component manifests or container images.
6. No Redis-only authoritative execution state.
7. No uncontrolled database schema creation during application startup.
8. No unbounded background tasks managed solely by the API process.
9. No synchronous CPU-intensive processing on the API event loop.
10. No direct infrastructure coupling in subsystem domain logic.
11. No silent startup success when mandatory dependencies fail.
12. No migration that silently destroys persistent user data.
13. No automatic activation of untrusted components.
14. No requirement for a vendor cloud connection during normal self-hosted operation.

## 22. Open implementation decisions

The following implementation details remain subject to confirmation. They do not reopen accepted architectural directions in Document 07.

1. Python dependency compatibility and the supported deployment/runtime matrix (the baseline language direction is Python 3.14+ under TADR-002).
2. Final repository layout and package naming.
3. Whether dependency injection uses a custom container or a lightweight established library.
4. Whether all subsystem registrations are static or support controlled dynamic registration.
5. Exact PostgreSQL version and supported installation modes.
6. Initial PostgreSQL-backed task queue schema and worker polling strategy (TADR-007).
7. Redis deployment and inclusion timing for its P1 transient-cache role (TADR-021); it is not required for the P0 foundation.
8. Exact event outbox schema and dispatcher behavior.
9. Detailed encryption key hierarchy, recovery, and rotation procedures for the native encrypted secrets backend (TADR-017).
10. Initial filesystem storage layout and permissions (the filesystem-first abstraction is selected by TADR-019).
11. Detailed local authentication and session implementation under the native identity direction (TADR-015).
12. API error and pagination standards.
13. Initial telemetry export behavior.
14. Worker process and deployment topology.
15. Exact development and production Compose layouts.

Any material change to an accepted direction must be recorded as a TADR revision. Narrow implementation details may be recorded as implementation ADRs linked from the relevant TADR.

## 23. Definition of foundation completion

The Platform Foundation is considered complete when a clean installation can:

1. Start the Zentronic application.
2. Validate configuration.
3. Connect to PostgreSQL.
4. Apply database migrations.
5. Register and initialize enabled subsystems.
6. Authenticate a local user.
7. Evaluate authorization for protected operations.
8. Record security-relevant audit events.
9. Persist data and retrieve it after restart.
10. Store and retrieve an artifact through the storage interface.
11. Protect and retrieve an authorized secret.
12. Submit and execute a durable background task.
13. Publish and dispatch an event through the outbox.
14. Report application and subsystem health.
15. Shut down without leaving unmanaged resources.

The foundation must also pass its automated unit, integration, architecture, and acceptance tests.

## 24. Relationship to subsequent specifications

This document establishes implementation infrastructure and conventions.

The following documents define the detailed subsystem behavior:

- Universal Component Specification.
- Data Plane Specification.
- Model Specification.
- Workflow Specification.
- Security Specification.
- Harness Runtime Specification.
- Platform Backend API Specification (Document 10).
- MCP Specification (planned future specification).
- Connector Specification (planned future specification).
- Observability and Operations Specification (planned future specification; operational telemetry ownership is established in Document 06).
- Resource Management Specification (planned future specification; current ownership boundaries are established in Document 06).
- Metering Specification (planned future specification; initial usage-ledger direction is recorded in Document 07).

Subsystem implementations must follow the foundation's conventions without moving subsystem-specific business logic into shared infrastructure.

The Harness Runtime Specification (Document 09) and Platform Backend API Specification (Document 10) define the current runtime and API contracts. The planned specifications above should be created when their implementation scope is scheduled; their absence does not invalidate responsibilities already assigned in the current specification set.


---

## 14. Resolved Identity, Authentication, and Authorization Implementation Baseline

This section is normative for the Phase 1 foundation and supplements the existing integration-point requirements.

### 14.1 Required dependencies

- `pwdlib[argon2]` is the password-hashing interface and Argon2id is the baseline algorithm.
- `PyJWT[crypto]` is the JWT implementation for short-lived API/service tokens that require signed, independently verifiable credentials.
- Opaque, digest-only server-managed sessions remain the default for first-party browser login; JWTs do not replace them.
- FastAPI security utilities provide request extraction and OpenAPI metadata, not the authorization policy engine.
- TOTP is the initial MFA factor. WebAuthn/passkeys are the preferred phishing-resistant factor and must not be declared implemented until their full relying-party lifecycle is tested.
- Dependency versions must be constrained and committed in the project's reproducible lockfile.

### 14.2 Protocol boundaries

The platform's local username/password login is not the OAuth 2.0 Resource Owner Password Credentials grant. That grant is prohibited. Third-party delegated user access is to use Authorization Code with PKCE when implemented. OIDC providers remain optional. Service credentials are issued to distinct service identities and do not inherit human privileges.

### 14.3 Phase 1 identity and security deliverables

Phase 1 must implement and test:
- Local account bootstrap and password authentication using Argon2id.
- Opaque browser sessions with digest-only storage, secure cookie handling, CSRF protection, idle/absolute expiry, rotation, logout, and revocation.
- TOTP MFA enrollment, verification, challenge, disablement, replay prevention, and single-use recovery codes.
- Mandatory MFA enforcement for platform/security administrators and configurable enforcement for organization administrators.
- Shared-state authentication rate limiting and generic authentication failures.
- Persisted organization-scoped roles, permissions, assignments, and explicit resource grants.
- RBAC plus ABAC/resource-context evaluation and deny-by-default enforcement in application services and protected API routes.
- JWT signing/verification helpers for explicitly scoped API/service token use, with fixed algorithm policy, issuer/audience/type/expiry validation, and key rotation strategy.
- Security audit events for authentication, MFA, session, recovery, and authorization-administration events.

### 14.4 Explicitly deferred

A complete OAuth authorization server, OIDC provider, external identity-provider federation, SAML, SCIM, enterprise directory synchronization, and production WebAuthn relying-party implementation are not prerequisites for local-first Phase 1 unless separately scheduled and fully tested. The architecture must not block them.

## 25. Foundational security implementation obligations

Apply SEC-P01–P19 and Security section 30 upon ratification. Bootstrap one
tenant/account for personal use without bypasses. Validate restricted runtime
roles, separate migration and privileged identities, tenant-aware constraints,
forced RLS where applicable, transaction-local context and pool cleanup.
Require secure transport configuration and explicit profile capability checks.
Maintain an inventory of tables, grants, trust boundaries and cryptographic
paths; test real restricted logins, recovery and negative cases before acceptance.

Apply Security section 30.5 to any oversight access: require explicit scoped
policy authorization, preserve ownership and tenant boundaries, audit privileged
access and deny implicit delegation. Unsupported oversight paths fail closed.
