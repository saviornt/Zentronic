# Zentronic Technical Architecture Decision Register

**Product:** Zentronic — An AI Harness Platform  
**Document ID:** Technical Architecture Decision Register  
**Version:** 0.1.0  
**Status:** Initial technical decision draft  
**Parent Specification:** Platform Architecture Baseline  
**Scope:** Resolution of infrastructure, persistence, messaging, workflow execution, security, identity, storage, runtime, deployment, resource scheduling, metering, and interoperability decisions.

---

## 1. Purpose

This document proposes the technical implementation decisions required to move Zentronic from its reconciled architecture baseline into implementation.

It identifies:

- The selected technical approach for each architectural decision.
- The reasoning behind each selection.
- Alternatives considered.
- Advantages and disadvantages.
- Dependencies between decisions.
- Implementation consequences.
- Validation requirements.
- Decisions that require prototyping before final commitment.

This document supplements the Platform Architecture Baseline (Document 06). It does not redefine its architectural contracts. The detailed TADR headings are the canonical identifiers; the Decision Summary and every phase/prototype reference must use those same IDs.

## 2. Decision Status and Classification

Each decision has one of the following statuses:

| Status | Meaning |
|---|---|
| Accepted | Approved technical direction; implementation may proceed |
| Accepted with validation | Selected direction; a prototype or benchmark must validate it |
| Deferred | Intentionally postponed until a dependency or requirement exists |
| Rejected | Evaluated and excluded from the current architecture |
| Superseded | Replaced by a newer decision |

Each decision also has an implementation priority:

- **P0:** Required before foundational implementation.
- **P1:** Required before the relevant subsystem reaches production readiness.
- **P2:** Required before distributed or advanced deployments.
- **P3:** Future capability.

---

## 3. Decision Summary

The following is the proposed initial technical baseline.

| ID | Decision | Selected direction | Priority |
|---|---|---|---|
| TADR-001 | Application architecture | Modular monolith | P0 |
| TADR-002 | Primary language | Python 3.14+ | P0 |
| TADR-003 | API framework | FastAPI | P0 |
| TADR-004 | Data validation | Pydantic v2 | P0 |
| TADR-005 | Relational persistence | PostgreSQL | P0 |
| TADR-006 | ORM and migrations | SQLAlchemy 2 async and Alembic | P0 |
| TADR-007 | Initial task durability | PostgreSQL-backed task queue | P0 |
| TADR-008 | Event delivery | Transactional outbox and event dispatcher | P0 |
| TADR-009 | Distributed messaging | NATS JetStream adapter, deferred | P2 |
| TADR-010 | Workflow execution | Native durable workflow engine | P0 |
| TADR-011 | Workflow state persistence | PostgreSQL | P0 |
| TADR-012 | Workflow backend dependency | Temporal remains an optional future evaluation; native workflow contracts remain engine-independent | — |
| TADR-013 | Authorization | Native deterministic RBAC/ABAC engine | P0 |
| TADR-014 | External policy engine | OPA integration, deferred | P2 |
| TADR-015 | Identity | Native local identity service | P0 |
| TADR-016 | External identity | Optional OIDC | P1 |
| TADR-017 | Secrets | Native encrypted secrets interface and local backend | P0 |
| TADR-018 | External secrets backend | OpenBao adapter, deferred | P2 |
| TADR-019 | Artifact storage | Replaceable storage abstraction; filesystem first | P0 |
| TADR-020 | Object storage | S3-compatible backend adapter | P1 |
| TADR-021 | Cache | Redis for transient state and cache | P1 |
| TADR-022 | Vector search | pgvector initially | P1 |
| TADR-023 | Analytical processing | Parquet, DuckDB, Polars | P1 |
| TADR-024 | Component runtime | OCI-compatible runtime interface | P0 |
| TADR-025 | Initial container platform | Docker and Docker Compose | P0 |
| TADR-026 | Runtime alternatives | Podman and Kubernetes adapters, deferred | P2 |
| TADR-027 | Model integration | Provider adapter architecture | P0 |
| TADR-028 | Model routing | Capability-based model profiles | P0 |
| TADR-029 | Model artifact/runtime boundary | Model artifacts and runtime deployments remain separate | P0 |
| TADR-030 | API compatibility | Versioned REST API and schema contracts | P0 |
| TADR-031 | Configuration | Typed layered configuration | P0 |
| TADR-032 | Tenant model | Organization-scoped logical isolation | P0 |
| TADR-033 | Distributed execution | Node manager and placement scheduler, deferred | P2 |
| TADR-034 | Observability | OpenTelemetry | P1 |
| TADR-035 | Usage metering | Native usage event ledger | P1 |
| TADR-036 | Backup and recovery | Coordinated database and artifact backup | P1 |
| TADR-037 | Harness autonomy | Independent runtime with bounded, scoped local operation | P1 |

---

## 4. Application Architecture Decisions

### TADR-001: Modular Monolith

<badge color="success">Accepted</badge> <badge>Priority P0</badge>

