# Zentronic Platform Backend API Specification

**Product:** Zentronic — An AI Harness Platform  
**Document ID:** Platform Backend API Specification  
**Version:** 0.1.0  
**Status:** Initial technical specification draft  
**Parent Specification:** Platform Architecture Baseline  
**Scope:** Backend API architecture, frontend-to-backend communication, platform domain APIs, internal subsystem interfaces, external integrations, API security, versioning, reliability, and interoperability.

---

## 1. Purpose

This specification prososes the definititions of the API architecture and communication contracts used by Zentronic.

It establishes how:

- User-facing applications communicate with the platform backend.
- Platform subsystems expose their capabilities through stable domain APIs.
- Backend subsystems communicate with one another.
- External applications and third-party integrations interact with Zentronic.
- Synchronous and asynchronous operations are requested, executed, and observed.
- Authentication, authorization, validation, and auditing are enforced across API boundaries.

The objective is to establish a consistent API architecture that supports the initial modular-monolith deployment while allowing individual subsystems and interfaces to be distributed independently in the future.

This specification proposes API contracts and architectural responsibilities. It does not define the complete implementation of each subsystem or the user-interface architecture.

## 2. Architectural Principles

The API architecture MUST follow these principles:

1. **Explicit boundaries:** Every API and interface has a defined purpose and owning subsystem.
2. **Backend authority:** Backend subsystems remain authoritative for domain state, business rules, and permissions.
3. **Frontend separation:** User-facing applications communicate through a dedicated frontend API boundary.
4. **No direct database access:** Frontend clients and external integrations never access platform databases directly.
5. **Modular monolith compatibility:** Internal subsystem communication does not require network requests when an application-service interface is sufficient.
6. **Versioned contracts:** Externally consumed interfaces use explicit compatibility and versioning rules.
7. **Deterministic security:** Authentication, authorization, validation, and policy enforcement never depend solely on LLM instructions.
8. **Asynchronous operation support:** Long-running operations must not require a continuously open HTTP request.
9. **Consistent observability:** Requests and operations must be traceable across subsystem boundaries.
10. **Replaceable infrastructure:** Transport and implementation choices must not become inseparable from domain contracts.
11. **Local-first operation:** API functionality must support fully self-hosted deployments without mandatory external services.
12. **Least privilege:** API clients and internal components receive only the permissions necessary for their operations.

## 3. API Architecture Overview

Zentronic will use four logical API and communication layers.

### 3.1 Presentation Client Layer

The Presentation Client Layer consists of applications that interact with Zentronic on behalf of users or authorized systems.

Expected clients include:

- Web application.
- Desktop application.
- Mobile application.
- Command-line interface.
- Developer tools and SDKs.
- External applications.
- Authorized automation clients.

These clients MUST NOT communicate directly with internal databases, container runtimes, private subsystem implementations, or unrestricted infrastructure interfaces.

Their primary integration point is the Frontend API.

### 3.2 Frontend API Layer

The Frontend API Layer provides a client-oriented interface between user-facing applications and platform functionality.

It follows the Backend-for-Frontend (BFF) architectural pattern.

Its responsibilities include:

- Aggregating data from multiple platform subsystems.
- Providing frontend-oriented response structures.
- Managing frontend-specific API contracts.
- Resolving user and organization context.
- Integrating authentication and session mechanisms.
- Managing frontend-facing pagination and filtering.
- Providing real-time update connections.
- Coordinating multi-subsystem application operations where appropriate.
- Normalizing API errors.
- Enforcing frontend-specific request validation and rate limits.

The Frontend API MUST NOT become an alternative implementation of platform business logic.

Domain rules, authoritative authorization decisions, and state transitions remain owned by their respective subsystems.

#### 3.2.1 Initial Implementation

The Frontend API will initially operate as a logical module within the Zentronic modular monolith.

It does not require a separate deployment, container, or microservice.

Its implementation must nevertheless maintain a clear boundary so that it can be independently scaled or extracted if future requirements justify doing so.

#### 3.2.2 Frontend API Responsibilities and Restrictions

The Frontend API MAY:

- Combine information from multiple subsystems.
- Translate domain responses into presentation-oriented structures.
- Provide dashboard-specific aggregate responses.
- Manage client-specific session behavior.
- Coordinate operations involving multiple domain APIs.
- Expose client-friendly status and progress information.

The Frontend API MUST NOT:

- Bypass subsystem authorization.
- Modify subsystem-owned database tables directly.
- Expose internal service credentials to clients.
- Expose container engine interfaces.
- Grant permissions based on frontend visibility.
- Implement competing versions of domain business rules.
- Return unrestricted internal objects or secret configuration.
- Treat frontend-provided organization identifiers as proof of authorization.

### 3.3 Platform Domain API Layer

The Platform Domain API Layer exposes the capabilities and operations owned by Zentronic's platform subsystems.

Each subsystem owns its domain contracts, validation rules, application operations, and authoritative state.

Examples include:

- Component Management API.
- Harness Runtime API.
- Workflow API.
- Model Management API.
- Data Plane API.
- MCP Management API.
- Identity and Security API.
- Resource Management API.
- Observability API.
- Metering API.

The Frontend API, CLI, external integrations, and authorized automation clients may consume these interfaces according to their assigned permissions and exposure policies.

A domain API does not automatically become publicly accessible simply because it exists.

### 3.4 Internal Communication Layer

The Internal Communication Layer defines how backend subsystems interact.

Communication mechanisms include:

- Direct application-service interfaces.
- Domain events.
- Integration events.
- Durable task queues.
- Internal messaging.
- Internal HTTP APIs where network boundaries require them.

The initial modular monolith should favor direct, typed application-service interfaces for synchronous operations.

Events and durable messaging should be used for asynchronous operations, decoupled processing, and state-change notifications.

Internal HTTP APIs should not be introduced merely to imitate a distributed architecture that does not yet exist.

## 4. API Boundary Model

The following boundaries must remain explicit.

| Boundary | Primary purpose | Intended consumers |
|---|---|---|
| Frontend API | UI-oriented communication | Web, desktop, mobile |
| Platform Domain APIs | Domain operations and resources | Frontend API, CLI, integrations |
| Internal Application Interfaces | Direct subsystem coordination | Backend subsystems |
| Internal Event Interfaces | Asynchronous communication | Backend subsystems and workers |
| External Integration APIs | Controlled third-party access | Authorized external applications |
| Administrative APIs | Platform administration | Authorized administrators |

These are logical boundaries, not necessarily separate deployments.

### 4.1 Public and Private API Classification

Every API operation MUST be classified as one of:

- **Frontend-facing:** Intended for user-facing clients.
- **External-facing:** Intended for authorized third-party clients.
- **Internal:** Restricted to platform backend components.
- **Administrative:** Restricted to administrative identities.
- **System-level:** Restricted to trusted runtime or infrastructure components.

The API classification must be declared in API documentation and enforced by the API security layer.

Internal endpoints MUST NOT become externally accessible through accidental router registration or reverse-proxy configuration.

## 5. API Transport and Protocols

### 5.1 REST API

REST over HTTPS will be the primary synchronous API transport.

It is appropriate for:

- Resource creation and retrieval.
- Configuration management.
- Component installation requests.
- Harness lifecycle operations.
- Workflow management.
- Model registration and deployment management.
- Artifact metadata management.
- Administrative operations.

The REST API will use JSON for ordinary structured request and response bodies.

Large binary artifact transfers may use dedicated streaming or object-storage transfer mechanisms.

### 5.2 HTTP Methods

The API will follow conventional HTTP semantics.

| Method | Intended use |
|---|---|
| GET | Retrieve resources or collections |
| POST | Create resources or initiate operations |
| PUT | Replace a resource representation |
| PATCH | Partially update a resource |
| DELETE | Delete or request removal of a resource |

GET requests MUST NOT produce domain-changing side effects.

DELETE operations must distinguish between removing a resource, requesting its removal, and permanently deleting associated persistent data.

### 5.3 WebSocket

WebSockets may be used for bidirectional communication when persistent two-way interaction is required.

Potential use cases:

- Interactive harness sessions.
- Interactive agent sessions.
- Live terminal or execution interfaces.
- Bidirectional runtime interaction.
- Real-time collaborative operations.

WebSocket connections MUST use authenticated identities and explicit authorization scopes.

They must support connection expiration, revocation, resource limits, and reconnection behavior.

### 5.4 Server-Sent Events

Server-Sent Events (SSE) are the preferred initial mechanism for one-way server-to-client event streaming.

Potential use cases:

- Workflow execution progress.
- Harness lifecycle changes.
- Installation progress.
- Model deployment progress.
- Resource utilization updates.
- System notifications.
- Audit and activity feeds where authorized.

SSE should be preferred over WebSockets when clients only need to receive updates.

### 5.5 Internal Messaging

Internal messaging is intended for asynchronous backend communication.

The initial implementation may use PostgreSQL-backed durable queues and transactional outbox processing, consistent with the Technical Architecture Decision Register.

A future message-broker adapter may be introduced if operational requirements justify it.

Message delivery semantics, ordering, retry behavior, idempotency, and event versioning must be explicitly defined.

### 5.6 Protocol Selection

