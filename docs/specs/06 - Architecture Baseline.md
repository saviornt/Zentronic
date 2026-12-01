# Zentronic Platform Architecture Baseline

**Product:** Zentronic — An AI Harness Platform  
**Document ID:** Platform Architecture Baseline  
**Version:** 0.1.0  
**Status:** Initial reconciled architecture baseline  
**Parent Specification:** 00 - Platform Architecture Specification  
**Scope:** Cross-specification architecture reconciliation, subsystem boundaries, authoritative platform contracts, shared data and identity models, execution architecture, security enforcement, deployment architecture, and implementation governance.

---

## 1. Purpose

This document establishes the authoritative architectural baseline for Zentronic by reconciling the following foundational specifications:

1. Universal Component Specification
2. Data Plane Specification
3. Model Specification
4. Workflow Specification
5. Security Specification

Its purpose is to eliminate architectural ambiguity before implementation begins.

It defines:

- Which subsystem owns each responsibility.
- Which concepts are shared across the platform.
- Which resources have independent identities and lifecycles.
- How subsystems communicate.
- How authorization is enforced.
- How components, harnesses, models, workflows, and data interact.
- How shared infrastructure is exposed without compromising isolation.
- Which implementation decisions are established.
- Which decisions remain open for subsequent technical design.

This document takes precedence over conflicting or ambiguous architectural statements in the foundational specifications and establishes cross-platform contracts for the complete 11-document specification set.

It does not replace detailed domain requirements. Each specification remains responsible for its own domain, subject to the contracts defined here.

## 2. Architectural Authority and Precedence

### 2.1 Document hierarchy

The architecture documentation hierarchy is:

1. Platform Architecture Baseline — authoritative cross-platform architectural contracts.
2. Platform Architecture Specification — overall product architecture and system design.
3. Foundational subsystem specifications — domain-specific requirements and behavior.
4. Detailed technical design documents — implementation-level decisions.
5. Implementation and deployment documentation — operational instructions.

### 2.2 Conflict resolution

If two specifications disagree:

1. The Platform Architecture Baseline takes precedence for shared architectural contracts.
2. The relevant subsystem specification governs details within its own responsibility.
3. Detailed technical designs may refine implementation but cannot silently change an established contract.
4. Changes to an authoritative contract require an explicit architecture decision and corresponding document updates.

### 2.3 Architectural decision status

This document distinguishes three decision classes.

**Established:** An architectural decision that implementations must follow.

**Proposed baseline:** The selected direction for implementation, subject to validation during detailed technical design.

**Open decision:** A matter requiring further evaluation before it becomes binding.

These labels prevent an implementation candidate from being mistaken for an existing or finalized platform capability.

The Technical Architecture Decision Register (Document 07) uses a more detailed implementation status vocabulary: Accepted, Accepted with validation, Deferred, Rejected, and Superseded. The vocabularies are related but not interchangeable:

| Architecture Baseline status | TADR status relationship |
|---|---|
| Established | Normally Accepted; may be Accepted with validation where the architecture contract is fixed but implementation validation remains |
| Proposed baseline | Usually Accepted with validation or a proposed TADR awaiting acceptance |
| Open decision | No accepted TADR resolves the decision yet |

A Deferred TADR is an intentional implementation choice to postpone a capability, not an unresolved decision. An Accepted TADR may still have detailed implementation questions, but those questions must not reopen its accepted architectural direction.

### 2.4 Authority of the 11-document specification set

Authority is determined by responsibility, not by document version number or publication order.

| Document | Authoritative responsibility | Boundary |
|---|---|---|
| 00 — Platform Architecture Specification | Product scope, product architecture, capabilities, deployment and commercial direction | Must follow the shared planes and subsystem ownership defined here |
| 01 — Universal Component Specification | Component identity, manifests, packaging, installation, configuration, dependencies and universal component lifecycle | Does not own specialized harness runtime, workflow, model deployment, or data state |
| 02 — Data Plane Specification | Resource and artifact metadata, namespaces, storage, retention, data access and provenance | Does not own model/workflow/component lifecycle or security policy decisions |
| 03 — Model Specification | Model metadata, providers, profiles, deployments, endpoints and inference behavior | Uses the Data Plane for artifacts and Security for access enforcement |
| 04 — Workflow Specification | Workflow definitions, versions, executions, tasks, triggers, scheduling, recovery and approvals | Does not install components or own harness runtime/model/data state |
| 05 — Security Specification | Identity, authentication, authorization, permissions, secrets, enforcement and authoritative security audit | Does not own business workflow or operational telemetry state |
| 06 — Architecture Baseline | Shared architecture, canonical terminology, subsystem ownership, cross-system contracts and precedence | Authoritative for cross-platform architectural contracts |
| 07 — Technical Architecture Decision Register | Selected technical implementation directions, status, priorities, alternatives and validation | Cannot silently change architectural contracts in this baseline |
| 08 — Platform Foundation Implementation | Application foundation, bootstrap, shared infrastructure interfaces, persistence and implementation conventions | Does not absorb subsystem business logic |
| 09 — Harness Runtime | Harness runtime provisioning, isolation, supervision, runtime identity, resource enforcement and recovery | Harness Management owns harness definition/instance governance; Runtime owns runtime-instance execution state |
| 10 — Platform Backend API | Frontend/BFF, external REST routes, domain API contracts, internal API/event boundaries and API schemas | Must preserve domain ownership and Security enforcement |

The governing rule is: **a document owns its domain, but it cannot independently redefine a shared contract owned by another document.** Document 06 governs cross-platform contracts; Document 07 governs implementation decisions; Document 10 governs backend API contracts. These authorities are complementary.

A lower version number does not reduce this baseline's authority. Version describes document revision; authority describes responsibility and precedence.

## 3. Product Architecture

### 3.1 Core architectural model

Zentronic is a local-first, modular AI infrastructure platform for assembling, deploying, operating, and managing independent AI systems.

The platform is composed of cooperating subsystems rather than one monolithic assistant or a fixed collection of predefined harnesses.

Its architecture separates five major concerns:

1. **Control Plane:** Defines, configures, governs, and manages platform resources.
2. **Execution Plane:** Runs harnesses, components, models, and workflow tasks.
3. **Data Plane:** Stores, indexes, retrieves, and manages platform data and artifacts.
4. **Security Plane:** Establishes identity, evaluates authorization, protects resources, and enforces security boundaries.
5. **Observability Plane:** Collects operational events, metrics, traces, logs, and audit records.

These are logical architectural planes. They do not require five separate deployments or microservices.

The Management and Marketplace Layer described in Document 00 is a product-facing grouping that primarily consumes Control Plane capabilities. The Shared Services Layer is a grouping of reusable services, not a separate authority plane. Marketplace distribution does not own local installation or runtime execution. Security and Observability remain cross-cutting planes even when their services are consumed through shared interfaces. Compute, storage, networking, and container infrastructure underpin all planes.

The initial implementation should use a modular monolith for the central platform services, with separately managed execution processes where isolation or workload characteristics require them.

### 3.2 Architectural overview