**Decision**

Implement the initial Zentronic backend as a modular monolith.

Subsystems remain independently structured, with explicit interfaces and ownership boundaries, but share an application deployment where appropriate.

**Rationale**

The initial platform needs many cooperating subsystems. Starting with independently deployed microservices would introduce:

- Service discovery.
- Distributed authentication.
- Network failure handling.
- Deployment complexity.
- Distributed transactions.
- Additional monitoring.
- More infrastructure to maintain.

These costs do not provide sufficient early value.

**Required architectural constraints**

- Each subsystem owns its domain models.
- Each subsystem owns its database schema and migrations.
- Subsystems expose explicit application interfaces.
- Cross-subsystem operations use service interfaces.
- Cross-subsystem database writes are prohibited.
- Infrastructure dependencies are injected through adapters.
- Execution workers may run separately from the central API.

**Alternatives considered**

| Alternative | Assessment |
|---|---|
| Full microservices | Rejected for initial implementation due to operational complexity |
| Single unstructured application | Rejected because it creates tight coupling |
| Modular monolith | Selected |

**Consequences**

The architecture must be modular by design, not merely by folder naming.

Future service extraction must be possible without rewriting the subsystem's public contracts.

### TADR-002: Python 3.14+

<badge color="success">Accepted</badge> <badge>Priority P0</badge>

**Decision**

Use Python 3.14+ as the primary application language.

**Rationale**

Python provides a strong ecosystem for:

- AI and model integration.
- Data processing.
- API development.
- Workflow orchestration.
- Component adapters.
- Scientific computing.
- Hardware and inference integrations.

**Implementation constraints**

- Use type annotations.
- Use asynchronous interfaces for I/O-bound services.
- Avoid blocking the event loop.
- Use process workers for CPU-bound work where appropriate.
- Keep provider-specific code behind adapters.
- Pin and validate dependency versions.
- Test Python 3.14 compatibility of critical dependencies.

Native libraries and model runtimes may use other languages where justified.

Python is the primary platform implementation language, not a requirement that every runtime be Python.

### TADR-003: FastAPI

<badge color="success">Accepted</badge> <badge>Priority P0</badge>

**Decision**

Use FastAPI for the platform's HTTP API.

**Responsibilities**

- HTTP routing.
- Request validation.
- Authentication middleware integration.
- API dependency injection.
- OpenAPI generation.
- Error response handling.
- Administrative and subsystem API exposure.

Use FastAPI lifespan management for application startup and shutdown.

Avoid application initialization as an uncontrolled collection of import-time side effects.

### TADR-004: Pydantic v2

<badge color="success">Accepted</badge> <badge>Priority P0</badge>

**Decision**

Use Pydantic v2 for external API schemas, configuration validation, component manifests, workflow definitions, and structured contracts.

Domain models should remain conceptually independent of API serialization.

Pydantic models must not automatically become database models or the sole representation of domain state.

---

## 5. Persistence and Database Decisions

### TADR-005: PostgreSQL as Primary Database

<badge color="success">Accepted</badge> <badge>Priority P0</badge>

**Decision**

PostgreSQL is the authoritative relational database for the initial platform.

**Responsibilities**

- Component metadata.
- Harness metadata.
- Model metadata.
- Workflow definitions.
- Workflow execution state.
- Task execution records.
- Security identities.
- Authorization policies.
- Data Plane catalog metadata.
- Audit metadata.
- Usage metering records.
- Configuration and resource metadata.

**Important boundary**

Using one PostgreSQL deployment does not mean all subsystems share ownership of all tables.

Each subsystem must own its schemas, migrations, and repository interfaces.

Cross-subsystem operations must use service contracts.

**Alternatives considered**

- SQLite: useful for tests and small local tools, but not the preferred primary database for the complete platform.
- SurrealDB: not selected as the primary control-plane database because PostgreSQL provides a more established relational foundation for this architecture.
- Multiple databases per subsystem: deferred until isolation or scale justifies the additional operational burden.

### TADR-006: SQLAlchemy 2 Async and Alembic

<badge color="success">Accepted</badge> <badge>Priority P0</badge>

**Decision**

Use SQLAlchemy 2 async for relational persistence and Alembic for schema migrations.

**Implementation requirements**

- Use explicit asynchronous sessions.
- Avoid synchronous database operations inside asynchronous request paths.
- Keep repositories within their owning subsystem.
- Use explicit transaction boundaries.
- Use database constraints for integrity.
- Use migrations rather than application-startup table creation.
- Support controlled startup and migration ordering.

Application services must not depend directly on database implementation details.

### TADR-007: PostgreSQL-Backed Initial Task Queue

<badge color="success">Accepted with validation</badge> <badge>Priority P0</badge>

**Decision**

Use PostgreSQL as the initial durable task queue backend.

Implement task claiming and leasing using transactional database operations, including `SELECT ... FOR UPDATE SKIP LOCKED` where appropriate.

**Why**