The platform MUST NOT use multiple transports unnecessarily.

Each integration should use the simplest transport that satisfies its requirements.

The transport implementation must remain separate from the domain contract wherever practical.

## 6. API URL and Namespace Conventions

### 6.1 Versioned API Prefix

The initial REST API namespace is:

`/api/v1/`

All externally consumed REST APIs MUST use an explicit version prefix.

Example:

`/api/v1/harnesses`

The version represents the API contract version, not the version of an individual subsystem or component.

### 6.2 Frontend API Namespace

The Frontend API should have a distinguishable namespace.

Proposed initial namespace:

`/api/v1/ui/`

Examples:

- `/api/v1/ui/dashboard`
- `/api/v1/ui/overview`
- `/api/v1/ui/activity`
- `/api/v1/ui/notifications`
- `/api/v1/ui/system-status`

These routes represent frontend-oriented resources and aggregate responses.

They MUST NOT be interpreted as replacements for the underlying domain APIs.

### 6.3 Domain API Namespaces

Proposed domain API route patterns include:

| Domain | Proposed namespace |
|---|---|
| Components | `/api/v1/components` |
| Installations | `/api/v1/installations` |
| Harnesses | `/api/v1/harnesses` |
| Workflows | `/api/v1/workflows` |
| Workflow executions | `/api/v1/workflow-executions` |
| Models | `/api/v1/models` |
| Model deployments | `/api/v1/model-deployments` |
| Model endpoints | `/api/v1/model-endpoints` |
| Artifacts | `/api/v1/artifacts` |
| Data resources | `/api/v1/data/resources` |
| MCP servers | `/api/v1/mcp-servers` |
| Connectors | `/api/v1/connectors` |
| Organizations | `/api/v1/organizations` |
| Users | `/api/v1/users` |
| Roles | `/api/v1/roles` |
| Policies | `/api/v1/policies` |
| Resources | `/api/v1/resources` |
| Usage | `/api/v1/usage` |
| Audit | `/api/v1/audit` |
| Operations | `/api/v1/operations` |

These are proposed route patterns, not implemented endpoints.

The final endpoint catalog must be reconciled against the ownership and resource models in the corresponding subsystem specifications.

### 6.4 Resource Naming

Resource names should:

- Use lowercase plural nouns.
- Use hyphens for multiword path segments.
- Use stable identifiers rather than display names.
- Avoid exposing internal database primary keys as public identifiers unless explicitly intended.
- Avoid encoding implementation details into resource paths.

Example:

`GET /api/v1/harnesses/{harness_id}`

### 6.5 Action Endpoints

Operations that represent explicit state transitions may use action-oriented subresources.

Examples:

- `POST /api/v1/harnesses/{harness_id}/start`
- `POST /api/v1/harnesses/{harness_id}/stop`
- `POST /api/v1/workflow-executions/{execution_id}/cancel`
- `POST /api/v1/installations/{installation_id}/rollback`

Action endpoints MUST invoke the owning subsystem's application operation rather than directly changing internal state.

## 7. Frontend API Specification

### 7.1 Purpose

The Frontend API provides a stable interface for user-facing applications.

Its purpose is to shield frontend clients from unnecessary backend complexity while preserving domain ownership and authorization.

The web, desktop, and mobile applications should be able to consume coherent application-level resources without independently coordinating every subsystem.

### 7.2 Frontend API Resource Categories

The Frontend API should support the following resource categories.

#### Dashboard

Proposed endpoints:

- `GET /api/v1/ui/dashboard`
- `GET /api/v1/ui/overview`
- `GET /api/v1/ui/system-status`

Dashboard responses may aggregate:

- Organization information.
- Installed components.
- Harness instance summaries.
- Active workflow executions.
- Model deployment status.
- Resource utilization.
- Recent notifications.
- System health.

The dashboard response is a read-oriented projection, not a separate authoritative database record.

#### Activity

Proposed endpoints:

- `GET /api/v1/ui/activity`
- `GET /api/v1/ui/activity/{activity_id}`

Activity entries may summarize relevant events from multiple domains.

The underlying audit records remain owned by the Audit subsystem.

#### Notifications

Proposed endpoints:

- `GET /api/v1/ui/notifications`
- `POST /api/v1/ui/notifications/{notification_id}/read`
- `POST /api/v1/ui/notifications/read-all`

Notification preferences and delivery mechanisms should be owned by the appropriate notification subsystem or module.

#### Frontend Preferences

Proposed endpoints:

- `GET /api/v1/ui/preferences`
- `PATCH /api/v1/ui/preferences`

These may include:

- Selected organization.
- Dashboard layout preferences.
- Display preferences.
- UI-specific preferences.
- Preferred interface settings.

Frontend preferences must not be used to store authorization decisions or security-sensitive configuration.

#### Application-Level Operations

The Frontend API may provide coordinated operations when a user action spans multiple domains.

For example, creating a harness from a marketplace component may involve:

1. Resolving a component version.
2. Checking compatibility.
3. Validating permissions.
4. Preparing an installation.
5. Creating or configuring a harness instance.
6. Requesting runtime provisioning.

The Frontend API may coordinate the user-facing request and provide an operation reference.

However, each domain subsystem remains responsible for its own business rules, persistence, authorization, and lifecycle transitions.

### 7.3 Response Composition

Aggregated responses must:

- Preserve source resource identifiers.
- Indicate partial data availability where relevant.
- Avoid hiding authorization failures.
- Distinguish missing resources from unavailable subsystems.
- Avoid returning misleading success states when a required operation failed.
- Include timestamps and status information where appropriate.
- Avoid exposing internal implementation details.

A dashboard should be able to return partial results if a nonessential subsystem is temporarily unavailable.

Critical failures must be clearly identified rather than silently omitted.

### 7.4 Frontend API Stability

Frontend response contracts may differ from domain response contracts.

They must nevertheless be documented and versioned.

Frontend-specific transformations must not alter the underlying meaning of domain statuses, resource identifiers, or security decisions.

A frontend application should not need to understand internal container identifiers, database schemas, or runtime adapter implementation details.

## 8. Platform Domain API Contracts

Each subsystem owns its domain API.

The following sections define the initial responsibilities and proposed API scope. The route catalog in this document is authoritative for external backend REST paths. Domain specifications may describe domain operations and illustrative route shapes, but must not publish conflicting external paths. Internal application interfaces and events are not REST endpoints and are catalogued separately.

### 8.1 Component Management API

Owned by Component Management.

Responsibilities:

- Component discovery.
- Component metadata retrieval.
- Component version inspection.
- Dependency information.
- Compatibility inspection.
- Installation requests.
- Installation status.
- Configuration management.
- Update and rollback operations.
- Removal requests.
- Installed component inventory.

Proposed endpoints:

- `GET /api/v1/components`
- `GET /api/v1/components/{component_id}`
- `GET /api/v1/components/{component_id}/versions`
- `POST /api/v1/installations`
- `GET /api/v1/installations/{installation_id}`
- `POST /api/v1/installations/{installation_id}/cancel`
- `POST /api/v1/installations/{installation_id}/rollback`
- `DELETE /api/v1/installations/{installation_id}`

Component discovery MUST NOT automatically install or execute a component.

Installation MUST follow the Universal Component Specification and Security Specification.

### 8.2 Harness Management and Runtime APIs

Harness Management owns harness-instance definitions, configuration, desired operational state, and administrative governance. Harness Runtime owns runtime-instance provisioning, supervision, runtime health, and runtime execution state.

**Harness Management endpoints**

- `GET /api/v1/harnesses`
- `POST /api/v1/harnesses`
- `GET /api/v1/harnesses/{harness_id}`
- `PATCH /api/v1/harnesses/{harness_id}`
- `DELETE /api/v1/harnesses/{harness_id}`

**Runtime operations**

- `POST /api/v1/harnesses/{harness_id}/runtime/start`
- `POST /api/v1/harnesses/{harness_id}/runtime/stop`
- `POST /api/v1/harnesses/{harness_id}/runtime/restart`
- `POST /api/v1/harnesses/{harness_id}/runtime/suspend`
- `GET /api/v1/harnesses/{harness_id}/runtime`
- `GET /api/v1/harnesses/{harness_id}/runtime/health`
- `GET /api/v1/harnesses/{harness_id}/executions`

The API must preserve the distinction between harness component, harness installation, harness instance, runtime instance, and runtime execution. Runtime management MUST NOT expose unrestricted container-engine operations to clients. The owning subsystem validates each state transition and authorization request.

#### 8.2.1 Harness invocation boundary

A harness invocation initiated by the platform Workflow System is a platform-level operation against a harness instance, not an instruction to manage the harness's internal agents.

The invocation contract MUST define, as applicable:

- Harness instance and published component version.
- Declared operation or capability and its input/output schema.
- Initiating principal and scoped execution identity.
- Granted permissions and authorized resource references.
- Workflow execution, platform task, and correlation identifiers.
- Deadline, timeout, cancellation, and idempotency semantics.
- Accepted, running, completed, failed, or otherwise supported operation status.
- Result references and structured error information.