```text
                         ZENTRONIC PLATFORM
┌───────────────────────────────────────────────────────────────┐
│                         CONTROL PLANE                          │
│                                                               │
│  Platform API       Component Registry    Model Registry      │
│  Harness Manager    Workflow Registry     Deployment Manager  │
│  Configuration     Scheduler             Policy Management   │
│  Marketplace        Installation Manager   Administration      │
└──────────────────────────────┬────────────────────────────────┘
                               │
                     Authenticated interfaces
                               │
┌──────────────────────────────▼────────────────────────────────┐
│                        SECURITY PLANE                          │
│                                                               │
│  Identity       Authentication       Authorization            │
│  Permissions    Secrets              Policy Enforcement       │
│  Runtime Security                Network Security             │
│  Artifact Trust                   Audit                        │
└──────────────────────────────┬────────────────────────────────┘
                               │
                     Authorized operations
                               │
┌──────────────────────────────▼────────────────────────────────┐
│                       EXECUTION PLANE                           │
│                                                               │
│  Harness Runtime      Component Runtime                       │
│  Workflow Engine      Task Workers                             │
│  Model Runtime        MCP Gateway / Servers                    │
│  Connector Runtime    Agent / Skill Execution                  │
└──────────────┬───────────────────────────────┬────────────────┘
               │                               │
               ▼                               ▼
┌────────────────────────────┐   ┌──────────────────────────────┐
│         DATA PLANE         │   │       EXTERNAL SYSTEMS       │
│                            │   │                              │
│  Artifact Storage          │   │  Model Providers              │
│  Metadata Catalog          │   │  External APIs                │
│  Dataset Storage           │   │  Connected Applications       │
│  Vector / Search Indexes   │   │  Remote MCP Servers           │
│  Private Harness State     │   │  External Data Sources        │
│  Cache and Replication     │   │                              │
└────────────────────────────┘   └──────────────────────────────┘

┌───────────────────────────────────────────────────────────────┐
│                     OBSERVABILITY PLANE                         │
│                                                               │
│  Logs        Metrics        Traces        Audit Events         │
│  Health      Alerts         Execution History                  │
└───────────────────────────────────────────────────────────────┘
```

The diagram represents logical responsibilities, not mandatory network topology.

### 3.3 Local-first deployment

The complete self-hosted platform must be deployable on user-provided infrastructure.

It must not require:

- Zentronic-operated authentication.
- Zentronic-operated model inference.
- Mandatory cloud storage.
- Mandatory vendor telemetry.
- Mandatory external orchestration services.
- Mandatory internet connectivity for ordinary local operations.

External integrations may be configured when required by the user.

### 3.4 Deployment options

The architecture must support:

- Single-machine deployments.
- Self-hosted server deployments.
- VPS deployments.
- Distributed multi-node deployments.
- Managed cloud deployments.
- Hybrid deployments connecting local and remote resources.

The deployment model must not change the logical subsystem contracts.

## 4. Authoritative Subsystem Ownership

Each subsystem must have a clearly defined area of responsibility.

| Subsystem | Authoritative responsibility | Must not own |
|---|---|---|
| Universal Component System | Component identity, packaging, metadata, dependencies, installation, configuration, lifecycle | Runtime authorization decisions or data storage internals |
| Harness Management | Harness definition, instance configuration, deployment intent, and operational governance | Universal component registry or runtime-instance execution state |
| Harness Runtime | Runtime-instance provisioning, isolation, supervision, runtime health, execution state, and recovery | Harness definition, component installation, or resource-allocation policy |
| Resource Management | Resource inventory, capacity, quotas, admission, allocation, and placement policy | Runtime execution state or authoritative usage ledger |
| Metering | Durable usage event ledger, attribution, aggregation, and usage summaries | Source subsystem business state, resource allocation, or invoice calculation authority |
| Data Plane | Artifact storage, data catalog, namespaces, data access, retention, caching | Component lifecycle or workflow coordination |
| Model System | Model metadata, artifact references, deployment, inference routing, runtime management | General artifact storage or universal authorization |
| Workflow System | Workflow definitions, execution state, task coordination, scheduling, recovery | Component lifecycle or persistent artifact storage |
| MCP Management | MCP server registration, configuration, discovery, tool catalog, and server lifecycle | Authorization decisions, secret storage, or runtime isolation enforcement |
| Connector Management | Connector definitions, configuration, discovery, and integration lifecycle | Secret storage, external network policy, or runtime isolation enforcement |
| Security System | Identity, authentication, authorization, permissions, secrets, enforcement, audit | Business-level workflow logic |
| Marketplace | Discovery, publishing, distribution, pricing, publisher management | Local runtime execution |
| Observability | Operational logs, metrics, traces, health, diagnostics, and authorized audit-event integration | Authoritative business state or authoritative security audit records |

### 4.1 Universal Component System

The Universal Component System is the common packaging and lifecycle foundation.

It defines how platform capabilities are represented as installable components.

It owns:

- Component identity.
- Component manifests.
- Package validation.
- Dependency resolution.
- Installation planning.
- Installation and removal.
- Configuration schema handling.
- Component versioning.
- Component lifecycle state.
- Capability registration.
- Component compatibility metadata.

It does not own the runtime implementation of every component category.

For example:

- The Model System manages model deployments.
- The Workflow System manages workflow executions.
- The Data Plane manages stored artifacts.
- The Security System evaluates permissions.

The Universal Component System coordinates their installation and registration through stable subsystem interfaces.

### 4.2 Data Plane

The Data Plane is the authoritative storage and data access subsystem.

It owns:

- Artifact storage.
- Data catalog metadata.
- Namespace management.
- Artifact versioning.
- Dataset management.
- Data access mediation.
- Storage quotas.
- Retention and deletion.
- Artifact integrity.
- Cache coordination.
- Data lineage and provenance references.

It does not own:

- Model runtime deployment.
- Workflow execution state machines.
- Component installation state.
- Security policy decisions.

Other subsystems store their domain metadata in their own authoritative repositories and reference Data Plane resources when they need persistent artifacts.

### 4.3 Model System

The Model System owns model-specific metadata and execution behavior.

It owns:

- Model registration.
- Model profiles.
- Provider adapters.
- Model deployment definitions.
- Model runtime management.
- Inference routing.
- Model endpoint management.
- Hardware compatibility evaluation.
- Model-specific health checks.
- Emission of model invocation and deployment usage facts for Metering.
- Model evaluation integration.

The Metering subsystem owns the durable usage event ledger and aggregation. The Model System emits source usage facts but does not own the platform-wide metering ledger.

It does not own the general-purpose artifact store.

Model weights, quantizations, and other large immutable artifacts reside in the Data Plane.

The Model System maintains references to those artifacts.

### 4.4 Workflow System

The Workflow System owns orchestration and execution coordination.

It owns:

- Workflow definitions.
- Workflow versions.
- Workflow validation.
- Workflow execution records.
- Task definitions.
- Task execution records.
- Scheduling.
- Trigger management.
- Signals and approvals.
- Retry and timeout policy.
- Execution recovery.
- Compensation coordination.
- Workflow execution history.

It does not own:

- Component installation.
- Model artifact storage.
- Harness lifecycle.
- Security policy authority.
- Long-term artifact storage.

### 4.5 Platform-level and harness-level orchestration contract

Zentronic deliberately separates **platform-level orchestration** from **harness-level orchestration**. This is a foundational ownership boundary, not merely an implementation preference.

**Platform-level orchestration** is owned by the Workflow System. It coordinates independently managed harnesses and other platform capabilities through declared interfaces. It owns cross-harness workflow definitions and versions, triggers, schedules, approvals, workflow and platform task state, cross-step dependencies, retry and timeout policy, recovery, and workflow history. It invokes a harness through Harness Management using a versioned, authorized operation contract.

**Harness-level orchestration** is owned by the harness implementation. The harness determines how its assigned operation is carried out. It may bundle, reference, instantiate, configure, delegate to, and coordinate agents or subagents. It owns internal task decomposition, agent selection and delegation, internal context and memory strategy, agent-level model and tool selection within granted permissions, internal evaluation, and agent-level retries and handoffs. The harness may implement these functions itself or use an authorized external orchestration service.