The initial platform does not require a separate distributed messaging cluster to run durable tasks.

PostgreSQL already provides:

- Transactions.
- Durable persistence.
- Row locking.
- Recovery.
- Task history.
- Consistent integration with workflow state.

**Task record requirements**

Each task must support:

- Task identity.
- Execution identity.
- Task type.
- Payload reference.
- Status.
- Priority.
- Attempt count.
- Availability time.
- Lease expiration.
- Worker identity.
- Idempotency key.
- Error information.
- Creation and completion timestamps.

**Delivery semantics**

The initial system must assume at-least-once task delivery.

Workers must acknowledge successful completion.

Expired leases must be eligible for recovery.

A worker failure must not permanently lose a task.

**Validation requirement**

Prototype concurrent workers, task claiming, expired lease recovery, retry behavior, and database load before production acceptance.

### TADR-008: Transactional Outbox

<badge color="success">Accepted</badge> <badge>Priority P0</badge>

**Decision**

Use a transactional outbox for events that must reliably reflect committed database changes.

**Implementation**

The owning subsystem writes:

1. Its domain state change.
2. The corresponding outbox event.

Both writes occur within the same database transaction.

A dispatcher subsequently publishes the event to authorized consumers.

**Rationale**

This avoids the inconsistency where a database operation succeeds but its associated event is lost.

**Requirements**

- Durable outbox records.
- Delivery attempts.
- Consumer idempotency.
- Dead-letter handling.
- Event versioning.
- Retention and cleanup policies.

Outbox publication may result in duplicate delivery. Consumers must handle duplicates.

### TADR-009: NATS JetStream for Future Distributed Messaging

<badge color="info">Deferred</badge> <badge>Priority P2</badge>

**Decision**

Define a messaging adapter so NATS JetStream can be introduced when distributed messaging requirements justify it.

Do not make NATS mandatory for the first single-node implementation.

**Why defer it**

A separate messaging system adds operational requirements:

- Deployment.
- Monitoring.
- Authentication.
- Persistence configuration.
- Backup.
- Recovery.
- Version upgrades.

PostgreSQL-backed task and event infrastructure is sufficient for the first implementation stage if validated.

**Introduction triggers**

Reconsider NATS when:

- Multiple execution nodes need independent task consumption.
- Event throughput exceeds the practical database-backed design.
- Independent event consumers require durable streams.
- Workloads require more flexible routing and fan-out.
- Database contention becomes measurable.

The event contracts must remain unchanged when the transport is replaced.

---

## 6. Workflow Architecture Decisions

### TADR-010: Native Zentronic Workflow Engine

<badge color="success">Accepted</badge> <badge>Priority P0</badge>

**Decision**

Build and maintain the Zentronic workflow definition, validation, API, and execution engine.

Do not make n8n a mandatory dependency.

**Rationale**

Workflow execution is a core platform capability.

Zentronic requires direct control over:

- Component invocation.
- Harness invocation.
- Model routing.
- MCP authorization.
- Data Plane access.
- Workflow identity.
- Execution state.
- Permissions.
- Usage metering.
- Recovery.

A native engine provides a stable contract across local and managed deployments.

### TADR-011: PostgreSQL Workflow State

<badge color="success">Accepted</badge> <badge>Priority P0</badge>

**Decision**

Persist authoritative workflow execution state in PostgreSQL.

The database must hold:

- Workflow execution records.
- Task execution records.
- Task attempts.
- Execution transitions.
- Signals.
- Approval records.
- Retry schedules.
- Recovery information.
- Relevant idempotency records.

Workers must be replaceable without losing execution state.

**Workflow engine requirements**

The Phase 2 core implementation must support:

- Sequential tasks.
- Parallel branches.
- Conditions using a deterministic, restricted expression language.
- Bounded loops.
- Subworkflows pinned to immutable workflow versions.
- Wait and authorized signal operations.
- Human approvals.
- Retry and timeout policies.
- Execution suspension and cancellation.
- Recovery after worker failure.
- Typed task-handler registration and invocation.

Model, harness, MCP, connector, component, and Data Plane invocation task handlers are enabled only when their owning subsystem publishes a stable, authorized contract and acceptance tests. Workflow must not implement those subsystems, reach into their databases, or register placeholder/no-op production handlers. Explicit test doubles may be used only in contract tests.

**Deferred**

Advanced distributed workflow features and an external execution backend are deferred until the native implementation has been validated.

### TADR-012: No Mandatory Temporal Dependency

<badge color="info">Deferred</badge> <badge color="danger">n8n not required</badge>

**Decision**

Temporal may be evaluated as an optional execution backend in the future.

It is not required for the initial architecture.

The native workflow contracts must remain independent of any specific execution engine.

**Evaluation criteria**

- Workflow durability.
- Python integration.
- Deployment complexity.
- Resource overhead.
- Licensing.
- Operational maturity.
- Local-first compatibility.
- Recovery behavior.
- Long-running execution support.
- Integration with Zentronic authorization.