The Workflow API owns the authoritative cross-harness workflow and platform task records. Harness Management owns harness-instance governance. Harness Runtime owns runtime-instance state and health. The harness owns its internal operation and agent execution state.

The platform API MUST NOT require clients or the Workflow System to inspect or mutate private harness agent definitions, agent sessions, internal task graphs, context, memory, or agent-level retry state. A harness may expose selected internal capabilities through its declared operation contract without exposing its internal orchestration implementation.

A separately installed Agent component may be invoked as its own platform task when its component contract permits. That is distinct from an agent that is private to a harness. All invocation paths MUST preserve platform authorization, resource limits, isolation, audit, and scoped identity. Delegation by a harness MUST NOT expand its granted permissions.

Cancellation, timeout, retry, and recovery semantics MUST be defined at the platform invocation boundary and coordinated with the harness contract. They MUST NOT imply guaranteed rollback of external side effects or instantaneous cancellation of every internal agent operation.

### 8.3 Workflow API

Owned by Workflow.

Responsibilities:

- Workflow definitions.
- Workflow validation.
- Workflow versions.
- Workflow publication.
- Workflow execution.
- Execution status.
- Task execution information.
- Approval requests.
- Workflow signals.
- Cancellation and suspension.
- Execution history.

Proposed endpoints:

- `GET /api/v1/workflows`
- `POST /api/v1/workflows`
- `GET /api/v1/workflows/{workflow_id}`
- `PATCH /api/v1/workflows/{workflow_id}`
- `POST /api/v1/workflows/{workflow_id}/validate`
- `POST /api/v1/workflows/{workflow_id}/publish`
- `POST /api/v1/workflows/{workflow_id}/execute`
- `GET /api/v1/workflow-executions`
- `GET /api/v1/workflow-executions/{execution_id}`
- `POST /api/v1/workflow-executions/{execution_id}/cancel`
- `POST /api/v1/workflow-executions/{execution_id}/suspend`
- `POST /api/v1/workflow-executions/{execution_id}/resume`
- `GET /api/v1/workflow-executions/{execution_id}/tasks`
- `GET /api/v1/workflow-executions/{execution_id}/approvals`
- `POST /api/v1/workflow-executions/{execution_id}/signals`

Workflow API contracts MUST remain consistent with the Workflow Specification.

Workflow execution records are authoritative within Workflow. Harness execution records and model invocation records remain owned by their respective subsystems.

### 8.4 Model Management API

Owned by Model Management.

Responsibilities:

- Model registration.
- Model discovery.
- Model metadata.
- Model artifact references.
- Model deployment management.
- Model endpoint management.
- Model profiles.
- Provider configuration.
- Inference requests.
- Inference status.
- Model health.
- Model usage attribution.

Proposed endpoints:

- `GET /api/v1/models`
- `POST /api/v1/models`
- `GET /api/v1/models/{model_id}`
- `GET /api/v1/models/{model_id}/versions`
- `GET /api/v1/model-deployments`
- `POST /api/v1/model-deployments`
- `GET /api/v1/model-deployments/{deployment_id}`
- `POST /api/v1/model-deployments/{deployment_id}/start`
- `POST /api/v1/model-deployments/{deployment_id}/stop`
- `GET /api/v1/model-endpoints`
- `POST /api/v1/model-invocations`

Inference APIs may support synchronous and streaming responses where appropriate.

The Model Management API MUST preserve the distinction between model artifacts, model deployments, and model endpoints.

BYOM integrations must be supported through provider adapters and model profiles rather than hardcoded assumptions about one model vendor.

### 8.5 Data Plane API

Owned by the Data Plane.

Responsibilities:

- Artifact metadata.
- Artifact registration.
- Artifact upload and retrieval.
- Artifact versioning.
- Artifact integrity.
- Namespace access.
- Dataset metadata.
- Storage quotas.
- Retention and deletion requests.
- Authorized artifact references.

Proposed endpoints:

- `GET /api/v1/artifacts`
- `POST /api/v1/artifacts`
- `GET /api/v1/artifacts/{artifact_id}`
- `GET /api/v1/artifacts/{artifact_id}/versions`
- `POST /api/v1/artifacts/{artifact_id}/uploads`
- `GET /api/v1/artifacts/{artifact_id}/download`
- `DELETE /api/v1/artifacts/{artifact_id}`
- `GET /api/v1/data/namespaces`
- `GET /api/v1/data/quotas`

Large transfers should support streaming or scoped upload/download references.

Data access operations:

- `POST /api/v1/data/access/check`
- `GET /api/v1/data/access/grants`
- `GET /api/v1/data/access/grants/{grant_id}`

These routes expose Data Plane access mediation and grant inspection only. Security remains authoritative for policy and permission decisions, and callers cannot grant themselves access by invoking the Data Plane.

Artifact access must be authorized through the Data Access Gateway and applicable security policies.

Implemented artifact uploads are private to the creating account within the selected
organization. Owners need the applicable artifact permission. An active owner can
grant an individual tenant member `read` or `update` on one artifact by sending
`recipient_id`, `action`, and an absolute `expires_at` to
`POST /api/v1/artifacts/{artifact_id}/shares`. The response contains `share_id`
for `DELETE /api/v1/artifacts/{artifact_id}/shares/{share_id}`. Both mutations
require browser authentication and CSRF protection. Removing a membership revokes
the shares issued to that membership, including after rejoining. Only the owner
can grant or revoke shares or delete the artifact.

An inaccessible artifact returns 404 to other accounts. A share permits its
specific action on versions of the same artifact until expiry or revocation.
Organization roles and ordinary authorization grants do not share private
artifacts. Existing artifacts preserve their recorded owners and content.
An already authorized download may finish after the share is revoked.


The API MUST NOT expose unrestricted storage credentials or unrestricted filesystem paths.

### 8.6 MCP Management API

Owned by MCP Management.

Responsibilities:

- MCP server registration.
- MCP server discovery.
- MCP server configuration.
- MCP server lifecycle.
- Tool discovery.
- Permission management.
- Connection status.
- Health and audit information.

Proposed endpoints:

- `GET /api/v1/mcp-servers`
- `POST /api/v1/mcp-servers`
- `GET /api/v1/mcp-servers/{server_id}`
- `PATCH /api/v1/mcp-servers/{server_id}`
- `POST /api/v1/mcp-servers/{server_id}/start`
- `POST /api/v1/mcp-servers/{server_id}/stop`
- `GET /api/v1/mcp-servers/{server_id}/tools`
- `GET /api/v1/mcp-servers/{server_id}/health`

MCP tool invocation must follow the MCP Gateway and Security Specification.

The existence of a registered tool does not grant permission to execute it.

### 8.7 Identity and Security API

Owned by Identity and Security.

Responsibilities:

- User identity.
- Organization membership.
- Authentication integration.
- Session management.
- Roles and permissions.
- Policy administration.
- API credentials.
- Access revocation.
- Security configuration.
- Audit integration.

Proposed endpoints:

- `/api/v1/auth/...`
- `/api/v1/users/...`
- `/api/v1/organizations/...`
- `/api/v1/roles/...`
- `/api/v1/policies/...`
- `/api/v1/api-credentials/...`
- `POST /api/v1/service-identities`
- `GET /api/v1/service-identities`
- `POST /api/v1/service-identities/{service_identity_id}/credentials/rotate`
- `DELETE /api/v1/service-identities/{service_identity_id}`
- `POST /api/v1/auth/service-token`

Service identity administration MUST require an authenticated human principal, organization authorization, and CSRF protection for browser-session mutations. The service-token exchange endpoint authenticates client credentials without a browser session, applies shared throttling, and returns a short-lived scoped access token with `Cache-Control: no-store`.

Each exchanged token is bound to its persisted client credential. Protected
requests verify that the credential and its tenant-bound identity are active and
that the token's scopes are still allowed. Rotation, credential expiration and
identity revocation invalidate associated bearer tokens. Deploy the issuer and
verifiers together. Clients with an access token minted before credential binding
must exchange their existing active credential for a fresh token.

Public task state and cancellation require the task's recorded account or
service submitter within the tenant, together with the applicable permission.
A missing or inaccessible task returns 404. Internal work without a public
submitter remains accessible through its owning platform operation.
A caller-supplied idempotency key is scoped to the tenant and submitter.
Existing tasks retain their original IDs and submitter metadata.


Exact authentication, credential, role, and policy semantics must remain consistent with the Security Specification.

The Platform Backend API Specification does not redefine security policy semantics.

### 8.8 Resource Management API

Owned by Resource Management.

Responsibilities:

- Resource discovery.
- Resource capacity.
- CPU and memory utilization.
- GPU and VRAM availability.
- Resource allocation.
- Allocation status.
- Resource quotas.
- Scheduling constraints.
- Node and runtime capacity.

Proposed endpoints:

- `GET /api/v1/resources`
- `GET /api/v1/resources/capacity`
- `GET /api/v1/resources/allocations`
- `GET /api/v1/resources/allocations/{allocation_id}`
- `GET /api/v1/resources/usage`

Allocation and actual consumption must remain distinct concepts.

The API must not promise resource isolation or precision that the underlying hardware and runtime cannot enforce.

### 8.9 Observability API

Owned by Observability.

Responsibilities:

- Health status.
- Metrics.
- Logs.
- Traces.
- System events.
- Operational diagnostics.

Proposed endpoints:

- `GET /api/v1/health`
- `GET /api/v1/health/readiness`
- `GET /api/v1/health/liveness`
- `GET /api/v1/metrics`
- `GET /api/v1/observability/events`

Detailed diagnostic access must be restricted according to role and permission.

Sensitive values, secrets, tokens, and private user data must not be exposed through operational APIs.

### 8.10 Metering API

Owned by Metering.

Responsibilities:

- Usage records.
- Usage summaries.
- Resource consumption attribution.
- Harness usage.
- Model inference usage.
- Storage usage.
- Workflow usage.
- Cost estimates.
- Billing-related records.

Proposed endpoints:

- `GET /api/v1/usage`
- `GET /api/v1/usage/summary`
- `GET /api/v1/usage/by-harness`
- `GET /api/v1/usage/by-model`
- `GET /api/v1/usage/by-workflow`

Usage records and calculated invoices must remain separate entities.

Self-hosted deployments must be able to operate without mandatory external billing infrastructure.

### 8.11 Canonical endpoint catalog and route reconciliation

The following catalog resolves the competing route proposals found in the domain specifications. These are the canonical proposed external REST paths for the current API baseline. A route family may be extended with standard item, version, action, or subresource routes only when the owning domain defines the contract.

| Domain capability | Canonical route family | Reconciliation rule |
|---|---|---|
| Component discovery | `/api/v1/components` | Component identity and package discovery; does not install or execute |
| Component installation | `/api/v1/installations` | Installation requests and installation state are distinct from runtime state |
| Harness management | `/api/v1/harnesses` | Harness definition and instance management; does not expose container-engine internals |
| Harness runtime | `/api/v1/harnesses/{harness_id}/runtime` | Runtime lifecycle and runtime-instance observations are owned by Harness Runtime |
| Harness executions | `/api/v1/harnesses/{harness_id}/executions` | Runtime execution records remain distinct from workflow executions |
| Workflow definitions | `/api/v1/workflows` | Definition, validation, publication, and immutable version management |
| Workflow versions | `/api/v1/workflows/{workflow_id}/versions` | Exact published workflow versions are addressable |
| Workflow triggers | `/api/v1/workflows/{workflow_id}/triggers` | Trigger configuration is owned by Workflow |
| Workflow executions | `/api/v1/workflow-executions` | Execution state is owned by Workflow; task attempts remain nested execution resources |
| Workflow approvals/signals | `/api/v1/workflow-executions/{execution_id}/approvals`, `/signals` | Approval and signal operations are execution-scoped and audited |
| Model catalog | `/api/v1/models` | Model metadata is distinct from model artifacts and deployments |
| Model providers | `/api/v1/model-providers` | Provider configuration and health are owned by Model |
| Model profiles | `/api/v1/model-profiles` | Capability-based routing profiles are owned by Model |
| Model deployments | `/api/v1/model-deployments` | Deployment lifecycle is owned by Model |
| Model endpoints | `/api/v1/model-endpoints` | Endpoint identity and health are distinct from deployments |
| Model invocations | `/api/v1/model-invocations` | Canonical invocation resource; generation, streaming, embedding, and reranking are operation modes, not competing top-level route families |
| Data resources | `/api/v1/data/resources` | Logical resources and versions are owned by Data Plane |
| Artifacts | `/api/v1/artifacts` | Artifact metadata, versions, upload/download operations are owned by Data Plane |
| Data namespaces | `/api/v1/data/namespaces` | Namespace ownership and access are mediated by Data Plane and Security |
| Data access mediation | `/api/v1/data/access` | Data Plane mediates access; Security owns authorization policy and grants |
| Datasets | `/api/v1/data/datasets` | Dataset and snapshot operations are owned by Data Plane |
| MCP servers | `/api/v1/mcp-servers` | Replaces the earlier ambiguous `/api/v1/mcp` route family |
| Identity and sessions | `/api/v1/auth`, `/api/v1/users`, `/api/v1/organizations` | Identity and authentication are owned by Security |
| Roles and policies | `/api/v1/roles`, `/api/v1/policies` | Authorization administration is owned by Security; policy evaluation remains server-side |
| API credentials | `/api/v1/api-credentials` | Credential lifecycle and revocation are owned by Security |
| Audit records | `/api/v1/audit/events` | Security owns authoritative audit records; access is separately authorized |
| Resource inventory and allocation | `/api/v1/resources` | Resource Management owns capacity and allocation; allocation is not actual usage |
| Operational health and diagnostics | `/api/v1/health`, `/api/v1/observability` | Observability owns operational telemetry; it is not the security audit authority |
| Usage and metering | `/api/v1/usage` | Metering owns usage records and summaries; billing/invoice semantics remain separate |
| Marketplace and publisher discovery | `/api/v1/marketplace` | Product distribution and publisher operations; detailed domain contract is planned future scope |
| Connectors | `/api/v1/connectors` | Connector management; detailed execution contract is planned future scope |
| Distributed nodes | `/api/v1/nodes` | Node registration and distributed placement are P2/future scope |
| Long-running operations | `/api/v1/operations` | Generic operation status is distinct from domain-owned workflow, harness, and model execution records |
| Secrets management | `/api/v1/secrets` | Secret metadata and controlled operations are owned by Security; secret values require stricter handling |
| Security monitoring and incidents | `/api/v1/security/events`, `/api/v1/security/alerts`, `/api/v1/security/incidents` | Security response records are not operational telemetry |
| Managed billing | `/api/v1/billing` | Managed-cloud billing is future scope; usage ledger remains independently owned by Metering |

#### Route decisions

1. `/api/v1/model-deployments` is canonical; the generic `/api/v1/deployments` proposal is not used because it obscures model ownership.
2. `/api/v1/mcp-servers` is canonical; the broad `/api/v1/mcp` proposal is retired from the external route catalog.
3. `/api/v1/data/resources` and `/api/v1/data/datasets` identify Data Plane resource types; `/api/v1/artifacts` is the canonical artifact collection. The broad `/api/v1/data` path is a namespace root, not a substitute for these resource collections.
4. `/api/v1/workflow-executions` is canonical for execution resources; workflow definitions remain under `/api/v1/workflows`.
5. `/api/v1/model-invocations` is canonical for invocation resources. Modality-specific request/stream behavior belongs in its request schema and response protocol.
6. Frontend/BFF routes may compose these domain operations but do not create new domain ownership or bypass domain authorization.
7. These paths describe the external API surface. Internal application-service interfaces and asynchronous event contracts are separate and must not be presented as HTTP endpoints.
8. `/api/v1/marketplace`, `/api/v1/connectors`, `/api/v1/nodes`, and `/api/v1/billing` represent planned or staged domains; their presence in the route catalog does not imply that their full domain specifications or implementations already exist.

Each route must have an OpenAPI operation with request/response schemas, authentication requirements, authorization policy reference, idempotency/concurrency behavior where applicable, error semantics, and sync/async completion semantics. Where details are not yet specified, the owning API section must identify them as open rather than infer them.


## 9. Internal Backend Interfaces

### 9.1 Purpose

Internal application interfaces provide direct communication between subsystems within the modular monolith.

They are not necessarily HTTP endpoints.

They should be expressed through typed Python interfaces, application services, and domain contracts.

### 9.2 Communication Rules

Subsystems MUST:

- Invoke another subsystem through its declared application interface.
- Respect ownership boundaries.
- Avoid direct access to another subsystem's private repositories or database tables.
- Avoid circular dependencies.
- Use stable shared contracts.
- Validate inputs at subsystem boundaries.
- Propagate correlation and trace context.
- Apply authorization where required.

Subsystems MUST NOT:

- Import private implementation modules from unrelated subsystems.
- Modify another subsystem's authoritative records directly.
- Depend on another subsystem's internal database schema.
- Use shared database access as a substitute for an application interface.

### 9.3 Application Service Contracts

Application services should represent explicit operations.

Examples include:

- `ComponentInstallationService.install(...)`
- `HarnessRuntimeService.start(...)`
- `WorkflowExecutionService.execute(...)`
- `ModelDeploymentService.deploy(...)`
- `ArtifactAccessService.authorize(...)`

These are illustrative contract names, not existing implemented APIs.

Interfaces should be typed and designed around domain operations rather than generic CRUD access.

### 9.4 Dependency Injection

Application services must receive their dependencies through explicit dependency injection.

The implementation should avoid unrestricted service locators and hidden global dependencies.

Subsystem interfaces should be registered during application construction or bootstrap.

The FastAPI application factory should register routers and dependencies before serving requests.

FastAPI lifespan should manage resource initialization and shutdown, not dynamically construct the public API after startup.

## 10. Event and Messaging Contracts

### 10.1 Event-Driven Communication

Events are used to communicate completed domain changes and operational transitions.

Examples:

- `component.installation.completed`
- `component.installation.failed`
- `harness.runtime.started`
- `harness.runtime.stopped`
- `workflow.execution.started`
- `workflow.execution.completed`
- `workflow.execution.failed`
- `model.deployment.ready`
- `model.deployment.failed`
- `artifact.registered`
- `artifact.revoked`
- `resource.allocation.changed`