| Concern | Platform-level owner | Harness-level owner |
|---|---|---|
| Cross-harness workflow definition and version | Workflow System | Not applicable |
| Cross-harness triggers, schedules, approvals, and recovery | Workflow System | Not applicable |
| Invocation and lifecycle governance of harness instances | Harness Management, with Harness Runtime for execution supervision | Harness consumes the authorized invocation |
| Harness runtime provisioning, isolation, health, and recovery | Harness Runtime | Harness does not control platform runtime enforcement |
| Internal agent definitions and agent coordination | No ownership of private harness internals; Universal Component System owns separately packaged agent components | Harness, for agents that are internal to it |
| Internal task decomposition, agent delegation, context, and memory | No ownership of private harness internals | Harness |
| Platform identity, authorization, secrets, resource limits, and audit policy | Authoritative platform security and resource subsystems | Harness must enforce and remain within granted platform context |
| Harness operation result and runtime observation | Workflow System records platform task result; Harness Runtime reports runtime condition | Harness owns its domain operation and internal execution records |

The following rules are mandatory:

1. The Workflow System treats a harness invocation as a declared platform task and must not require knowledge of the harness's private agent graph or internal execution framework.
2. The harness is free to choose its internal agent strategy, including using no agents, one agent, multiple agents, or delegated agent services, within its declared capabilities and granted permissions.
3. A separately installed Agent component may be invoked directly by a platform workflow when explicitly modeled as a platform task. This does not make agents internal to a harness platform-managed resources.
4. The Harness Runtime supervises the harness workload and enforces runtime isolation and resource constraints. It does not own agent definitions, agent-level lifecycle, internal task state, or the harness's orchestration policy.
5. The platform may observe authorized harness status, operation progress, usage, and results through defined contracts. Observation does not transfer ownership of the harness's internal state.
6. A harness may continue supported local operations without continuous availability of the central Workflow System, subject to its platform dependencies and security policies.
7. Harness-level orchestration must not expand permissions, bypass platform gateways, access another harness's private data, or override platform resource and security policy.
8. Parent workflow cancellation, timeout, retry, and recovery behavior must be defined at the invocation boundary. They do not imply guaranteed rollback of side effects or instantaneous termination of every internal agent operation.
9. Cross-level calls must preserve scoped execution identity, authorization, correlation identifiers, and explicit input/output contracts. Nested orchestration must not create unbounded recursive invocation.

The platform owns the environment, policy, and coordination between harnesses. Each harness owns how it coordinates its agents to fulfill an authorized operation.

### 4.6 Security System

The Security System provides shared identity, authorization, and enforcement capabilities.

It owns:

- Identity records.
- Authentication.
- Sessions and tokens.
- Authorization policies.
- Roles and permissions.
- Permission grants.
- Secret management.
- Credential management.
- Security enforcement interfaces.
- Runtime security policy.
- Audit records.
- Security events and incidents.

Individual subsystems remain responsible for calling security enforcement interfaces at their resource boundaries.

Security is a platform-wide responsibility, not an optional integration.

## 5. Universal Resource and Identity Model

One of the most important architectural contracts is the separation of package identity, installed instance identity, runtime identity, and execution identity.

These identities must not be conflated.

### 5.1 Universal component identity

A component package has a stable globally unique identity.

Example:

```text
zentronic.research-harness
```

The package identity identifies what the component is.

It does not identify a specific installation.

### 5.2 Component instance identity

An installed component instance has a unique identity.

Example:

```text
research-harness-production-01
```

Multiple instances may exist from the same component package and version.

Each instance has its own:

- Configuration.
- Permissions.
- Runtime state.
- Resource allocation.
- Health status.
- Storage namespace.
- Audit history.

### 5.3 Harness identity

A harness is a separately identifiable operational unit.

A harness may contain or reference multiple components.

A harness may have its own:

- Configuration.
- Domain state.
- Data namespace.
- Execution environment.
- Model access policies.
- Workflow associations.
- Operational lifecycle.

A harness is not merely a workflow definition or a component package.

### 5.4 Model identities

The Model System must distinguish:

| Entity | Meaning |
|---|---|
| Model | Logical model identity |
| Model Version | Specific model release |
| Model Artifact | Immutable stored model files |
| Model Profile | Functional routing role |
| Model Deployment | A configured running or deployable model instance |
| Model Endpoint | An invocation interface |
| Model Provider | An external or internal inference provider |

These entities must remain independently identifiable.

A model artifact is not a deployment.

A deployment is not an endpoint.

An endpoint does not imply unrestricted invocation authority.

### 5.5 Workflow identities

The Workflow System must distinguish:

| Entity | Meaning |
|---|---|
| Workflow | Logical workflow identity |
| Workflow Version | Immutable published definition |
| Workflow Execution | One execution of a specific version |
| Task Definition | A task declared within a workflow |
| Task Execution | One task's execution within a workflow run |
| Task Attempt | One attempt to execute a task |
| Signal | External or internal event directed at an execution |

A workflow execution must always reference the exact workflow version used.

### 5.6 Data identities

The Data Plane must distinguish:

- Data namespace.
- Artifact.
- Artifact version.
- Dataset.
- Dataset version.
- Object.
- Index.
- Storage location.
- Cache entry.
- Access reference.

Storage location is not resource identity.

An artifact's logical identity must remain stable even if its physical storage location changes.

### 5.7 Security identities

Security identities must distinguish:

- User.
- Organization.
- Service.
- Component instance.
- Harness.
- Workflow execution.
- Worker.
- Node.
- External integration.

Identity delegation must be explicit and auditable.

## 6. Universal Component Contract

### 6.1 Component categories

The Universal Component System must support dynamically installable component categories.

The initial category set is:

- Harness.
- Agent.
- MCP Server.
- Skill.
- Workflow.
- Connector.
- Model.
- Evaluator.
- Data Package.

New component categories must be addable without requiring a redesign of the universal registry.

### 6.2 Component manifest

Every installable component must provide a validated manifest appropriate to its category.

The manifest must describe:

- Identity.
- Category.
- Version.
- Publisher.
- Compatibility.
- Dependencies.
- Capabilities.
- Requested permissions.
- Resource requirements.
- Configuration schema.
- Storage requirements.
- Runtime requirements where applicable.
- Lifecycle or validation metadata.

Category-specific extensions are allowed.

### 6.3 Components are not necessarily executable

The platform must not assume that every component requires a running container.

Examples:

- A Skill may consist primarily of instructions and structured metadata.
- A Data Package may contain datasets and schemas.
- A Workflow may be a declarative execution definition.
- A Model package may reference stored model artifacts.
- An MCP Server may require an isolated runtime.

Execution behavior must be selected by the relevant category adapter.

### 6.4 Installation contract

The installation manager must:

1. Resolve the component identity and version.
2. Retrieve its manifest.
3. Validate the manifest.
4. Verify artifact integrity and trust policy.
5. Resolve dependencies.
6. Evaluate platform compatibility.
7. Evaluate resource requirements.
8. Present requested permissions.
9. Obtain required authorization.
10. Retrieve required artifacts.
11. Provision resources.
12. Register the installed instance.
13. Apply configuration.
14. Run applicable health checks.
15. Record installation results.

Installation must not silently grant permissions.

Installation must not imply that the component is trusted for unrestricted execution.

### 6.5 Lifecycle ownership

The Universal Component System owns the universal component lifecycle.

Category-specific runtime managers own specialized operational state.

For example, the Model System may report a model deployment as loaded, unloading, or degraded.

The Universal Component System may report the associated model component as installed.

These states are related but not interchangeable.

## 7. Data Plane Contract

### 7.1 Authoritative storage

The Data Plane is the authoritative storage layer for shared platform artifacts and managed datasets.