The platform should not adopt an external engine merely to avoid implementing a small initial feature set.

---

## 7. Security and Identity Decisions

### TADR-013: Native RBAC/ABAC Authorization Engine

<badge color="success">Accepted</badge> <badge>Priority P0</badge>

**Decision**

Implement a native deterministic authorization engine with RBAC and ABAC capabilities.

**Initial model**

RBAC provides reusable role assignments.

ABAC provides contextual constraints involving:

- Principal.
- Resource.
- Operation.
- Namespace.
- Organization.
- Environment.
- Resource attributes.
- Execution context.
- Explicit restrictions.

**Policy design requirements**

Policies must be:

- Declarative.
- Versioned.
- Validated.
- Deterministic.
- Testable.
- Auditable.
- Deny-by-default.

Do not permit arbitrary Python execution inside authorization policies.

**Enforcement**

The shared authorization interface must be called at protected resource boundaries.

The system must not rely on the API gateway alone to enforce every internal operation.

### TADR-014: OPA as an Optional Future Policy Adapter

<badge color="info">Deferred</badge> <badge>Priority P2</badge>

**Decision**

Do not introduce Open Policy Agent as a mandatory initial service.

Keep the authorization interface capable of supporting an external policy engine.

**Rationale**

OPA provides powerful policy functionality, but adds a separate service and policy management model.

The initial requirements can be met by a bounded native policy engine.

**Reconsider when**

- Enterprise policy complexity increases.
- External policy distribution becomes necessary.
- Multiple independent systems require shared policy evaluation.
- Policy authoring and compliance requirements exceed the native engine's practical scope.

### TADR-015: Native Local Identity

<badge color="success">Accepted</badge> <badge>Priority P0</badge>

**Decision**

Implement local identity management and authentication as part of Zentronic.

A self-hosted installation must be operable without an external identity provider.

**Initial capabilities**

- Local user accounts.
- Secure password storage.
- Session management.
- API authentication.
- Service identities.
- Credential revocation.
- Administrative recovery.

Argon2id is the proposed password hashing baseline.

### TADR-016: Optional OIDC Integration

<badge color="success">Accepted</badge> <badge>Priority P1</badge>

**Decision**

Support OpenID Connect as an optional authentication integration.

External identity providers may be used by organizations that already operate centralized identity infrastructure.

OIDC integration must not replace Zentronic's own authorization model.

Authentication establishes who the principal is. Zentronic determines what that principal may access.

### TADR-017: Native Secrets Interface and Encrypted Local Backend

<badge color="success">Accepted with validation</badge> <badge>Priority P0</badge>

**Decision**

Implement a native Secrets Manager interface with an encrypted local storage backend.

**Requirements**

- Encryption at rest.
- Key separation.
- Secret versioning.
- Rotation.
- Revocation.
- Scoped access.
- Audit records.
- Secret redaction.
- Short-lived secret delivery where practical.

The encryption key must not be stored in plaintext alongside encrypted secret data.

A deployment-specific master key should be provided through an explicit protected configuration mechanism.

**Important**

The first implementation must include documented recovery procedures. Losing the master key must not be treated as a recoverable application-level error.

### TADR-018: OpenBao Integration

<badge color="info">Deferred</badge> <badge>Priority P2</badge>

**Decision**

Provide an adapter for OpenBao as a potential external secrets backend.

Do not require OpenBao for ordinary self-hosted installations.

Evaluate operational overhead and licensing before making it a recommended production dependency.

---

## 8. Data Plane and Storage Decisions

### TADR-019: Storage Backend Abstraction

<badge color="success">Accepted</badge> <badge>Priority P0</badge>

**Decision**

Create a storage abstraction with an initial local filesystem backend.

**Required interface capabilities**

- Upload.
- Download.
- Stream.
- Read ranges.
- Delete.
- Verify integrity.
- Retrieve metadata.
- Check availability.
- Manage immutable versions.

The interface must operate on logical artifact identifiers rather than physical filesystem paths.

### TADR-020: S3-Compatible Storage Adapter

<badge color="success">Accepted</badge> <badge>Priority P1</badge>

**Decision**

Implement an S3-compatible storage adapter for production and distributed deployments.

Do not bind the Data Plane to one particular object storage provider.

**Requirements**

- Multipart uploads.
- Resumable transfers where supported.
- Streaming downloads.
- Integrity verification.
- Object versioning or equivalent immutable artifact handling.
- Lifecycle policies.
- Storage quotas.
- Access control.

The specific object storage product remains an open implementation selection.

### TADR-021: Redis for Transient State and Cache

<badge color="success">Accepted</badge> <badge>Priority P1</badge>

**Decision**

Use Redis through `redis.asyncio` for appropriate transient workloads.

**Allowed uses**

- Cache.
- Short-lived coordination state.
- Rate limiting.
- Ephemeral locks where carefully designed.
- Temporary request state.
- Performance-oriented lookup data.

**Prohibited uses as sole authoritative storage**