Event names are proposed conventions.

### 10.2 Event Envelope

All platform integration events should follow a common envelope.

Proposed logical structure:

```json
{
  "event_id": "evt_01...",
  "event_type": "workflow.execution.completed",
  "event_version": 1,
  "occurred_at": "2026-11-29T12:00:00Z",
  "producer": "workflow",
  "organization_id": "org_01...",
  "correlation_id": "cor_01...",
  "causation_id": "cmd_01...",
  "subject": {
    "type": "workflow_execution",
    "id": "exec_01..."
  },
  "data": {}
}
```

The example is illustrative.

The event envelope must support:

- Globally unique event identifiers.
- Event type and schema version.
- Producer identity.
- Event occurrence timestamp.
- Organization or tenant scope where applicable.
- Correlation and causation identifiers.
- Resource identity.
- Versioned event data.

Events must not contain unrestricted secrets or unnecessary sensitive data.

### 10.3 Event Delivery Semantics

The initial event system should assume at-least-once delivery.

Consumers MUST be designed to tolerate duplicate events.

Exactly-once delivery across independent systems must not be assumed.

Consumers should use event identifiers and idempotent processing.

### 10.4 Transactional Outbox

Domain state changes that must reliably publish events should use a transactional outbox pattern.

The domain state change and outbox record should be committed within the same database transaction.

A dispatcher subsequently publishes the event.

This prevents a successful database transaction from silently losing its corresponding event.

### 10.5 Event Ordering

Event ordering guarantees must be explicitly defined.

Where ordering is required, it should be scoped to an aggregate or resource identity.

Global event ordering is not required and should not be assumed.

### 10.6 Event Retention

Event retention policies must be defined according to event purpose.

Durable workflow state and authoritative domain records must not depend solely on transient event retention.

### 10.7 External Webhooks

External webhooks should be treated as untrusted inbound requests.

They must support:

- Authentication or signature verification.
- Timestamp validation.
- Replay protection.
- Request size limits.
- Rate limits.
- Event schema validation.
- Delivery logging.
- Retry policies.
- Secret rotation.

Outbound webhook delivery should support retries and delivery status tracking.

Webhook delivery must not expose internal network resources or unrestricted platform endpoints.

## 11. Authentication and Authorization Integration

### 11.1 General Requirements

Every protected API operation must require an authenticated principal or an explicitly authorized system identity.

Authentication establishes identity.

Authorization determines whether that identity may perform the requested operation.

The API layer must not treat successful authentication as automatic permission to access every resource.

### 11.2 Identity Types

The API architecture must distinguish:

- Human user identity.
- Organization identity.
- API client identity.
- Service identity.
- Harness runtime identity.
- Workflow execution identity.
- External integration identity.
- Administrative identity.

These identities may be associated through explicit delegation or authorization relationships.

They must not be treated as interchangeable.

### 11.3 Organization Scope

Zentronic should support organization-scoped resource ownership.

A single-user installation may use an implicit organization.

The authenticated principal's authorized organization context must be resolved and validated by the backend.

A client-supplied organization identifier is a selection or routing hint, not proof of access.

### 11.4 Authorization Enforcement

Authorization must be enforced at the authoritative domain operation.

The Frontend API may perform early authorization checks to improve user experience, but those checks do not replace domain authorization.

The API security model must support:

- Role-based authorization.
- Attribute-based authorization.
- Resource ownership.
- Organization isolation.
- Scoped service identities.
- Delegated operations.
- Explicit permissions for sensitive operations.
- Revocation.

### 11.5 Delegated Execution

When a user requests a workflow or harness operation, the initiating identity must remain traceable.

A workflow or harness must execute under an explicitly scoped execution identity.

The system must retain the relationship between:

- Initiating principal.
- Execution identity.
- Organization context.
- Granted permissions.
- Requested operation.
- Resulting actions.

Background execution must not inherit unrestricted administrator permissions from the initiating user.

### 11.6 Authentication Mechanisms

The architecture should support:

- Secure browser sessions.
- OAuth 2.0 / OpenID Connect integration where appropriate.
- Scoped API credentials.
- Service-to-service authentication.
- Short-lived credentials.
- Credential revocation.

The initial self-hosted installation must not require a third-party identity provider.

Authentication implementation details and secret-management requirements remain governed by the Security Specification.

### 11.7 Credential Handling

Credentials MUST NOT:

- Be embedded in frontend source code.
- Be returned by ordinary resource, list, or read responses.
- Be included in ordinary logs.
- Be placed in component manifests as plaintext secrets.
- Be exposed through unrestricted environment inspection.
- Be copied into workflow execution records.

Credential issuance has narrowly scoped exceptions:

- Service identity creation and credential rotation MAY return the newly generated long-lived client secret exactly once to the authorized caller. The secret MUST NOT be retrievable again; only a one-way digest is persisted.
- `POST /api/v1/auth/service-token` MAY return a short-lived scoped access token after successful client-credential authentication. The response MUST use `Cache-Control: no-store` and `Pragma: no-cache`; the token MUST NOT be written to ordinary logs or browser persistent storage.
- Invalid service credentials MUST produce a generic authentication failure. Token issuance MUST be throttled and service identities MUST be checked for revocation when the token is used.

Secrets must otherwise be resolved through the Security and Secrets interfaces.

## 12. Standard Request and Response Contracts

Current secret endpoints operate on the creating account's private vault within
the selected organization. Accounts may use the same name independently.
Secret read, update and delete require the recorded owner and applicable
permission. A tenant role or a wildcard grant does not give another account
visibility into a private vault. Historical records retain their recorded
creator, ciphertext and audit history.

### 12.1 Content Types

Ordinary JSON APIs should use:

`Content-Type: application/json`

Responses should declare:

`application/json`

Binary transfers may use appropriate media types and streaming responses.

### 12.2 Standard Response Structure

The API should use consistent resource response conventions.

Example:

```json
{
  "data": {
    "id": "harness_01...",
    "type": "harness",
    "attributes": {
      "name": "Research Harness",
      "status": "running"
    }
  },
  "meta": {
    "request_id": "req_01..."
  }
}
```

This is a proposed response structure.

Not every endpoint must use an identical wrapper if a different structure is justified by streaming, binary transfer, or protocol requirements.

Consistency and documented exceptions are more important than enforcing unnecessary wrapping.

### 12.3 Timestamps

API timestamps should use ISO 8601 with explicit timezone information.

UTC should be the standard representation for stored and transmitted timestamps.

### 12.4 Identifiers

Resource identifiers should be stable and opaque.

The implementation may use UUIDs or another suitable identifier scheme.

Identifiers must not expose sensitive information or depend on database storage layout.

### 12.5 Null and Missing Values

The API must distinguish between:

- A field that is not present.
- A field explicitly set to null.
- A field with an empty collection.
- A field with an empty string.

PATCH semantics must define how these cases are interpreted.

### 12.6 Validation

All incoming requests must be validated before domain execution.

Validation should include:

- Schema validation.
- Type validation.
- Length and size constraints.
- Resource ownership checks.
- Version compatibility.
- Supported operation validation.
- Security policy validation.

Pydantic v2 is the proposed initial schema-validation technology.

## 13. Error Handling

### 13.1 Standard Error Structure

API errors should follow a consistent machine-readable format.

Proposed example:

```json
{
  "error": {
    "code": "resource_not_found",
    "message": "The requested harness was not found.",
    "details": [],
    "request_id": "req_01...",
    "retryable": false
  }
}
```

Error messages intended for clients must not expose internal stack traces, database queries, secret values, or infrastructure credentials.

### 13.2 HTTP Status Codes

The API should use conventional HTTP status codes.

| Status | Meaning |
|---|---|
| 200 | Successful request |
| 201 | Resource created |
| 202 | Operation accepted for asynchronous processing |
| 204 | Successful request with no response body |
| 400 | Invalid request |
| 401 | Authentication required or invalid |
| 403 | Authenticated but not authorized |
| 404 | Resource not found |
| 409 | State or resource conflict |
| 412 | Conditional request precondition failed |
| 413 | Request too large |
| 415 | Unsupported media type |
| 422 | Schema or semantic validation failure |
| 429 | Rate limit exceeded |
| 500 | Internal server error |
| 502 | Upstream dependency failure |
| 503 | Service temporarily unavailable |
| 504 | Upstream timeout |

The implementation must use status codes consistently.

### 13.3 Error Categories

Error codes should identify stable categories such as:

- `authentication_required`
- `permission_denied`
- `resource_not_found`
- `resource_conflict`
- `validation_failed`
- `dependency_unavailable`
- `operation_in_progress`
- `operation_failed`
- `quota_exceeded`
- `rate_limit_exceeded`
- `unsupported_version`
- `precondition_failed`

Error codes are part of the API contract and must be versioned and documented.

### 13.4 Retryability

Errors should indicate whether retrying is potentially appropriate.

Clients must not blindly retry operations that may have produced external side effects.

Idempotency keys and operation status inspection should be used where applicable.

## 14. Pagination, Filtering, and Sorting

### 14.1 Pagination

Collection endpoints must support pagination.