It must support:

- Local filesystem storage.
- Object storage backends.
- S3-compatible storage.
- Future distributed storage backends.

The initial implementation should support local development storage and an object-storage-compatible production backend.

### 7.2 Storage classes

The Data Plane should distinguish the following storage classes:

1. Component artifacts.
2. Model artifacts.
3. Dataset artifacts.
4. Generated artifacts.
5. Vector and search indexes.
6. Shared platform data.
7. Harness-private persistent data.
8. Component-private persistent data.
9. Temporary execution data.
10. Cache data.

These classes may share physical storage infrastructure while retaining separate logical policies.

### 7.3 Metadata and binary storage

The Data Plane must separate:

- Catalog metadata.
- Artifact binary content.
- Version and provenance metadata.
- Access policies.
- Physical storage location.

A database record describing an artifact is not the artifact itself.

Large artifact contents must not be stored as ordinary relational database records.

### 7.4 Artifact immutability

Published artifact versions must be immutable.

Modifying an artifact creates a new version.

Content digests must be used for integrity verification.

Deduplication may be performed internally, but must not expose cross-tenant existence or content information.

### 7.5 Data Access Gateway

All protected artifact and data access must pass through an authorized access boundary.

The Data Access Gateway must:

1. Authenticate the requesting principal.
2. Identify the resource and namespace.
3. Evaluate the requested operation.
4. Verify permission and policy conditions.
5. Provide a scoped access mechanism.
6. Record relevant access events.
7. Enforce expiration and revocation where supported.

Short-lived access references or controlled streaming are preferred over distributing broad storage credentials.

### 7.6 Shared and private data

Shared infrastructure does not imply shared authorization.

A harness may access:

- Its own private namespace.
- Explicitly authorized shared namespaces.
- Specific artifact references granted to it.
- Public resources allowed by policy.

It must not automatically access another harness's private state.

### 7.7 Cache contract

Caches are non-authoritative copies.

The Data Plane remains the source of truth for stored artifacts.

Cache entries must be:

- Identifiable.
- Integrity-checked.
- Version-aware.
- Quota-controlled.
- Evictable.
- Reconstructable where the source remains available.

Running model deployments may pin required cached artifacts against eviction while they are in use.

## 8. Model System Contract

### 8.1 Model registration

The Model System maintains logical model metadata and version information.

Model records must reference Data Plane artifact identifiers where applicable.

A model may also be registered as an external provider endpoint without locally stored model weights.

### 8.2 Bring Your Own Model

BYOM is a foundational platform capability.

It must not be restricted to a premium tier.

Supported integration categories should include:

- Ollama.
- llama.cpp.
- OpenAI-compatible endpoints.
- Self-hosted inference servers.
- External model APIs.
- Custom provider adapters.

Specific provider support is implemented through adapters.

### 8.3 Model profiles

Workloads should request functional profiles rather than hardcoded model identities.

Initial profile examples:

- `reasoning`
- `coding`
- `embedding`
- `vision`
- `transcription`
- `speech`
- `classification`

Profiles define the required capabilities and constraints.

Routing policies determine which eligible model deployment or provider satisfies a request.

### 8.4 Model Gateway

The Model Gateway is the controlled inference entry point.

It must:

1. Authenticate the caller.
2. Verify permission to invoke the requested profile or deployment.
3. Resolve the routing policy.
4. Select an eligible model endpoint.
5. Retrieve authorized provider credentials.
6. Enforce request constraints.
7. Invoke the endpoint.
8. Normalize supported response formats.
9. Record usage and operational metadata.
10. Return the result.

The Model Gateway must not assume that every model deployment is accessible to every component.

### 8.5 Model Runtime Manager

The Model Runtime Manager owns locally managed inference deployments.

It is responsible for:

- Loading and unloading models.
- Deployment lifecycle.
- Hardware compatibility.
- GPU and CPU allocation.
- Memory requirements.
- Model runtime configuration.
- Health checks.
- Runtime resource monitoring.

It does not own the model artifact registry or general artifact storage.

### 8.6 Model execution security

Models are untrusted computational systems.

Model output must not directly grant permissions or bypass platform authorization.

Tool execution, external access, and data retrieval must remain mediated by their respective subsystems.

## 9. Workflow System Contract

### 9.1 Workflow authority

The Workflow System owns workflow definitions and execution coordination.

A workflow is a declarative definition of work to be performed.

A workflow execution is an independent operational record.

### 9.2 Workflow execution

Each execution must reference:

- Workflow identity.
- Immutable workflow version.
- Initiating principal.
- Execution identity.
- Input references.
- Delegated permissions.
- Execution state.
- Task records.
- Result references.
- Correlation identifiers.

### 9.3 Task execution

Task definitions describe what should be done.

Task executions describe what actually happened.

Task attempts represent retries or repeated execution attempts.

The system must not treat task delivery as proof of successful completion.

### 9.4 Component invocation

Workflows invoke capabilities through approved subsystem interfaces.

Examples:

- Harness invocation through Harness Management.
- Model inference through the Model Gateway.
- MCP tools through the MCP Gateway.
- Connector operations through Connector Runtime.
- Data access through the Data Access Gateway.
- Component operations through authorized component interfaces.

The Workflow System must not directly access another subsystem's private database or internal runtime state.

### 9.5 Durability

Workflow execution state must persist independently of worker process lifetime.

Workers must be replaceable.

A worker failure must not destroy the authoritative workflow execution record.

### 9.6 Delivery and retries

The baseline execution model assumes at-least-once task delivery.

Exactly-once execution across arbitrary external services cannot be guaranteed.

Tasks that perform external side effects must use idempotency keys, reconciliation, or compensation where appropriate.

### 9.7 Independent harness operation

Harnesses must be able to perform supported local operations without the central Workflow System being continuously available.

The Workflow System coordinates work but does not own every harness's operational existence.

## 10. Security Contract

### 10.1 Shared security authority

The Security System is the authoritative source for identity and authorization policies.

Individual subsystems must not create independent, conflicting permission systems.

They may maintain resource-specific policy metadata, but authorization must use shared security contracts.

### 10.2 Authentication boundary

Every protected operation must identify its principal.

Unauthenticated internal network traffic must not be considered trusted.

### 10.3 Authorization boundary

Every protected resource operation must be authorized at its enforcement boundary.

A successful authentication does not imply authorization.

A declared capability does not imply permission.

An installed component does not imply trust.

### 10.4 Delegated authority

When a workflow, harness, agent, or component performs work on behalf of a user, delegated authority must be explicit.

The system must retain:

- Original initiating principal.
- Acting principal.
- Delegation source.
- Granted scope.
- Applicable restrictions.
- Expiration.
- Relevant audit context.

Delegation must not silently transfer unrestricted administrative authority.

### 10.5 Secrets

All sensitive credentials must be accessed through the Secrets Manager or an approved credential interface.

Credentials must not be copied into component manifests, workflow definitions, model prompts, or ordinary logs.

### 10.6 Enforcement location

Security enforcement must occur outside LLM reasoning.

Prompts and model instructions may guide behavior, but security policies are enforced by platform services and runtime boundaries.

### 10.7 Runtime isolation

Execution isolation is enforced by Runtime Security Manager and deployment infrastructure.

The platform must not treat containerization as a substitute for authorization.

### 10.8 Audit

Security-sensitive operations must generate auditable events.

The Audit Service must retain sufficient context to identify who or what performed an operation, on which resource, under which authority, and with what result.

## 11. Authoritative Cross-System Interaction Contracts

This section defines the principal allowed interactions between subsystems.