- Workflow execution state.
- Component lifecycle records.
- Security identities.
- Audit records.
- Artifact metadata.
- Persistent generated artifacts.

A Redis outage must not destroy authoritative platform state.

### TADR-022: pgvector Initially

<badge color="success">Accepted with validation</badge> <badge>Priority P1</badge>

**Decision**

Use pgvector as the initial vector search implementation where appropriate.

**Rationale**

It reduces the initial infrastructure footprint and integrates with PostgreSQL.

The platform should expose a vector index interface to avoid coupling harnesses and components directly to pgvector-specific SQL.

**Future alternatives**

Dedicated vector databases may be evaluated if scale, indexing performance, or workload isolation requires them.

### TADR-023: Analytical Processing Stack

<badge color="success">Accepted</badge> <badge>Priority P1</badge>

**Decision**

Use:

- Parquet for columnar datasets and interchange.
- DuckDB for local analytical querying.
- Polars for data transformation and processing.

These tools are complementary rather than interchangeable.

They do not replace PostgreSQL as the authoritative control-plane database.

---

## 9. Runtime and Deployment Decisions

### TADR-024: OCI-Compatible Runtime Interface

<badge color="success">Accepted</badge> <badge>Priority P0</badge>

**Decision**

Define an OCI-compatible runtime abstraction.

The Component System and Harness Manager must use runtime interfaces rather than directly managing Docker-specific objects throughout application code.

**Required operations**

- Create.
- Configure.
- Start.
- Stop.
- Restart.
- Inspect.
- Health-check.
- Remove.
- Collect resource metrics.
- Apply resource limits.

Runtime-specific behavior belongs in adapters.

### TADR-025: Docker and Docker Compose Initially

<badge color="success">Accepted</badge> <badge>Priority P0</badge>

**Decision**

Use Docker and Docker Compose for the initial containerized deployment.

The platform must use secure runtime defaults:

- Non-root execution.
- Dropped capabilities.
- Restricted mounts.
- Restricted networking.
- Resource limits.
- No privileged mode by default.
- Explicit secret access.

### TADR-026: Podman and Kubernetes Deferred

<badge color="info">Deferred</badge> <badge>Priority P2</badge>

**Decision**

Do not initially implement full Podman or Kubernetes support.

Preserve the runtime adapter boundary so they can be added later.

Kubernetes should be introduced only when actual distributed deployment requirements justify it.

---

## 10. Model System Decisions

### TADR-027: Provider Adapter Architecture

<badge color="success">Accepted</badge> <badge>Priority P0</badge>

**Decision**

All model providers must be integrated through provider adapters.

The Model System must not hardcode provider-specific behavior into harnesses or workflows.

Initial integration targets should include:

- Ollama.
- llama.cpp.
- OpenAI-compatible APIs.
- Custom HTTP-based model endpoints.

Provider-specific authentication, request formats, capabilities, and error handling belong inside their adapters.

### TADR-028: Capability-Based Model Profiles

<badge color="success">Accepted</badge> <badge>Priority P0</badge>

**Decision**

Workloads request functional model profiles instead of directly naming a specific model wherever practical.

Examples:

- `reasoning`
- `coding`
- `embedding`
- `vision`
- `transcription`

Each profile defines:

- Required capabilities.
- Optional capabilities.
- Input and output constraints.
- Context requirements.
- Performance constraints.
- Resource constraints.
- Allowed provider classes.
- Applicable security policies.

The Model Gateway selects an eligible deployment or provider.

Explicit model selection remains available for workloads requiring reproducibility or exact model behavior.

### TADR-029: Model Artifact and Runtime Separation

<badge color="success">Accepted</badge> <badge>Priority P0</badge>

**Decision**

Model artifacts are stored through the Data Plane.

Model deployment state is managed by the Model Runtime Manager.

Inference requests are handled through the Model Gateway.

The three responsibilities must remain separate.

---

## 11. API and Configuration Decisions

### TADR-030: Versioned REST API

<badge color="success">Accepted</badge> <badge>Priority P0</badge>

**Decision**

Use versioned REST APIs as the primary external platform interface.

Initial namespace:

`/api/v1/`

The API must provide:

- Typed request and response schemas.
- Consistent error formats.
- Authentication and authorization.
- Pagination.
- Filtering.
- Resource identifiers.
- Idempotency support for relevant operations.
- Documented compatibility behavior.

WebSocket or streaming interfaces may be introduced for execution status and live output where justified.

### TADR-031: Layered Typed Configuration

<badge color="success">Accepted</badge> <badge>Priority P0</badge>

**Decision**

Use validated, typed configuration with explicit ownership.

Configuration layers:

1. Platform defaults.
2. Deployment configuration.
3. Organization configuration.
4. Component configuration.
5. Harness configuration.
6. Workflow execution configuration.
7. Runtime configuration.

Secrets must be references, not plaintext values.

The system must be able to report the effective non-secret configuration and its source.