Cursor-based pagination is preferred for large, frequently changing collections.

Proposed parameters:

- `limit`
- `cursor`

Example:

`GET /api/v1/workflow-executions?limit=50&cursor=...`

Cursors should be opaque and must not expose internal database queries.

### 14.2 Filtering

Endpoints may support documented filters.

Examples:

- `status`
- `created_after`
- `created_before`
- `component_type`
- `harness_id`
- `workflow_id`
- `model_id`

Filtering must be restricted to explicitly supported fields.

Arbitrary database filtering is prohibited.

### 14.3 Sorting

Sorting should use documented fields and an explicit direction.

Proposed parameters:

- `sort`
- `order`

Default ordering must be deterministic.

Pagination and sorting must work together without silently duplicating or skipping records under normal consistency guarantees.

## 15. Idempotency and Concurrency

### 15.1 Idempotency

Operations that create resources or initiate potentially repeated actions should support idempotency keys.

Examples:

- Component installation.
- Harness provisioning.
- Harness start.
- Workflow execution submission.
- Model deployment.
- Artifact upload initiation.

Proposed header:

`Idempotency-Key: <unique-client-generated-value>`

The backend should associate the key with:

- Authenticated principal or client.
- Organization context.
- Operation.
- Request payload fingerprint.
- Resulting resource or operation.
- Expiration policy.

Reusing the same key with a different payload must produce a conflict.

The retention period must be configurable and documented.

Idempotency does not guarantee exactly-once execution of external side effects. Domain operations must still use their own idempotency and reconciliation mechanisms.

### 15.2 Optimistic Concurrency

Resources that support concurrent modification should expose version information.

ETag and If-Match headers are preferred for conditional updates.

Example:

`If-Match: "version-12"`

The server should reject updates based on stale versions with HTTP 412 or a documented conflict response.

### 15.3 State Transition Concurrency

Lifecycle operations must be validated against the authoritative resource state.

For example, a request to start an already-starting harness should not create duplicate runtime instances.

Concurrent lifecycle operations must be serialized or otherwise protected by appropriate concurrency controls.

## 16. Asynchronous Operations

### 16.1 General Requirements

Long-running operations must be asynchronous.

Examples include:

- Component installation.
- Component updates.
- Harness provisioning.
- Model downloads.
- Model deployment.
- Workflow execution.
- Large artifact uploads.
- Data processing.
- Resource allocation.

The API must not hold an HTTP request open for the entire duration of these operations.

### 16.2 Operation Resource

The platform should provide a consistent operation resource for tracking asynchronous work.

Proposed endpoint:

`GET /api/v1/operations/{operation_id}`

Example response:

```json
{
  "data": {
    "id": "op_01...",
    "type": "operation",
    "attributes": {
      "status": "running",
      "progress": {
        "current": 3,
        "total": 5,
        "unit": "steps"
      },
      "created_at": "2026-11-29T12:00:00Z",
      "updated_at": "2026-11-29T12:01:00Z"
    }
  }
}
```

The operation resource provides a common interface for tracking work.

It does not replace the authoritative execution or lifecycle record owned by the relevant subsystem.

### 16.3 Accepted Requests

An accepted asynchronous request should normally return HTTP 202.

It should include an identifier for the resulting operation or execution and an appropriate location or status URL.

A successful HTTP response means that the request was accepted, not that the underlying operation completed successfully.

### 16.4 Operation States

Proposed generic operation states:

- `accepted`
- `queued`
- `running`
- `waiting`
- `completed`
- `failed`
- `cancel_requested`
- `cancelled`
- `timed_out`

Domain-specific state machines remain authoritative.

The generic operation resource may summarize their states.

### 16.5 Cancellation

Cancellation must be treated as a request to stop an operation.

It does not guarantee that an external action has been reversed.

Cancellation behavior must be documented for each operation type.

### 16.6 Progress Reporting

Progress should be reported only when the backend can provide meaningful progress information.

The API must not invent percentage completion estimates.

When precise progress is unavailable, a descriptive status and current phase are preferable.

## 17. Real-Time API and Event Streaming

### 17.1 Requirements

The platform should provide a common real-time update mechanism for frontend clients.

Initial SSE endpoints may include:

- `GET /api/v1/ui/events`
- `GET /api/v1/workflow-executions/{execution_id}/events`
- `GET /api/v1/harnesses/{harness_id}/events`
- `GET /api/v1/operations/{operation_id}/events`

These are proposed endpoint patterns.

### 17.2 Event Authorization

Every event subscription must be authorized.

A user who can access one workflow must not automatically receive events from another workflow.

Subscriptions must enforce organization, resource, and permission boundaries.

### 17.3 Reconnection

Real-time connections must support reconnection.

Where event replay is supported, clients should be able to resume from a previously received event identifier.

The platform must define retention and replay guarantees.

### 17.4 Event Delivery

Real-time delivery is not the authoritative record of execution state.

Clients must be able to retrieve the current resource state through REST after reconnecting.

Event delivery may be delayed, duplicated, or unavailable during service interruption.

### 17.5 Client Compatibility

The real-time API should avoid coupling the backend to a particular frontend framework.

Web, desktop, and mobile clients should consume the same documented event contracts where practical.

## 18. API Security Requirements

The API layer must integrate with the Security Specification.

It must enforce:

- Authentication.
- Authorization.
- Organization isolation.
- Request validation.
- Rate limiting.
- Request size limits.
- Secure transport.
- Credential handling.
- Audit logging.
- Abuse protection.
- Resource access restrictions.
- Webhook verification.
- Sensitive data redaction.

Additional requirements:

1. No unrestricted administrative endpoints exposed by default.
2. No secrets returned in ordinary resource representations.
3. No internal container or host-management interfaces exposed to user-facing clients.
4. No arbitrary filesystem paths accepted as artifact references.
5. No arbitrary URL fetching without SSRF protections and explicit policy.
6. No trust in client-provided resource ownership.
7. No permission escalation through frontend aggregation.
8. No unrestricted cross-organization resource enumeration.
9. No sensitive credentials stored in browser-accessible persistent storage unless explicitly justified by the authentication design.
10. No authorization bypass when an internal service is unavailable.

### 18.1 CORS

Cross-Origin Resource Sharing must be explicitly configured.

Production deployments should use an allowlist of authorized origins.

Wildcard origins must not be combined with credentialed browser requests.

### 18.2 CSRF

Browser session authentication must include appropriate CSRF protection for state-changing requests.

### 18.3 Rate Limiting

Rate limits should be configurable by:

- Client identity.
- User identity.
- Organization.
- API endpoint.
- Operation category.
- Resource consumption.

Expensive operations such as model inference, artifact transfer, and workflow execution should have separate resource and usage controls.

### 18.4 Request Size Limits

The API must define limits for:

- JSON request bodies.
- File uploads.
- Webhook payloads.
- Query parameters.
- Streaming connections.
- Concurrent requests.

Large artifacts must use appropriate streaming mechanisms rather than unrestricted in-memory request bodies.

### 18.5 Auditability

Sensitive API operations must generate audit records.

Examples:

- Authentication changes.
- Permission changes.
- Component installation.
- Harness lifecycle changes.
- Model deployment.
- Data deletion.
- Secret access.
- API credential creation and revocation.
- Administrative actions.

Audit records must include the initiating identity, organization context, operation, timestamp, outcome, and correlation information where appropriate.

## 19. External Integration API

### 19.1 Purpose

Zentronic should support authorized external integrations without requiring them to depend on private internal implementation details.

Potential integrations include:

- External automation platforms.
- Developer applications.
- Third-party harnesses.
- External model providers.
- Data sources.
- Monitoring systems.
- Third-party component publishers.
- Custom user applications.

### 19.2 API Clients

External applications should use registered API clients or another explicitly supported authentication mechanism.

Client registration must define:

- Client identity.
- Owner or organization.
- Allowed scopes.
- Credential lifecycle.
- Rate limits.
- Revocation behavior.
- Audit requirements.

### 19.3 API Scopes

External clients should receive narrow, explicit scopes.

Illustrative scopes:

- `components:read`
- `components:install`
- `harnesses:read`
- `harnesses:manage`
- `workflows:read`
- `workflows:execute`
- `models:read`
- `models:invoke`
- `artifacts:read`
- `artifacts:write`

Actual scope names and their mapping to authorization policies must be defined by the Security Specification.

### 19.4 Integration Compatibility

External integrations must use documented contracts.

They must not rely on:

- Private Python imports.
- Internal database schemas.
- Container identifiers.
- Undocumented event formats.
- Internal filesystem layouts.
- Undocumented environment variables.

### 19.5 Developer API Documentation

The platform should provide documentation describing:

- Authentication.
- Available resources.
- API versions.
- Request and response schemas.
- Error codes.
- Rate limits.
- Idempotency behavior.
- Webhooks.
- Asynchronous operations.
- Examples and SDKs.

## 20. API Versioning and Compatibility

### 20.1 Versioning Strategy

The REST API will use major versions in the URL.

Initial version:

`/api/v1/`

Backward-compatible additions should remain within the existing major version.

Breaking changes require a new major version or another explicitly documented migration strategy.