| Initiating subsystem | Target subsystem | Contract |
|---|---|---|
| Component Installer | Security | Validate identity, permissions, and authorization |
| Component Installer | Data Plane | Retrieve and verify component artifacts |
| Component Installer | Category Runtime | Provision the appropriate runtime |
| Harness Manager | Component System | Resolve and manage component instances |
| Harness Runtime | Model Gateway | Invoke authorized model profiles |
| Harness Runtime | Data Access Gateway | Read and write authorized data |
| Harness Runtime | MCP Gateway | Invoke authorized tools |
| Workflow Engine | Harness Manager | Invoke authorized harness operations |
| Workflow Engine | Model Gateway | Invoke authorized model operations |
| Workflow Engine | MCP Gateway | Invoke authorized tool operations |
| Workflow Engine | Connector Runtime | Execute authorized connector operations |
| Workflow Engine | Data Plane | Store and retrieve execution artifacts |
| Model System | Data Plane | Retrieve model artifacts |
| Model System | Secrets Manager | Retrieve authorized provider credentials |
| MCP Gateway | External MCP Server | Perform scoped authenticated tool operations |
| Data Plane | Security | Evaluate resource access policies |
| Every subsystem | Audit Service | Publish relevant security and operational events |

### 11.1 Interface rule

Subsystems must communicate through explicit interfaces.

They must not depend on another subsystem's private implementation details.

The following are prohibited architectural shortcuts:

- Direct writes to another subsystem's tables.
- Unrestricted shared database access.
- Direct access to another subsystem's private storage.
- Direct manipulation of another subsystem's lifecycle state.
- Bypassing authorization through internal network access.
- Passing broad credentials to avoid defining service contracts.

### 11.2 Internal communication

The initial modular monolith may use direct internal service interfaces for synchronous operations.

Asynchronous operations should use defined event or task contracts.

An internal function call is not exempt from authorization requirements when it crosses a meaningful resource or trust boundary.

## 12. Canonical Lifecycle and State Ownership

Every subsystem must own its own authoritative state.

Other subsystems may observe state through defined APIs or events but must not independently modify it.

| Resource | Authoritative owner |
|---|---|
| Component package | Component Registry |
| Installed component instance | Component Installer / Lifecycle Manager |
| Harness | Harness Management |
| Model metadata | Model Registry |
| Model artifact | Data Plane |
| Model deployment | Model Runtime Manager |
| Harness runtime instance | Harness Runtime |
| Resource allocation | Resource Management |
| Usage event ledger and summaries | Metering |
| Model endpoint | Model System |
| Workflow definition | Workflow Registry |
| Workflow execution | Workflow Execution Manager |
| Task execution | Workflow Execution Manager |
| Data namespace | Data Plane |
| Artifact metadata | Data Plane |
| Identity | Identity Manager |
| Authorization policy | Policy Manager |
| Secret | Secrets Manager |
| Audit record | Audit Service |

### 12.1 Desired and observed state

Resources with managed lifecycles should distinguish:

- Desired state.
- Observed state.

For example, a model deployment may have desired state `running` while observed state is `loading`.

The controller responsible for that resource reconciles the difference.

No unrelated subsystem may independently force a resource into an observed state.

### 12.2 State transitions

Lifecycle transitions must be validated by the owning subsystem.

Invalid state transitions must be rejected.

State changes must generate relevant events.

## 13. Configuration and Dependency Contracts

### 13.1 Configuration ownership

Each subsystem owns its configuration schema.

The platform may provide a shared configuration service, but it must not merge unrelated configuration domains into an unstructured global configuration object.

### 13.2 Configuration layers

The architecture should support:

1. Platform defaults.
2. Deployment configuration.
3. Organization configuration.
4. Component configuration.
5. Harness configuration.
6. Workflow execution configuration.
7. Runtime-specific configuration.

The effective configuration must be deterministic and traceable.

### 13.3 Secrets references

Configuration may reference secrets through stable secret identifiers.

Configuration must not contain plaintext secret values.

### 13.4 Dependency resolution

The Component System resolves install-time dependencies.

Runtime service dependencies are validated by the relevant subsystem.

A component dependency declaration must not create unrestricted access to the dependency's resources.

### 13.5 Compatibility

Components must declare supported platform and API compatibility.

The platform must validate compatibility before installation or update.

## 14. Events and Messaging

### 14.1 Event architecture

Subsystems should publish structured events for relevant state changes.

Examples:

- `component.installed`
- `component.updated`
- `component.failed`
- `harness.started`
- `harness.degraded`
- `model.deployed`
- `model.unloaded`
- `workflow.started`
- `workflow.completed`
- `workflow.failed`
- `artifact.available`
- `artifact.revoked`
- `permission.granted`
- `permission.revoked`
- `security.incident.created`

These names are proposed event contracts.

### 14.2 Event envelope

Events should include:

- Event identifier.
- Event type.
- Schema version.
- Timestamp.
- Producing subsystem.
- Resource identity.
- Correlation identifier.
- Relevant actor identity.
- Payload.

Sensitive values must not be included unnecessarily.

### 14.3 Event delivery

The event architecture must support:

- Durable delivery for events requiring reliable processing.
- Consumer acknowledgments.
- Retry behavior.
- Duplicate detection.
- Event versioning.
- Dead-letter handling.
- Replay where permitted.

Event delivery does not imply that the receiving subsystem has completed its operation.

### 14.4 Source of truth

Events communicate state changes.

They are not substitutes for authoritative resource records.

Consumers must be able to retrieve current state from the owning subsystem.

### 14.5 Messaging implementation

A replaceable messaging interface should be established.

NATS JetStream is a candidate for durable event and task messaging.

The initial implementation may use simpler mechanisms where appropriate, but must preserve the defined event contracts.

## 15. Execution Architecture

### 15.1 Native execution model

Zentronic owns its workflow definition, orchestration API, execution state model, and task contracts.

External orchestration systems are optional backend candidates, not mandatory platform dependencies.

### 15.2 Execution components

The logical execution architecture includes:

- Workflow Registry.
- Workflow Validator.
- Execution Coordinator.
- Scheduler.
- Trigger Manager.
- Task Queue.
- Task Workers.
- Signal Manager.
- Recovery Manager.
- Execution State Manager.

These may initially run within a small number of processes.

### 15.3 Independent runtimes

Harnesses, model deployments, MCP servers, and other components may execute independently of the central control process.

The central platform coordinates and governs them without requiring every operation to be executed inside the central backend.

### 15.4 Backend replaceability

Workflow execution backend, messaging implementation, container runtime, storage backend, and model provider adapters must be replaceable through stable interfaces.

Replacing an implementation must not require redefining the public component, workflow, or model contracts.

## 16. Storage and Persistence Architecture

### 16.1 Authoritative repositories

The platform should use separate logical repositories for:

- Platform and organization configuration.
- Component metadata.
- Harness metadata.
- Model metadata.
- Workflow definitions and executions.
- Security identities and policies.
- Data Plane catalog metadata.
- Audit records.

These may share one PostgreSQL deployment initially, but their schemas, ownership, migrations, and access boundaries must remain distinct.

### 16.2 Relational data

PostgreSQL is the proposed primary relational database.

SQLAlchemy 2 async and Alembic are proposed implementation choices.

Each subsystem owns its tables and migrations.

Cross-subsystem access must use defined service interfaces rather than direct table access.

### 16.3 Cache

Redis is a proposed cache and transient coordination backend.

It must not become the sole authoritative store for:

- Workflow execution state.
- Component lifecycle state.
- Model deployment definitions.
- Security identities.
- Audit records.
- Persistent artifacts.

### 16.4 Object and artifact storage

S3-compatible object storage is the proposed production storage abstraction.