Configuration precedence must be deterministic and documented.

---

## 12. Tenancy and Isolation Decisions

### TADR-032: Organization-Scoped Logical Isolation

<badge color="success">Accepted with validation</badge> <badge>Priority P0</badge>

**Decision**

Use organizations as the primary logical ownership boundary.

A single-user self-hosted installation may begin with one implicit organization.

Resources should be associated with an organization where applicable.

The platform must distinguish:

- Organization ownership.
- User access.
- Harness-private storage.
- Component-private storage.
- Shared authorized resources.
- Platform-managed resources.

**Important**

Organization membership does not automatically grant unrestricted access to every resource owned by that organization.

Resource-level authorization remains mandatory.

**Managed cloud requirement**

Tenant isolation must be tested independently of self-hosted single-organization assumptions.

**Account-private ownership and rollout**

Ordinary user content defaults to account-private within the organization.
Organization-scoped category permissions cannot share a private object. Require
owner-approved, expiring, revocable object grants for ordinary sharing within
one organization. Separately authorized oversight under TADR-040 is not ordinary
sharing and does not require owner approval where governing policy permits it.
Treat ambiguous historical records as private to the verified owner until an
audited classification establishes another disposition. Preserve prior data and
evidence; deny access where ownership cannot be verified. Tenant-managed
resources retain their explicit policy.

Authenticate and authorize scope before binding it to a caller-owned database
transaction. Apply restricted database roles, row policies and tenant-aware
constraints on supported resources. Keep pre-authentication and operator
privileges separate. Preserve global audit append atomicity through a narrow
writer while restricting ledger export and verification. Use tenant-specific
vault keys wrapped by separately managed material, with historical readability
and tested restoration, plus account/resource data keys or reviewed equivalent
under Security §30.3. See [isolation design and acceptance matrix](../development/TENANT_ACCOUNT_ISOLATION.md).

---

## 13. Distributed Execution Decisions

### TADR-033: Deferred Distributed Node Manager

<badge color="info">Deferred</badge> <badge>Priority P2</badge>

**Decision**

Design the node identity and runtime capability contracts early, but defer a full distributed scheduler.

The first implementation should run on one node.

**Future node responsibilities**

- Registration.
- Authentication.
- Health reporting.
- Capability discovery.
- Resource reporting.
- Artifact cache management.
- Workload placement.
- Node revocation.

**Required architectural preparation**

Every runtime and workload must be associated with an execution environment and node identity where applicable.

A future distributed deployment must not require changing component package identities or workflow definitions.

---

## 14. Observability, Metering, and Recovery

### TADR-034: OpenTelemetry

<badge color="success">Accepted</badge> <badge>Priority P1</badge>

**Decision**

Use OpenTelemetry as the common instrumentation interface.

Instrument:

- API requests.
- Component lifecycle operations.
- Harness executions.
- Workflow executions.
- Task attempts.
- Model inference.
- Data access.
- Connector calls.
- External tool invocation.

Export backends must remain replaceable.

### TADR-035: Native Usage Event Ledger

<badge color="success">Accepted</badge> <badge>Priority P1</badge>

**Decision**

Implement a native usage event ledger.

Billing may be activated later, but the architecture must capture attributable usage from the beginning.

**Initial usage dimensions**

- Model input tokens.
- Model output tokens.
- Model execution duration.
- GPU time where measurable.
- CPU and memory usage where relevant.
- Artifact storage.
- Artifact transfer.
- Workflow execution.
- Component execution.
- External provider charges where available.

**Usage event requirements**

Each record should include:

- Event identity.
- Timestamp.
- Organization.
- Harness.
- Component or model deployment.
- Workflow execution where relevant.
- Resource category.
- Quantity.
- Unit.
- Source.
- Correlation identifier.

Metering records must be distinguishable from calculated invoices.

A usage event is not itself a billing charge.

### TADR-036: Coordinated Backup and Recovery

<badge color="success">Accepted with validation</badge> <badge>Priority P1</badge>

**Decision**

Implement a coordinated backup and recovery architecture.

It must account for:

- PostgreSQL.
- Artifact storage.
- Secrets and encryption keys.
- Configuration.
- Audit data.
- Deployment metadata.

Database and artifact backups must be consistent enough to restore referenced resources.

The platform must document:

- Recovery point objectives.
- Recovery time objectives.
- Backup verification.
- Restore testing.
- Encryption.
- Retention.
- Key recovery.

A backup that cannot be restored is not an acceptable backup.

---

## 15. Harness Autonomy Decision

### TADR-037: Independent Harness Runtime

<badge color="success">Accepted with validation</badge> <badge>Priority P1</badge>

**Decision**

Harnesses must be able to continue supported operations without requiring the central Workflow System to remain available.

**Operations that may continue**

Subject to their dependencies:

- Local inference.
- Local data processing.
- Local scheduled operations.
- Internal harness functions.
- Access to authorized local persistent state.
- Locally managed component interactions.

**Operations that may require the control plane**