### 20.2 Backward-Compatible Changes

Examples of generally compatible changes:

- Adding optional response fields.
- Adding new endpoints.
- Adding optional request fields.
- Adding new resource types where clients can tolerate unknown types.
- Adding new event types.

The API must document whether clients are required to tolerate unknown fields and event types.

### 20.3 Breaking Changes

Examples include:

- Removing fields.
- Changing field types.
- Changing endpoint semantics.
- Changing required request fields.
- Changing authentication requirements incompatibly.
- Changing established error meanings.
- Changing resource identifier formats.

Breaking changes require explicit migration planning.

### 20.4 Deprecation

Deprecated endpoints must include:

- Deprecation notice.
- Replacement endpoint where available.
- Migration instructions.
- Planned removal date or review period.

The platform should provide a reasonable compatibility window.

### 20.5 Component API Compatibility

Component APIs and the Universal Component Specification may have independent versioning.

The platform API version must not be confused with:

- Component version.
- Component specification version.
- Harness runtime version.
- Workflow definition version.
- Model version.
- Internal subsystem version.

## 21. API Documentation and OpenAPI

### 21.1 OpenAPI

All externally consumed REST APIs must be documented through OpenAPI.

The initial implementation should use FastAPI's OpenAPI generation capabilities.

Documentation must include:

- Endpoint paths.
- HTTP methods.
- Request schemas.
- Response schemas.
- Authentication requirements.
- Authorization scope information.
- Error responses.
- Query parameters.
- Pagination.
- Idempotency behavior.
- Asynchronous operation behavior.

### 21.2 Documentation Separation

The documentation should distinguish:

- Frontend API.
- Platform Domain APIs.
- External Integration APIs.
- Administrative APIs.

Internal application interfaces and event contracts should have their own developer documentation.

### 21.3 API Schema Ownership

The subsystem owning a resource is responsible for its authoritative schema.

The Frontend API may define derived presentation schemas.

It must not silently redefine the authoritative domain model.

### 21.4 SDK Generation

OpenAPI should support future SDK generation.

Potential SDKs include:

- Python.
- TypeScript.
- Other languages as demand justifies.

SDKs must not become the authoritative definition of API behavior.

## 22. API Gateway and Routing

### 22.1 Initial Architecture

The initial deployment should use a single public API entry point.

The API entry point may route requests to:

- Frontend API modules.
- Domain API routers.
- Authentication endpoints.
- Streaming endpoints.
- External integration endpoints.

Logical API separation must be maintained even if all routes are served by one FastAPI application.

### 22.2 Reverse Proxy

A reverse proxy may provide:

- TLS termination.
- Request routing.
- Connection management.
- Request size limits.
- Basic rate limiting.
- Static frontend delivery where appropriate.

It must not become the authoritative authorization engine.

### 22.3 Future Distributed Deployment

If Zentronic evolves into a multi-node or distributed architecture, the API gateway may route to independently deployed services.

Internal APIs must then use authenticated service-to-service communication.

The platform should preserve existing public API contracts wherever possible.

### 22.4 No Direct Runtime Exposure

Public API routing must not expose:

- Docker socket interfaces.
- Host administration interfaces.
- Unrestricted model runtime ports.
- Internal database ports.
- Private Redis endpoints.
- Unauthenticated worker endpoints.

Runtime communication must pass through authorized platform interfaces.

## 23. API Configuration

API configuration should use the platform's typed configuration system.

Proposed configuration categories include:

- API host and port.
- API version settings.
- Public base URL.
- Frontend API configuration.
- CORS allowlist.
- Request limits.
- Pagination defaults and maximums.
- Rate limits.
- Authentication settings.
- Session configuration.
- Streaming connection limits.
- Webhook settings.
- API documentation visibility.
- Reverse proxy trust settings.

Configuration must be validated at startup.

Secrets must be provided through the Security and Secrets subsystem.

Production settings must not be silently replaced with insecure development defaults.

## 24. Observability and Diagnostics

### 24.1 Request Correlation

Every API request should receive a unique request identifier.

The identifier must propagate across internal application operations and asynchronous execution boundaries where appropriate.

Proposed headers:

- `X-Request-ID`
- `X-Correlation-ID`

Client-supplied correlation identifiers may be accepted after validation, but must not be trusted as unique security identities.

### 24.2 Distributed Tracing

OpenTelemetry is the proposed instrumentation standard.

Traces should cover:

- Incoming HTTP requests.
- Frontend aggregation.
- Application-service calls.
- Database operations.
- Queue publication.
- Worker execution.
- External provider calls.
- Runtime operations.

### 24.3 Metrics

API metrics should include:

- Request count.
- Request duration.
- Error rate.
- Status code distribution.
- Active connections.
- Rate-limit rejections.
- Authentication failures.
- Authorization failures.
- Queue acceptance latency.
- Operation completion latency.

Metrics must avoid high-cardinality labels containing arbitrary user input or resource identifiers.

### 24.4 Logging

Logs must be structured.

They should include:

- Timestamp.
- Severity.
- Request ID.
- Correlation ID.
- Client identity where appropriate.
- Organization context where appropriate.
- Endpoint or operation.
- Outcome.
- Duration.

Secrets, authentication tokens, and sensitive request payloads must be redacted.

### 24.5 Health Endpoints

The API should provide separate health endpoints for:

- Liveness.
- Readiness.
- Dependency health.

Liveness must not fail solely because an optional external integration is unavailable.

Readiness should reflect whether the API can safely accept the relevant requests.

## 25. Performance and Resource Management

The API architecture must support resource-aware operation.

Requirements include:

- Asynchronous I/O for network and database operations.
- Streaming for large artifact transfers.
- Bounded request processing.
- Connection pooling.
- Configurable concurrency limits.
- Request timeouts.
- Database query timeouts where appropriate.
- Backpressure for event streams.
- Separate controls for expensive inference and execution requests.

The API must not allow an expensive operation to exhaust resources needed by critical platform functions.

Frontend aggregation must use bounded concurrency and appropriate timeouts.

Caching may be used for non-authoritative read projections, but authorization-sensitive data must not be served from improperly scoped caches.

## 26. Reliability and Failure Handling

### 26.1 Dependency Failure

If a dependent subsystem becomes unavailable, the API must return a meaningful failure or partial response.

It must not fabricate successful domain state.

### 26.2 Timeouts

All external and internal network operations must have explicit timeouts.

Synchronous application calls must have bounded execution behavior.

Long-running work must be submitted to the asynchronous operation system.

### 26.3 Retries

Retries must be limited and appropriate to the operation.

Non-idempotent operations must not be blindly retried.

Retry policies should include backoff and bounded attempts.

### 26.4 Circuit Breaking

Circuit breakers may be introduced for unstable external dependencies.

They should not conceal permanent domain failures or replace normal authorization and validation.

### 26.5 Graceful Degradation

The Frontend API should be capable of returning partial dashboard and overview information when nonessential subsystems are unavailable.

Critical operations must fail clearly when their required dependencies cannot be reached.

### 26.6 Offline and Local-First Operation

A self-hosted Zentronic installation must not require external API services for core platform functionality.

External identity providers, hosted models, cloud storage, and managed services are optional integrations.

The platform must retain its core functionality when those integrations are absent, subject to the features that explicitly depend on them.

## 27. Implementation Architecture

### 27.1 Initial Technology

The proposed initial API implementation uses:

- Python 3.14+.
- FastAPI.
- Pydantic v2.
- SQLAlchemy 2 async.
- PostgreSQL.
- Alembic.
- HTTPX for outbound HTTP communication.
- OpenTelemetry.
- Redis only for appropriate transient workloads.
- PostgreSQL-backed durable task and outbox infrastructure.

These are proposed implementation choices pending architecture review and compatibility verification.

### 27.2 Application Structure

The API should be organized around explicit boundaries.

Proposed package structure:

```text
src/
└── zentronic/
    ├── bootstrap/
    │   ├── application.py
    │   ├── container.py
    │   └── subsystem_registry.py
    │
    ├── api/
    │   ├── application/
    │   │   ├── factory.py
    │   │   ├── lifespan.py
    │   │   └── middleware/
    │   │
    │   ├── common/
    │   │   ├── errors.py
    │   │   ├── pagination.py
    │   │   ├── responses.py
    │   │   ├── identifiers.py
    │   │   └── dependencies.py
    │   │
    │   ├── frontend/
    │   │   ├── dashboard/
    │   │   ├── activity/
    │   │   ├── notifications/
    │   │   └── preferences/
    │   │
    │   ├── routes/
    │   │   └── v1/
    │   │       ├── components.py
    │   │       ├── installations.py
    │   │       ├── harnesses.py
    │   │       ├── workflows.py
    │   │       ├── workflow_executions.py
    │   │       ├── models.py
    │   │       ├── artifacts.py
    │   │       ├── mcp.py
    │   │       ├── organizations.py
    │   │       ├── resources.py
    │   │       └── operations.py
    │   │
    │   ├── schemas/
    │   │   ├── common/
    │   │   └── v1/
    │   │
    │   └── streaming/
    │       ├── sse.py
    │       └── websocket.py
    │
    ├── subsystems/
    │   ├── components/
    │   ├── harness_runtime/
    │   ├── workflow/
    │   ├── models/
    │   ├── data_plane/
    │   ├── mcp/
    │   ├── identity/
    │   ├── security/
    │   ├── resources/
    │   ├── observability/
    │   └── metering/
    │
    └── infrastructure/
        ├── database/
        ├── messaging/
        ├── storage/
        ├── secrets/
        └── telemetry/
```