Local filesystem storage should be supported for development and simple deployments.

Physical storage backends must remain replaceable.

### 16.5 Analytical data

Parquet, DuckDB, and Polars are candidates for analytical and dataset-processing workloads.

They should not replace the authoritative relational control-plane database.

Vector indexing may use pgvector initially, with an adapter boundary for future alternatives.

## 17. Security and Trust Boundaries

The architecture must explicitly recognize the following trust boundaries:

1. Human user to platform.
2. External client to API.
3. Control Plane to Execution Plane.
4. Component to host.
5. Component to component.
6. Harness to Data Plane.
7. Harness to Model Gateway.
8. Workflow to execution worker.
9. Platform to external provider.
10. Node to node.
11. Tenant to tenant.
12. Publisher to artifact registry.
13. Artifact registry to installer.
14. Model to tool interface.

Every boundary must define:

- Identity.
- Authentication requirements.
- Authorization requirements.
- Allowed operations.
- Data exposure.
- Failure behavior.
- Audit requirements.

Trust must not be inferred from network location, installation status, or publisher reputation alone.

## 18. Deployment Architecture

### 18.1 Initial deployment model

The initial platform should target a single-node deployment with modular internal services and isolated execution processes.

This provides a manageable development and operational baseline without sacrificing future distributed deployment.

### 18.2 Runtime abstraction

The deployment architecture should expose a runtime adapter.

Initial target:

- Docker and Docker Compose.

Future candidates:

- Podman.
- Kubernetes.
- k3s.
- Other OCI-compatible execution environments.

The platform must avoid embedding Docker-specific assumptions throughout component and workflow definitions.

### 18.3 Node architecture

Distributed deployments should introduce:

- Node Registry.
- Node Identity.
- Node Health.
- Runtime Capability Discovery.
- Resource Scheduling.
- Artifact Cache Management.
- Workload Placement.
- Node Revocation.

The logical subsystem contracts must remain consistent across nodes.

### 18.4 Failure independence

The platform must distinguish failure domains.

For example:

- A model runtime failure must not destroy workflow definitions.
- A worker failure must not destroy workflow execution state.
- A Data Plane outage must not corrupt component registry metadata.
- A control-plane outage should not automatically stop healthy independent harnesses.
- A node failure must not invalidate all platform identities.

Operations requiring unavailable dependencies may fail or pause, but unrelated subsystems should remain operational where practical.

## 19. Resource Management and Scheduling

### 19.1 Resource dimensions

Resource management should account for:

- CPU.
- Memory.
- GPU.
- GPU memory.
- Storage.
- Network bandwidth.
- Concurrent executions.
- Model loading cost.
- Artifact transfer cost.

### 19.2 Ownership

The Model Runtime Manager owns model-specific resource requirements.

The Runtime Manager owns execution environment constraints.

The Workflow System owns workflow concurrency and execution scheduling.

The platform resource manager coordinates shared capacity and placement.

No subsystem may silently exceed platform resource limits.

### 19.3 Resource admission

Before provisioning a workload, the responsible manager must validate:

- Resource availability.
- Resource compatibility.
- Applicable quotas.
- Permission to use the requested resources.
- Deployment policy.

A resource request is not a guarantee of allocation.

## 20. Observability and Audit Contracts

### 20.1 Observability

All subsystems should emit structured logs, metrics, and traces.

OpenTelemetry is the proposed common instrumentation standard.

Operational telemetry should support correlation across:

- Component installation.
- Harness invocation.
- Workflow execution.
- Task execution.
- Model inference.
- Data access.
- External tool calls.

### 20.2 Audit distinction

Operational logs and security audit records are separate concepts.

Operational logs describe system behavior.

Audit records establish security-relevant accountability.

They may share infrastructure, but audit integrity and retention must be governed independently.

### 20.3 Correlation

A common correlation identifier should link related operations across subsystems.

This must not be used as an authorization credential.

### 20.4 Sensitive information

Telemetry must redact credentials and sensitive data.

A tracing system must not become a path for leaking model provider keys, secrets, or private artifact contents.

## 21. Commercial Architecture Boundaries

The commercial model must not compromise the platform's architectural independence.

### 21.1 Self-hosted edition

The self-hosted edition remains a complete functional platform.

It must not require:

- Subscription validation.
- Vendor authentication.
- Mandatory vendor telemetry.
- Cloud-hosted inference.
- Paid component access for basic platform operation.

Users provide their own compute, storage, and operational maintenance.

### 21.2 Managed cloud

Managed cloud is an optional service.

It may provide:

- Hosted infrastructure.
- Managed storage.
- Managed model inference.
- Hosted execution.
- Backup and recovery.
- Centralized administration.
- Additional security and operational capabilities.

### 21.3 Marketplace

The Marketplace distributes components and related artifacts.

It is separate from local runtime execution.

Purchasing or discovering a component does not automatically install or execute it.

Third-party publishers may define their own pricing and licensing terms.

### 21.4 Model commerce

Model artifacts, hosted model inference, dedicated model deployments, and BYOM are separate commercial offerings.

The platform must distinguish the cost of:

- Model artifact acquisition.
- Model hosting.
- Inference usage.
- Dedicated compute.
- External provider charges.

BYOM must remain a first-class capability without a mandatory Zentronic model surcharge.

### 21.5 Metering

The Metering subsystem owns the durable usage event ledger, usage attribution, aggregation, and usage summaries. Source subsystems remain authoritative for the underlying facts they emit: Model records invocation/deployment usage facts, Workflow records execution usage facts, Harness Runtime reports runtime consumption, Data Plane reports storage/transfer usage, and Resource Management records allocations and capacity.

Allocation is not actual consumption. Operational telemetry is not a billing ledger. Metering records must preserve source identity and correlation so that usage can be reconciled without making Metering the owner of the originating business or runtime state.

Usage metering should be designed into the architecture even if billing is not activated initially.

Potential metering dimensions include:

- Input and output tokens.
- Model runtime.
- GPU time.
- CPU and memory usage.
- Storage.
- Artifact transfer.
- Workflow execution.
- Component usage.
- External provider usage.

Metering records must be attributable to the relevant organization, harness, model deployment, workflow, or component.

## 22. Proposed Technology Baseline

The following summary is aligned with the selected implementation directions in the Technical Architecture Decision Register (Document 07). Document 07 is authoritative for the implementation selection, priority, status, rationale, alternatives, and validation requirements.

| Area | Selected direction | Priority/status |
|---|---|---|
| Language, API, validation | Python 3.14+, FastAPI, Pydantic v2 | P0 |
| ORM and migrations | SQLAlchemy 2 async and Alembic | P0 |
| Relational database | PostgreSQL | P0 |
| Cache | Redis | P1 |
| Initial artifact storage | Filesystem through replaceable storage abstraction | P0 |
| S3-compatible storage | Adapter | P1 |
| Container runtime | OCI-compatible interface; Docker and Compose initially | P0 |
| Alternative runtimes | Podman and Kubernetes | P2/deferred |
| Task and event delivery | PostgreSQL-backed task queue and transactional outbox | P0 |
| Distributed messaging | NATS JetStream | P2/deferred |
| Workflow engine | Native durable engine; no mandatory Temporal dependency | P0 |
| External workflow engine | Temporal evaluation | Deferred/optional |
| Model integration | Provider adapter architecture | P0 |
| Local model runtimes | Ollama and llama.cpp as candidate integrations; select per deployment requirements | Candidate integrations, not mandated dependencies |
| Analytics and vector search | Parquet, DuckDB, Polars, pgvector | P1 |
| Identity and authorization | Native local identity and deterministic RBAC/ABAC | P0 |
| External identity/policy | OIDC optional; OPA adapter deferred | P1/P2 |
| Secrets | Native encrypted interface and local backend | P0 |
| External secrets backend | OpenBao adapter | P2/deferred |
| Observability | OpenTelemetry | P1 |
| Metrics and dashboards | Prometheus/Grafana candidates | Optional integrations |