- New component installation.
- Permission changes.
- New deployment provisioning.
- Administrative configuration changes.
- Access to resources requiring unavailable central services.

**Security constraint**

Control-plane unavailability must not cause a blanket authorization bypass.

Harnesses may continue using previously issued, bounded, locally verifiable authorization where the policy permits.

They must not invent new permissions or silently extend expired authority.

**Validation requirement**

Test a running harness through:

- API service outage.
- Workflow service outage.
- Messaging outage.
- Data Plane outage.
- Model Gateway outage.

Document which operations continue and which fail safely.

---

## 16. Implementation Dependency Order

The decisions above are not independent.

The following order minimizes rework.

### Phase 1: Platform foundation

Required decisions:

- TADR-001 through TADR-006.
- TADR-013.
- TADR-015.
- TADR-017.
- TADR-019.
- TADR-024.
- TADR-025.
- TADR-030.
- TADR-031.
- TADR-032.

Deliverables:

- Application structure.
- Database integration.
- Migration system.
- Core domain interfaces.
- Local identity.
- Authorization engine.
- Storage interface.
- Runtime adapter interface.
- Configuration system.
- API foundation.

### Phase 2: Durable execution

Required decisions:

- TADR-007.
- TADR-008.
- TADR-010.
- TADR-011.
- TADR-012.

Phase 1 already delivers the generic task queue, event outbox, and worker lifecycle. Phase 2 consumes those foundations; it does not rebuild them.

Deliverables:

- Workflow registry and immutable versioning.
- Workflow definition and graph validator.
- Workflow-owned execution state manager and coordinator.
- Workflow task scheduler and typed handler registry.
- Workflow-specific retry/idempotency integration and recovery behavior.

### Phase 3: Component and Data Plane

Required decisions:

- TADR-019.
- TADR-020.
- TADR-021.
- TADR-024.
- TADR-025.

Deliverables:

- Component registry.
- Component manifest validation.
- Dependency resolver.
- Installation manager.
- Data catalog.
- Artifact storage.
- Data Access Gateway.
- Component runtime provisioning.

### Phase 4: Model infrastructure

Required decisions:

- TADR-027.
- TADR-028.
- TADR-029.

Deliverables:

- Model registry.
- Model provider adapters.
- Model Gateway.
- Model profiles.
- Model artifact references.
- Model deployment management.
- Inference usage recording.

### Phase 5: Security and operational maturity

Required decisions:

- TADR-016.
- TADR-022.
- TADR-023.
- TADR-034.
- TADR-035.
- TADR-036.
- TADR-037.

Deliverables:

- External identity integration.
- External identity integration.
- Vector search and analytical processing.
- Observability and usage metering.
- Backup and recovery.
- Harness autonomy testing.

### Phase 6: Distributed architecture

Required decisions:

- TADR-009.
- TADR-014.
- TADR-018.
- TADR-026.
- TADR-033.

Deliverables:

- Distributed event messaging.
- Optional external policy engine.
- External secrets backend.
- Alternative runtime adapters.
- Node registration.
- Distributed scheduling.
- Artifact replication.

---

## 17. Required Technical Prototypes

The following prototypes should be completed before declaring the relevant technical decisions production-ready.

| Prototype | Objective | Decisions validated |
|---|---|---|
| POC-001 | Concurrent PostgreSQL task workers | TADR-007, TADR-011 |
| POC-002 | Transactional outbox and event replay | TADR-008 |
| POC-003 | Durable workflow restart after process failure | TADR-010, TADR-011 |
| POC-004 | RBAC/ABAC policy evaluation | TADR-013 |
| POC-005 | Encrypted secrets storage and recovery | TADR-017 |
| POC-006 | Filesystem and S3 storage adapters | TADR-019, TADR-020 |
| POC-007 | Component execution with runtime isolation | TADR-024, TADR-025 |
| POC-008 | Local model provider adapter and profile routing | TADR-027, TADR-028 |
| POC-009 | Harness operation during control-plane outage | TADR-037 |
| POC-010 | Coordinated artifact and database restore | TADR-036 |

### 17.1 Prototype acceptance

A prototype must include:

- Defined objective.
- Reproducible environment.
- Test scenarios.
- Measured results.
- Known limitations.
- Resource consumption.
- Failure behavior.
- Security considerations.
- Recommendation.

A successful demonstration is not sufficient by itself.

The prototype must validate the behavior relevant to the decision.

---

## 18. Risks and Mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| Modular monolith becomes tightly coupled | High | Enforce subsystem interfaces and database ownership |
| PostgreSQL becomes overloaded | High | Benchmark, isolate workloads, add adapters for future messaging |
| Workflow retries duplicate external actions | High | Idempotency, reconciliation, compensation |
| Native authorization becomes too complex | High | Keep policy language bounded and testable |
| Secrets master key is lost | Critical | Protected backup and documented recovery |
| Shared artifact storage leaks data | Critical | Namespace enforcement and authorization at gateway |
| Component installation executes malicious code | Critical | Quarantine, verification, permissions, isolation |
| Model output triggers unauthorized operations | Critical | Enforce tool permissions outside the model |
| Redis becomes an accidental source of truth | Medium | Explicit transient-state policy |
| Distributed deployment is introduced too early | High | Require demonstrated operational need |
| Metering records are inconsistent | Medium | Durable usage event ledger and reconciliation |
| Backup restore produces inconsistent state | High | Coordinated snapshots and restore testing |