This is a proposed organization, not a finalized repository layout.

### 27.3 Router Responsibility

Routers should be thin.

They should handle:

- HTTP request parsing.
- Authentication context integration.
- Input validation.
- Application-service invocation.
- HTTP status mapping.
- Response serialization.

They should not contain domain business logic or directly manipulate database records.

### 27.4 Application Service Responsibility

Application services should:

- Execute authorized domain operations.
- Coordinate repositories and domain services.
- Manage transaction boundaries.
- Enforce state transitions.
- Publish domain or integration events where required.
- Return typed results.
- Record relevant audit and usage events.

### 27.5 Schema Responsibility

Pydantic schemas should define API input and output contracts.

Internal domain entities and database models should not automatically be exposed as API response schemas.

Explicit mapping between internal models and API representations is required.

## 28. Testing and Contract Validation

### 28.1 Unit Tests

Test:

- Request validation.
- Response serialization.
- Error mapping.
- Pagination.
- Idempotency behavior.
- Concurrency controls.
- Authorization decisions.
- Frontend response composition.

### 28.2 Integration Tests

Test:

- Database-backed API operations.
- Transaction boundaries.
- Event publication.
- Outbox dispatch.
- Asynchronous operation creation.
- Subsystem integration.
- Streaming authorization.
- External provider failures.

### 28.3 Contract Tests

Every externally consumed API must have contract tests.

Contract tests should verify:

- Endpoint behavior.
- Request schemas.
- Response schemas.
- Error contracts.
- Version compatibility.
- Authentication requirements.
- Authorization behavior.
- Pagination.
- Idempotency.
- Asynchronous operation semantics.

### 28.4 Security Tests

Security testing must include:

- Unauthorized access.
- Cross-organization access.
- Privilege escalation.
- Resource enumeration.
- Credential leakage.
- CSRF.
- CORS misconfiguration.
- Webhook replay.
- Malformed requests.
- Excessive request sizes.
- Rate-limit bypass.
- Streaming authorization.
- Secret exposure through errors and logs.

### 28.5 Failure Tests

Test behavior during:

- Database unavailability.
- Queue unavailability.
- Worker failure.
- Subsystem timeout.
- External provider failure.
- Interrupted artifact transfer.
- Lost SSE connection.
- Duplicate event delivery.
- Repeated idempotency keys.
- Concurrent lifecycle operations.

## 29. Implementation Phases

### Phase 1 — API Foundation

Implement:

- FastAPI application factory.
- API version namespace.
- Router registration.
- Typed request and response schemas.
- Standard error handling.
- Request and correlation identifiers.
- Authentication and authorization integration points.
- OpenAPI generation.
- Health endpoints.

Acceptance: A functioning versioned API foundation with consistent contracts and test coverage.

### Phase 2 — Internal API Boundaries

Implement:

- Subsystem application interfaces.
- Dependency injection.
- Typed internal contracts.
- Transaction boundaries.
- Domain ownership enforcement.
- Outbox and event interfaces.

Acceptance: Subsystems communicate without private database access or unnecessary HTTP calls.

### Phase 3 — Frontend API

Implement:

- Dashboard aggregation.
- System overview.
- Activity summaries.
- Notifications.
- Frontend preferences.
- SSE event streaming.
- Frontend-specific response contracts.

Acceptance: A frontend client can obtain coherent platform information without independently coordinating every subsystem.

### Phase 4 — Core Domain APIs

Implement initial APIs for:

- Components.
- Installations.
- Harnesses.
- Workflows.
- Workflow executions.
- Models.
- Model deployments.
- Artifacts.
- Operations.

Acceptance: Core platform operations are available through documented, authorized domain APIs.

### Phase 5 — External Integration APIs

Implement:

- API client registration.
- Scoped credentials.
- External integration authentication.
- Webhook handling.
- Rate limiting.
- Integration documentation.
- API compatibility tests.

Acceptance: Authorized third-party clients can interact with approved platform capabilities without private implementation dependencies.

### Phase 6 — Operational Maturity

Implement:

- Complete observability.
- Advanced rate limiting.
- Streaming reliability.
- API deprecation support.
- SDK generation.
- Distributed API routing readiness.
- Performance and security testing.

Acceptance: The API architecture supports production use and future independent subsystem deployment.

## 30. Open Architectural Decisions

The following decisions remain open and require review.

1. Whether the Frontend API should remain a single shared BFF or eventually support separate web, desktop, and mobile BFF modules.
2. Whether the initial public API gateway requires a dedicated reverse-proxy component or can rely on the deployment's existing proxy.
3. Whether external API clients should initially use OAuth 2.0 client credentials, scoped API credentials, or both.
4. Whether API session management should be implemented within Identity or as a distinct application module.
5. The exact operation resource schema and its relationship to domain-specific execution records.
6. The event transport and durable subscription implementation.
7. The SSE event replay and retention policy.
8. Whether WebSocket support is required in the initial implementation or can be deferred until interactive harness functionality requires it.
9. The final resource identifier format.
10. API deprecation periods and compatibility guarantees.
11. The exact mapping between API scopes and the authorization policy model.
12. Whether administrative APIs require a distinct namespace and separate listener.
13. The final endpoint catalog after reconciliation with all subsystem specifications.
14. Whether API response envelopes should be universal or selectively applied.
15. The exact streaming upload and download contract for the Data Plane.

These decisions should be resolved during architecture reconciliation and implementation planning rather than silently assumed.

## 31. Acceptance Criteria

The Platform Backend API architecture is considered established when:

1. Frontend clients have a documented API boundary separate from internal subsystem implementations.
2. The Frontend API can aggregate platform information without owning domain business logic.
3. Platform subsystems expose stable, documented domain contracts.
4. Backend subsystems communicate through explicit application interfaces or documented asynchronous contracts.
5. Public API routes use explicit versioning.
6. API requests and responses use consistent schemas and error conventions.
7. Authentication and authorization are enforced at the appropriate backend boundaries.
8. Organization and resource isolation are enforced.
9. Long-running operations support asynchronous submission and status inspection.
10. Idempotency and concurrency controls protect applicable operations.
11. Real-time updates support authorization and reconnection.
12. Event publication and consumption tolerate duplicate delivery.
13. API documentation is generated and maintained through OpenAPI.
14. External integrations do not require access to internal implementation details.
15. API operations are traceable through logs, metrics, and correlation identifiers.
16. The platform remains functional in a self-hosted deployment without mandatory third-party API services.
17. The architecture can evolve toward distributed deployment without requiring a redesign of all public API contracts.

## 32. Architectural Contract Boundaries

The following distinctions are mandatory.

1. **Frontend API ≠ Platform Domain API.** The frontend API provides presentation-oriented access; domain APIs own platform operations.
2. **API boundary ≠ deployment boundary.** Logical API separation does not require separate microservices.
3. **API request ≠ completed operation.** Acceptance of asynchronous work does not indicate completion.
4. **Authentication ≠ authorization.** Establishing identity does not grant access.
5. **Frontend authorization checks ≠ backend authorization.** The authoritative subsystem must enforce permissions.
6. **API representation ≠ domain entity.** External schemas must not expose internal implementation models indiscriminately.
7. **Application interface ≠ HTTP endpoint.** Internal communication should use appropriate typed interfaces.
8. **Event delivery ≠ authoritative state.** Events communicate changes; domain records remain authoritative.
9. **Idempotency ≠ exactly-once execution.** Duplicate request protection does not eliminate all external side-effect uncertainty.
10. **Cancellation ≠ rollback.** Stopping an operation does not automatically reverse its side effects.
11. **Operation resource ≠ execution record.** A generic operation may reference a subsystem-owned execution.
12. **API version ≠ component version.** Platform interface compatibility is independently managed.
13. **API gateway ≠ authorization authority.** Routing infrastructure cannot replace domain-level access control.
14. **Frontend session ≠ runtime identity.** User sessions and execution identities have separate lifecycles and permissions.
15. **Shared infrastructure ≠ unrestricted resource access.** Data, models, artifacts, and runtime capabilities remain subject to authorization.

## 33. Governing Architectural Rule

The Zentronic Backend API must provide a consistent, secure, versioned, and extensible communication architecture without coupling user interfaces, platform subsystems, and infrastructure implementations together.

The Frontend API exists to make Zentronic usable by multiple presentation clients.

The Platform Domain APIs exist to expose authoritative platform functionality.

Internal application interfaces and events exist to coordinate backend operations without unnecessary network boundaries.

External Integration APIs exist to make Zentronic extensible without exposing private implementation details.

Each layer must preserve the ownership and security boundaries of the platform.

The initial implementation should remain a modular monolith with clearly separated API modules and subsystem contracts. Distribution into independent services should be an evolutionary architectural decision, not a prerequisite for establishing these boundaries.