Technology evaluation must still consider licensing, maintenance, resource consumption, operational complexity, integration quality, and long-term replaceability.

Each technology must be evaluated for:

- Licensing.
- Maintenance.
- Resource consumption.
- Operational complexity.
- Integration quality.
- Long-term replaceability.

## 23. Implementation Architecture and Package Boundaries

The initial implementation should be a modular monolith with explicit internal interfaces.

Proposed top-level layout:

```text
zentronic/
├── src/
│   └── zentronic/
│       ├── api/
│       ├── core/
│       ├── platform/
│       ├── components/
│       ├── harnesses/
│       ├── data_plane/
│       ├── models/
│       ├── workflows/
│       ├── security/
│       ├── runtime/
│       ├── marketplace/
│       ├── connectors/
│       ├── mcp/
│       ├── observability/
│       ├── metering/
│       └── infrastructure/
├── migrations/
├── tests/
│   ├── unit/
│   ├── integration/
│   ├── contract/
│   ├── security/
│   └── end_to_end/
├── deployment/
│   ├── compose/
│   ├── containers/
│   └── configuration/
└── docs/
    ├── architecture/
    ├── specifications/
    ├── decisions/
    └── operations/
```

This is a proposed repository organization.

It does not require every directory to become an independent Python package or service.

### 23.1 Dependency direction

Core domain packages must not depend on infrastructure implementations.

Preferred dependency direction:

```text
API / Interface
      |
Application Services
      |
Domain Contracts
      |
Infrastructure Adapters
```

Subsystems may depend on shared contracts, but must not import each other's private implementation modules.

### 23.2 Interface-first implementation

Each subsystem must expose:

- Public service interfaces.
- Domain models.
- Input and output schemas.
- Events.
- Error contracts.
- Authorization requirements.
- Lifecycle contracts.

Infrastructure adapters implement these interfaces.

This allows individual backends to change without changing platform-level contracts.

## 24. Authoritative Architectural Decisions

The following decisions are established for the Zentronic architecture.

| ID | Decision | Status |
|---|---|---|
| ZAB-001 | Zentronic is local-first and self-hostable | Established |
| ZAB-002 | The self-hosted edition must be functionally complete | Established |
| ZAB-003 | The platform begins as a modular monolith | Established |
| ZAB-004 | Harnesses are independently identifiable operational units | Established |
| ZAB-005 | The Universal Component System supports dynamic component categories | Established |
| ZAB-006 | Component package identity is separate from component instance identity | Established |
| ZAB-007 | Component capabilities are separate from permissions | Established |
| ZAB-008 | Installation does not imply unrestricted trust | Established |
| ZAB-009 | The Data Plane is the authoritative artifact storage subsystem | Established |
| ZAB-010 | Model artifacts are distinct from deployments and endpoints | Established |
| ZAB-011 | BYOM is a foundational platform capability | Established |
| ZAB-012 | Model invocation passes through a controlled Model Gateway | Established |
| ZAB-013 | Workflow definitions and workflow executions are distinct | Established |
| ZAB-014 | Task definitions and task executions are distinct | Established |
| ZAB-015 | Workflow execution state must be durable | Established |
| ZAB-016 | Workflow coordination does not own component lifecycle | Established |
| ZAB-017 | Harnesses can operate independently where dependencies permit | Established |
| ZAB-018 | Security authorization is enforced outside LLM prompts | Established |
| ZAB-019 | All protected data access uses an authorized boundary | Established |
| ZAB-020 | Secrets are centrally managed and not embedded in artifacts | Established |
| ZAB-021 | Internal network location does not imply trust | Established |
| ZAB-022 | Audit records are distinct from ordinary operational logs | Established |
| ZAB-023 | Subsystems own their authoritative state | Established |
| ZAB-024 | Cross-subsystem communication uses defined interfaces | Established |
| ZAB-025 | Runtime, messaging, storage, and provider backends should be replaceable | Established |
| ZAB-026 | Usage metering is designed into the architecture | Established |
| ZAB-027 | Marketplace distribution is separate from runtime execution | Established |
| ZAB-028 | Managed cloud is optional and does not define self-hosted dependencies | Established |

## 25. Open Architecture Decisions

The following table distinguishes directions already selected in Document 07 from the remaining detail that still requires resolution. A selected baseline is not reopened merely because its detailed implementation is incomplete.

| ID | Decision area | Current status and authoritative direction | Remaining resolution |
|---|---|---|---|
| ZAB-O01 | Durable messaging | PostgreSQL-backed task queue and transactional outbox selected; NATS JetStream deferred (TADR-007–009) | Queue schema, polling/dispatch behavior, operational limits and replay tests |
| ZAB-O02 | Workflow backend | Native durable workflow engine and PostgreSQL state selected; no mandatory Temporal dependency (TADR-010–012) | Engine design, recovery tests and optional adapter criteria |
| ZAB-O03 | Authorization engine | Native deterministic RBAC/ABAC selected; OPA optional/deferred (TADR-013–014) | Policy representation, performance, test coverage and extension boundary |
| ZAB-O04 | Secrets backend | Native encrypted secrets interface/backend selected; OpenBao deferred (TADR-017–018) | Key hierarchy, recovery, rotation and adapter contract |
| ZAB-O05 | Object storage | Filesystem-first storage abstraction selected; S3-compatible adapter is P1 (TADR-019–020) | Production S3-compatible provider selection and validation |
| ZAB-O06 | Identity integration | Native local identity selected; OIDC optional P1 (TADR-015–016) | Authentication details, provider compatibility and rollout |
| ZAB-O07 | Runtime abstraction | OCI-compatible interface and Docker/Compose initial implementation selected (TADR-024–026) | Adapter methods, capability discovery and failure mapping |
| ZAB-O08 | Distributed scheduling | Distributed node manager and placement scheduler deferred to P2 (TADR-033) | Node registration, placement policy and capacity reconciliation |
| ZAB-O09 | Tenant model | Organization and account-private isolation selected (TADR-032/039/040) | Verify restricted roles, scoped access, explicit sharing and recovery before acceptance |
| ZAB-O10 | Data retention | No single platform-wide retention policy selected | Define defaults by data class, deletion and backup interaction |
| ZAB-O11 | Artifact trust | Security requirements defined; implementation profile requires validation | Signing, publisher trust roots, scanning, quarantine and revocation |
| ZAB-O12 | Metering | Native usage event ledger selected at P1 (TADR-035) | Event dimensions, aggregation, attribution and reconciliation |
| ZAB-O13 | API versioning | Versioned REST and schema contracts selected (TADR-030) | Compatibility guarantees, deprecation periods and change policy |
| ZAB-O14 | Event schemas | Transactional outbox selected for initial delivery (TADR-008) | Canonical event envelope, schema evolution, ordering and replay rules |
| ZAB-O15 | Model profile routing | Capability-based model profiles selected (TADR-028) | Capability schema, policy constraints, routing and fallback validation |
| ZAB-O16 | Harness autonomy | Independent runtime with bounded, previously authorized local operation selected (TADR-037) | Outage matrix, authorization expiry behavior and resilience tests |

An implementation detail remains open only to the extent shown in the final column. It must not be described as an unresolved choice where Document 07 already establishes the architectural direction.

## 26. Cross-Specification Acceptance Criteria

The reconciled architecture is accepted when:

### Component System