---

## 19. Governance and Decision Changes

Every significant technical decision must be recorded in this register or an associated Architecture Decision Record.

Each record should contain:

- Decision ID.
- Title.
- Status.
- Date.
- Context.
- Decision.
- Alternatives.
- Consequences.
- Validation evidence.
- Affected specifications.

A decision may be revised when new evidence demonstrates that the existing choice is unsuitable.

Changing a technical implementation must not silently change the platform's established architectural contracts.

For example, replacing PostgreSQL-backed task delivery with NATS must preserve:

- Task identity.
- Execution durability.
- At-least-once semantics.
- Retry behavior.
- Idempotency.
- Workflow recovery.
- Authorization boundaries.

---

## 20. Final Technical Baseline

The initial Zentronic implementation will use:

- Python 3.14+.
- FastAPI.
- Pydantic v2.
- SQLAlchemy 2 async.
- Alembic.
- PostgreSQL.
- PostgreSQL-backed durable task execution.
- Transactional outbox event delivery.
- A native durable workflow engine.
- Native RBAC/ABAC authorization.
- Local identity management.
- Encrypted secrets storage.
- A replaceable artifact storage abstraction.
- A local filesystem backend initially.
- An S3-compatible storage adapter.
- Redis for transient state and caching.
- pgvector for initial vector workloads.
- Parquet, DuckDB, and Polars for analytical workloads.
- OCI runtime abstraction.
- Docker and Docker Compose.
- Model provider adapters.
- Capability-based model routing.
- OpenTelemetry.
- A native usage event ledger.
- Coordinated backup and recovery.

The initial deployment target is a single self-hosted machine.

The architecture must preserve the ability to evolve toward distributed execution, managed cloud, alternative storage backends, and external infrastructure adapters without changing its fundamental resource and security contracts.

## 21. Cryptographic Security Profile

### TADR-038: Standard and bounded PQC-[beta] profiles

**Status:** Ratification candidate; runtime acceptance separate.

Standard is the secure compatible default. Initial opt-in beta requires TLS
1.3 X25519MLKEM768 at designated reference ingress and versioned ML-DSA-65
offline platform audit export. TLS certificate authentication remains classical;
existing service tokens retain pinned algorithm policy. Separate audit signing,
tenant vault and TLS custody. Reject classical-only negotiation on required
hybrid paths and Ed25519 evidence under ML-DSA-required policy. Preserve
historical readers, trust, rollback and recovery. Require provider, deployment,
interoperability and recovery evidence. See #114 and the preserved PQC research
and runtime evidence in docs/development.

## 22. Foundational security ratification

### TADR-039: Universal isolation and bounded execution authority

**Status:** Proposed for maintainer ratification; accepted with validation only
after approval and merge. **Priority:** P0 for current foundation and Workflow
surfaces; later-phase runtime and infrastructure capabilities remain staged.

Extend TADR-032 and TADR-037 with mandatory account privacy, explicit sharing and authorized oversight,
tenant-aware constraints, restricted database roles and externally enforced
non-escalating delegation. Retain pooled PostgreSQL initially; support future
bridged and siloed routing without changing logical ownership. Reject implicit
organization-wide private access, agent-held database credentials and
security-by-prompt. Session-context RLS is defense in depth, not containment
against arbitrary SQL by a compromised shared principal. Dedicated data
boundaries are required where that threat must be contained.

Retain local-first provider interfaces. OPA, Cedar, OpenFGA, SPIFFE/SPIRE,
external KMS and stronger sandbox adapters are evaluation candidates, not
selected dependencies. Require threat-model, interoperability, operational
cost and negative-test evidence before selection. TADR-038 defines the bounded cryptographic profile; implementation acceptance remains separate.

Validation: [security engineering and verification register](../development/SECURITY_VERIFICATION.md);
issues #114 and #115; runtime and distributed controls in their owning phases.

### TADR-040: Governance-aware account privacy

**Status:** Proposed for ratification through this PR. **Priority:** P0 semantics;
implementation staged by owning capability.

Compose native RBAC/ABAC with verified relationship predicates (ReBAC).
Reject both unrestricted administrator inheritance and absolute prohibition
of authorized oversight. Use standing, case-scoped, relationship-based and
emergency grants with independent audit and non-delegability by default.
Platform-managed envelope custody is initial; optional tenant-managed and
account-exclusive custody require separate validation. Preserve local-first
operation without mandatory external relationship or policy engines.
See Security section 30.5 and SV-09. No new provider dependency is selected.