- [ ] Component package and instance identities are distinct.
- [ ] Component categories can be extended without redesigning the registry.
- [ ] Component installation uses the security and Data Plane interfaces.
- [ ] Component lifecycle is distinct from specialized runtime lifecycle.
- [ ] Component permissions are explicitly requested and granted.

### Data Plane

- [ ] Artifact metadata and binary storage are distinct.
- [ ] Immutable artifact versions are supported.
- [ ] Data namespaces have explicit ownership.
- [ ] Shared artifacts do not imply unrestricted shared access.
- [ ] Data access is authorized through an enforcement boundary.
- [ ] Cache entries are non-authoritative and integrity-checked.

### Model System

- [ ] Model, version, artifact, deployment, and endpoint identities are distinct.
- [ ] Model artifacts are stored through the Data Plane.
- [ ] Model invocation passes through the Model Gateway.
- [ ] Provider credentials are retrieved through the Secrets Manager.
- [ ] Model invocation is independently authorized.
- [ ] BYOM works without requiring Zentronic-hosted inference.

### Workflow System

- [ ] Workflow definitions and executions are distinct.
- [ ] Tasks and task attempts are independently recorded.
- [ ] Execution state survives worker replacement.
- [ ] Workflow operations invoke subsystem interfaces.
- [ ] Delegated authority is explicit.
- [ ] External side effects have idempotency or reconciliation strategies.

### Security System

- [ ] Every protected resource has an identifiable owner.
- [ ] Authentication and authorization are distinct.
- [ ] Permissions are independently enforced.
- [ ] Secrets are centrally protected.
- [ ] Runtime and network boundaries are enforced.
- [ ] Audit records are generated for security-sensitive actions.
- [ ] Security does not depend on LLM compliance.

### Platform Architecture

- [ ] The platform runs in a self-hosted single-node deployment.
- [ ] Logical subsystem boundaries exist independently of deployment topology.
- [ ] Subsystems do not write to one another's private tables.
- [ ] Replaceable infrastructure adapters exist at appropriate boundaries.
- [ ] The platform can evolve toward distributed deployment without changing its fundamental resource contracts.

## 27. Architecture Governance

### 27.1 Change management

Any change to an established architectural decision must include:

- Decision identifier.
- Reason for change.
- Alternatives considered.
- Impacted specifications.
- Migration requirements.
- Security implications.
- Compatibility implications.
- Approval status.

### 27.2 Architecture Decision Records

Each significant implementation decision should be recorded in an Architecture Decision Record.

Proposed format:

```text
docs/decisions/
├── ADR-0001-modular-monolith.md
├── ADR-0002-component-identity.md
├── ADR-0003-data-plane-boundary.md
├── ADR-0004-model-gateway.md
├── ADR-0005-workflow-execution.md
└── ADR-0006-authorization-boundary.md
```

These filenames are proposed examples.

### 27.3 Specification synchronization

When an architectural contract changes, all affected specifications must be updated.

A change to component permissions, for example, may affect:

- Universal Component Specification.
- Security Specification.
- Workflow Specification.
- Model Specification.
- Data Plane Specification.

No subsystem specification should independently redefine a shared contract.

## 28. Final Architectural Baseline

Zentronic is a local-first, modular AI infrastructure platform built around independently identifiable and deployable harnesses and dynamically installable components.

The platform uses a shared Control Plane to manage resources, a separate Execution Plane to operate workloads, a Data Plane to store and mediate access to data, a Security Plane to enforce identity and authorization, and an Observability Plane to provide operational visibility and accountability.

The Universal Component System defines packaging, identity, dependencies, installation, and component lifecycle.

The Data Plane owns persistent artifacts, datasets, namespaces, and authorized data access.

The Model System owns model metadata, deployments, endpoints, provider adapters, and inference routing.

The Workflow System owns workflow definitions, task coordination, scheduling, durable execution state, and recovery.

The Security System owns identity, authentication, authorization, permissions, secrets, enforcement, and security audit.

Subsystems communicate through explicit contracts and events. They do not directly manipulate one another's private state.

Model artifacts, model deployments, and model endpoints are distinct resources. Component packages, installed instances, and runtime identities are distinct resources. Workflow definitions, executions, task definitions, and task attempts are distinct resources.

All protected operations are authenticated and authorized. Data access is mediated. Secrets are centrally managed. Runtime and network boundaries are enforced independently of LLM behavior.

The initial implementation is a modular monolith with isolated execution processes and replaceable infrastructure adapters. It begins with a self-hosted single-node deployment and evolves toward distributed and managed-cloud deployments without changing its foundational contracts.

This document is the authoritative cross-specification architecture baseline for Zentronic. Its version identifies its revision; its authority follows from the scope and precedence defined in Section 2, not from comparing version numbers with other specifications.

## 29. Foundational security architecture (ratification candidate)

Upon approval and merge, the following shared contracts govern every subsystem.
They supersede conflicting lower-level security defaults, not existing stronger
controls. Implementation acceptance remains separate.

| Pillar | Contract |
| --- | --- |
| Zero-trust architecture | Verify identity and authority for every protected operation; no implicit trust from location or membership. |
| Hierarchical isolation | Enforce tenant, account, resource and execution boundaries with explicit sharing and authorized oversight. |
| Cryptographic agility | Version algorithms and keys, preserve recovery, and separate crypto policy from isolation topology. |
| Adversarial agent containment | Externally enforce bounded, non-escalating execution authority; assume workloads can be compromised. |

| ID | Architectural principle |
| --- | --- |
| SEC-P01 | Deny by default and fail securely. |
| SEC-P02 | No implicit trust or inherited authority. |
| SEC-P03 | Mandatory tenant and account isolation with explicitly authorized sharing and oversight. |
| SEC-P04 | Least privilege and non-escalating delegation. |
| SEC-P05 | Complete mediation of protected operations. |
| SEC-P06 | Defense in depth and separation of duties. |
| SEC-P07 | External enforcement of agent security boundaries. |
| SEC-P08 | Cryptographic agility and independent key separation. |
| SEC-P09 | Continuous authorization and revocation at effect boundaries. |
| SEC-P10 | Accountable, tamper-evident security auditing. |
| SEC-P11 | Secure defaults across all deployment sizes. |
| SEC-P12 | Explicit trust boundaries and documented residual risks. |
| SEC-P13 | Security verification before acceptance. |
| SEC-P14 | Preserve platform and harness ownership boundaries. |
| SEC-P15 | Separate administrative authority, ownership, visibility and custody. |
| SEC-P16 | Scope oversight by role, relationship, resource and policy. |
| SEC-P17 | Independently audit privileged oversight. |
| SEC-P18 | Never implicitly delegate oversight to autonomous executions. |
| SEC-P19 | Preserve declared governance policy through cryptographic custody. |

A single-user deployment uses the same logical tenancy model as an enterprise.
Pooled infrastructure is the initial strategy; bridged (dedicated components)
and siloed (dedicated infrastructure) are evolutionary strategies, not current
capability claims. No strategy may disable logical isolation. Standard and
PQC-[beta] are independent cryptographic policies. Security owns policy and
delegation; owning subsystems enforce them. Harnesses retain internal agent
strategy and coordination. Managed runtime containment is distinct from
unmanaged integration trust. See the Security Specification section 30 and
the [verification register](../development/SECURITY_VERIFICATION.md).

Account privacy permits explicitly authorized oversight under Security section
30.5, never implicit administrator access. Personal, family, team and enterprise
policies share one authorization architecture. Governance does not override
mandatory tenant boundaries or workload containment.

Optional security integrations augment native enforcement; no plugin may replace mandatory controls or acquire implicit administrative authority. See Security §30.6.
