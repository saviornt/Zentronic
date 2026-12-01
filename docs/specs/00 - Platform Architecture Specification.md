# Platform Architecture Specification

## Project Architecture and Product Specification

**Document:** Platform Architecture Specification
**Version:** 1.0  
**Status:** Baseline specification for implementation  
**Product:** Zentronic - An AI Harness Platform  
**Architecture:** Modular, extensible, component-driven, distributed-capable  
**Primary deployment models:** Self-hosted, managed cloud, hybrid

---

## 1. Executive Summary

Zentronic is an extensible infrastructure platform for discovering, installing, configuring, managing, and executing specialized AI systems.

The platform provides a unified environment where users can combine independently deployable harnesses, agents, MCP servers, skills, workflows, models, connectors, and shared data resources.

Rather than being a single AI application, it functions as an operating platform for AI-powered systems.

The platform will support two primary deployment models:

1. **Self-hosted:** Users install and operate the platform on their own hardware without a platform subscription.
2. **Managed cloud:** Users subscribe to a hosted service that provides platform infrastructure and managed execution.

A hybrid deployment model will also allow users to combine local infrastructure with hosted services.

The platform will be designed as a commercial product from its inception while maintaining a fully functional self-hosted edition.

### 1.1 Core objectives

- Provide a universal environment for AI harness execution.
- Support independently developed and distributed components.
- Provide a marketplace for harnesses, MCP servers, skills, agents, workflows, connectors, and other extensions.
- Provide a Model Store with model discovery, artifact distribution, deployment, and inference options.
- Support Bring Your Own Model (BYOM).
- Provide centralized shared data infrastructure with granular access control.
- Support independent harness execution and coordinated workflows.
- Support single-machine and distributed deployments.
- Provide local-first operation without mandatory cloud dependencies.
- Support third-party developers and commercial component distribution.
- Provide optional managed cloud hosting and compute.

## 2. Architectural Principles

The platform must follow these principles:

#### 2.1 Extensibility

New functionality must be installable without modifying the platform's core source code.

#### 2.2 Component independence

Harnesses, MCP servers, skills, agents, and other components must be independently versioned, packaged, installed, updated, and removed.

#### 2.3 Local-first operation

Self-hosted installations must be fully functional without depending on the platform vendor's infrastructure.

#### 2.4 Shared infrastructure

Models, datasets, artifacts, and approved resources should be reusable across authorized harnesses.

#### 2.5 Security by default

Components receive only explicitly authorized permissions and resources.

#### 2.6 Runtime independence

Harnesses should continue operating independently when central orchestration services are unavailable, subject to their dependencies.

#### 2.7 Replaceable infrastructure

External technologies must be integrated through internal interfaces rather than becoming permanent architectural dependencies.

#### 2.8 AI-independent management

Essential platform functions must not depend on an LLM. Installation, authorization, scheduling, lifecycle management, auditing, and recovery must remain deterministic.

#### 2.9 Deployment portability

The same component package should be deployable in self-hosted, VPS, and distributed environments without requiring changes to its implementation.

## 3. High-Level Architecture

The platform consists of five principal architectural areas:

1. Management and Marketplace Layer
2. Control Plane
3. Runtime and Execution Plane
4. Shared Services Layer
5. Shared Data Plane

Infrastructure provides the underlying compute, storage, networking, and container execution capabilities.

These five areas are architectural groupings, not five additional planes. They map to the canonical logical planes defined by the Platform Architecture Baseline (Document 06):

| Document 00 architectural area | Canonical plane or responsibility |
|---|---|
| Management and Marketplace Layer | User-facing product and management capabilities spanning the Control Plane; marketplace distribution is not an execution authority |
| Control Plane | Control Plane |
| Runtime and Execution Plane | Execution Plane |
| Shared Services Layer | Reusable services implemented by their authoritative owners; not a separate authority plane |
| Shared Data Plane | Data Plane |
| Identity, authorization, security enforcement, and audit | Security Plane, regardless of which layer consumes those services |
| Logs, metrics, traces, health, and operational diagnostics | Observability Plane |
| Compute, storage, networking, and container infrastructure | Underlying infrastructure supporting all planes |

Security and Observability are cross-cutting logical planes, not merely optional shared services. The five-area overview remains useful as a product/system decomposition; Document 06 is authoritative for plane boundaries and subsystem ownership.

### 3.1 Management and Marketplace Layer

Provides the user-facing interfaces for operating the platform.

Components:

- Management UI
- Platform CLI
- Management API
- Component Marketplace
- Model Store
- Publisher Portal
- Organization and account management

Responsibilities:

- Discover available components.
- Install and configure components.
- Manage harness instances.
- Manage model deployments.
- Configure workflows.
- Manage permissions and credentials.
- View execution history and resource consumption.
- Manage subscriptions and purchases.
- Publish and maintain third-party components.

### 3.2 Control Plane

The control plane manages platform state, component lifecycle, authorization, scheduling, and infrastructure coordination.

Core subsystems:

- Component Registry
- Component Manager
- Dependency Resolver
- Lifecycle Manager
- Capability Registry
- Scheduler
- Resource Manager
- Identity Service
- Policy Engine
- Secrets Manager
- Configuration Manager
- Node Manager
- Health Monitor
- Audit Service
- Billing and Metering Service

The control plane must be dynamically extensible.

It must discover component capabilities and requirements through declared contracts rather than relying on hardcoded knowledge of individual harnesses.

### 3.3 Runtime and Execution Plane

Responsible for executing installed components.

Responsibilities:

- Container provisioning.
- Harness execution.
- MCP server execution.
- Agent execution.
- Workflow execution.
- Resource allocation.
- Health monitoring.
- Restart and recovery.
- Execution isolation.
- Runtime configuration.

Initial container runtime: Docker.

The architecture must support additional runtime adapters, including Podman and distributed container orchestration.

### 3.4 Shared Services Layer

Provides reusable services to all authorized harnesses.

Services include:

- Model Gateway
- Model Runtime Manager
- MCP Gateway
- MCP Registry
- Workflow Engine
- Event Infrastructure
- Data Access Gateway
- Notification Service
- Identity and Authorization
- Observability

### 3.5 Shared Data Plane

The data plane provides persistent storage and controlled access to shared resources.

It is responsible for:

- Model artifacts.
- Component artifacts.
- Datasets.
- Generated artifacts.
- Metadata and catalogs.
- Versioning and provenance.
- Shared retrieval resources.
- Approved common datasets.

Harnesses may also maintain private domain-specific storage.

The data plane must remain logically separate from the control plane and execution plane.

### 3.6 Platform-level and harness-level orchestration

Zentronic provides orchestration at the platform level, while each harness remains responsible for its own internal operating strategy.

**Platform-level orchestration** coordinates independently managed harnesses and platform components. The native Workflow Engine owns cross-harness workflow definitions, versions, triggers, scheduling, approvals, durable workflow and task state, retries between workflow steps, and recovery. It invokes harnesses through authorized Harness Management interfaces and treats each harness operation as a declared capability with an explicit input, output, and execution contract.

**Harness-level orchestration** is the responsibility of the harness. A harness may define, bundle, reference, instantiate, configure, delegate work to, and coordinate its own agents or subagents. It owns its internal task decomposition, agent selection and delegation, context and memory strategy, internal model/tool selection within granted permissions, agent-level evaluation, and internal retry or handoff behavior. A harness may implement these functions using its own framework or delegate them to an external service, provided the integration is authorized and declared.

The boundary is intentional:

- Zentronic manages harness packages, installations, instances, runtime environments, platform permissions, resource limits, and cross-harness operations.
- The harness manages its internal agents and specialized task execution. Zentronic does not need to understand or persist the harness's private agent graph to supervise the harness as a platform resource.
- The Harness Runtime supervises the harness workload; it does not become the agent orchestrator merely because agent processes execute inside that workload.
- The Workflow Engine may invoke an independently installed Agent component directly when a workflow explicitly models that agent as a platform-level step. This does not grant it ownership of agents that are internal to a harness.
- Harnesses may continue supported local operations without continuous availability of the platform Workflow Engine, subject to platform security, resource, and dependency policies.

A harness cannot use its internal orchestration layer to expand its granted permissions, bypass platform gateways, or access another harness's private state. Platform policy and authorization remain authoritative at every enforcement boundary.

## 4. Universal Component Architecture

The universal component system is the central extensibility mechanism.

All installable components must conform to a common package contract with component-specific extensions.

### 4.1 Component categories

Initial supported categories:

| Component | Purpose |
|---|---|
| Harness | Complete specialized operational system |
| MCP Server | Exposes tools and capabilities through MCP |
| Skill | Reusable knowledge, instructions, and task procedures |
| Agent | Specialized AI worker |
| Connector | Integration with external systems |
| Workflow | Reusable orchestration definition |
| Model | Model metadata and associated artifacts |
| Evaluator | Testing, benchmarking, and quality assessment |
| Data Package | Reusable datasets and schemas |

Additional categories may be introduced without redesigning the platform.

### 4.2 Component package requirements

Each package must declare:

- Component identifier.
- Component category.
- Publisher.
- Version.
- Description.
- Platform compatibility.
- Dependencies.
- Runtime requirements.
- Resource requirements.
- Provided capabilities.
- Requested permissions.
- Configuration schema.
- Storage requirements.
- Network requirements.
- Lifecycle behavior.
- Licensing information.
- Artifact integrity information.

### 4.3 Component lifecycle

The universal component lifecycle must support the states defined by the Universal Component Specification (Document 01):

- Registered
- Validating
- Validated
- Installing
- Installed
- Configuring
- Starting
- Running
- Degraded
- Failed
- Suspended
- Updating
- Stopping
- Stopped
- Removing
- Archived

Not every component category uses every state. Provisioning is an installation/runtime operation, not an additional universal component state. Harness runtime-instance lifecycle is defined separately by the Harness Runtime Specification (Document 09). The owning subsystem reconciles desired and observed state; component installation state must not be inferred solely from runtime state.

### 4.4 Package versioning

Packages must support:

- Immutable published versions.
- Semantic versioning where appropriate.
- Dependency constraints.
- Compatibility declarations.
- Explicit upgrade policies.
- Rollback to previous versions.
- Artifact checksums.
- Digital signatures.
- Software bill of materials (SBOM).

The package specification must be independently versioned from the platform implementation.

## 5. Component Marketplace

The Component Marketplace provides discovery, distribution, installation, and commercial transactions for platform components.

### 5.1 Marketplace subsystems

#### Catalog Service

Provides:

- Search.
- Categories.
- Filtering.
- Component descriptions.
- Documentation.
- Screenshots and previews.
- Publisher profiles.
- Compatibility information.
- Reviews and ratings.
- Pricing information.

#### Artifact Registry

Stores:

- Immutable package versions.
- Container images or image references.
- Package manifests.
- Dependencies and metadata.
- Checksums.
- Digital signatures.
- SBOMs.

The catalog and artifact registry must be independent systems.

#### Installation Manager

Responsible for:

- Dependency resolution.
- Compatibility validation.
- Permission review.
- Artifact retrieval.
- Installation.
- Configuration.
- Runtime provisioning.
- Registration.

#### Update Manager

Responsible for:

- Version discovery.
- Compatibility validation.
- Update notifications.
- Update execution.
- Rollback.
- Update policies.

#### Publisher Portal

Allows third-party developers to:

- Register as publishers.
- Publish components.
- Manage versions.
- Upload artifacts.
- Maintain documentation.
- Configure pricing.
- Review distribution and usage metrics.

### 5.2 Private marketplaces

The platform must support private component registries.

Organizations must be able to operate internal marketplaces without relying on the public marketplace.

### 5.3 Marketplace independence

Installed components must continue functioning if the public marketplace becomes unavailable.

The platform must not require continuous connectivity to the vendor's marketplace.

## 6. Model Store and Model Infrastructure

The Model Store is a first-class platform subsystem.

Model storage belongs to the shared data plane, making authorized model artifacts accessible to multiple harnesses.

### 6.1 Model Store subsystems

#### Model Catalog

Provides:

- Model discovery.
- Search and filtering.
- Model descriptions.
- Architecture information.
- Context window.
- Supported modalities.
- Licensing.
- Hardware requirements.
- Available quantizations.
- Benchmarks.
- Pricing.

#### Model Artifact Registry

Stores:

- Model weights.
- Tokenizers.
- Model configurations.
- Quantized variants.
- Runtime-specific artifacts.
- Fine-tuned versions.
- Associated metadata.

#### Model Runtime Manager

Responsible for:

- Model installation.
- Model loading and unloading.
- Runtime selection.
- Resource allocation.
- Deployment lifecycle.
- Runtime health.
- Hardware compatibility.
- Local artifact caching.

#### Model Gateway

Provides a unified model invocation interface.

Responsibilities:

- Model routing.
- Provider abstraction.
- Authentication.
- Authorization.
- Usage tracking.
- Rate limiting.
- Context validation.
- Cost accounting.
- Model profile resolution.

### 6.2 Model artifact, deployment, and endpoint separation

The platform must distinguish three entities:

**Model Artifact**

The immutable model files and associated metadata.

**Model Deployment**

A running instance of a model using a particular inference runtime and resource allocation.

**Model Endpoint**

The interface through which harnesses and other authorized clients invoke a deployment.

One artifact may support multiple deployments.

One deployment may expose multiple authorized endpoints.

### 6.3 Model Store categories

Initial categories:

- General-purpose language models.
- Reasoning models.
- Coding models.
- Embedding models.
- Vision-language models.
- Audio and speech models.
- Image-generation models.
- Rerankers.
- Domain-specific models.
- Fine-tuned models.

### 6.4 Model variants

A model may have multiple artifacts and formats:

- FP16.
- BF16.
- INT8.
- Q8.
- Q6.
- Q5.
- Q4.
- GGUF.
- Runtime-specific formats.

The catalog must distinguish model identity from artifact variant.

### 6.5 Bring Your Own Model

BYOM is a core platform capability.

Supported provider types should include:

- Ollama.
- llama.cpp.
- OpenAI-compatible endpoints.
- Self-hosted inference servers.
- Cloud model APIs.
- Custom user-defined endpoints.

Harnesses must use model profiles rather than hardcoding provider-specific implementations.

A model profile identifies the requested capability and resolves it to an authorized provider and deployment.

### 6.6 Model sharing

Authorized harnesses must be able to reuse centrally stored model artifacts and model deployments.

The platform must avoid unnecessary duplication of model files.

Access to artifacts must be controlled through the data access layer.

A harness must not automatically receive permission to modify, export, or redistribute a model merely because it can invoke that model.

### 6.7 Model caching

Distributed nodes should support local model artifact caches.

The central artifact registry remains authoritative.

Node caches must support:

- Integrity verification.
- Version pinning.
- Storage quotas.
- Cache eviction.
- Download resumption.
- Runtime compatibility validation.

Running deployments must not silently switch model versions.

## 7. Shared Data Plane

The data plane provides shared persistent infrastructure.

### 7.1 Storage categories

| Storage category | Contents |
|---|---|
| Model Storage | Model weights and associated artifacts |
| Component Storage | Harnesses, MCP servers, skills, agents, workflows |
| Dataset Storage | Raw, processed, and reference datasets |
| Artifact Storage | Reports, generated files, build outputs |
| Metadata Storage | Catalogs, schemas, ownership, provenance |
| Vector Storage | Embeddings and retrieval indexes |
| Shared Operational Storage | Approved reusable records |

### 7.2 Storage architecture

Proposed baseline:

- S3-compatible object storage for large artifacts.
- PostgreSQL for metadata, catalogs, and control-plane records.
- Parquet for analytical datasets.
- DuckDB and Polars for analytical processing.
- pgvector initially for vector retrieval.
- Redis for transient caching and coordination.

Specialized databases may be introduced when justified by specific harness requirements.

### 7.3 Data access

All shared resource access must be authorized.

Access flow:

1. Authenticate the component identity.
2. Identify the requested resource.
3. Evaluate policy.
4. Validate permissions.
5. Resolve metadata and version.
6. Provide authorized access.
7. Record relevant audit information.

Direct unrestricted access to shared storage is prohibited.

### 7.4 Private harness storage

Each harness may have private storage for its domain-specific state.

Examples:

- Trading: strategies, portfolio state, execution records.
- Research: research projects and reports.
- Development: repositories, build artifacts, task state.
- Business: operational records and customer information.

Shared storage must not imply universal access to private harness data.

### 7.5 Data provenance and reproducibility

The platform should track:

- Dataset versions.
- Model versions.
- Component versions.
- Workflow versions.
- Relevant execution parameters.
- Artifact lineage.

This is particularly important for reproducible research, financial backtesting, and model evaluation.

## 8. MCP Infrastructure

MCP is a first-class integration mechanism.

The platform will provide:

1. MCP Registry.
2. MCP Gateway.
3. MCP Server Runtime.
4. MCP Permission Management.
5. MCP Tool Discovery.
6. MCP Version Management.

Harnesses must receive explicitly scoped MCP permissions.

Examples:

- Research harness: read-only research and search tools.
- Trading research harness: market data access.
- Trading execution harness: separately authorized execution tools.
- Development harness: approved repository and development tools.

Permissions must be enforced by the gateway and underlying services, not merely described in prompts.

## 9. Workflow and Orchestration Platform

The platform will develop its own workflow automation and orchestration subsystem.

n8n will not be a mandatory dependency.

The workflow platform must integrate with harnesses, agents, MCP tools, model endpoints, connectors, and external events.

### 9.1 Workflow capabilities

Initial requirements:

- Visual workflow construction.
- Sequential execution.
- Parallel execution.
- Conditional branching.
- Scheduled triggers.
- Event-driven triggers.
- Harness invocation.
- MCP tool invocation.
- Model invocation.
- Human approval steps.
- Timeouts.
- Retry policies.
- Execution history.
- Versioning.
- Error handling.
- Recovery.

### 9.2 Workflow execution architecture

The platform must distinguish:

**Task Executor**

Handles short-lived tasks and simple execution.

**Workflow Engine**

Manages dependencies, branching, scheduling, and execution state.

**Durable Execution Backend**

Provides persistent workflow history, recovery, timers, and retry guarantees.

**Harness Runtime**

Executes domain-specific agent loops and operational logic.

The workflow engine must be independent of the harness implementation.

A replaceable backend interface should be established before selecting a durable execution technology.

Temporal may be evaluated as an optional backend. Its licensing, operational cost, and technical fit must be assessed before adoption.

### 9.3 Workflow independence

Harnesses must be capable of independent execution.

Centralized workflow orchestration should coordinate work when required, not become a mandatory dependency for every harness operation.

## 10. Harness Architecture

A harness is an independently deployable operational system.

It may contain:

- One or more agents.
- Internal workflows.
- Domain-specific business logic.
- Skills.
- MCP integrations.
- Model requirements.
- Private state.
- Evaluation logic.
- Configuration.
- Execution policies.

### 10.1 Harness requirements

Every harness must:

- Declare its capabilities.
- Declare its dependencies.
- Declare requested permissions.
- Declare resource requirements.
- Provide health information.
- Support platform lifecycle management.
- Communicate through standard interfaces.
- Support independent versioning.
- Report execution results and errors.

### 10.2 Harness SDK

The platform will provide a Python SDK initially.

The SDK should expose:

- Harness identity.
- Task submission and reporting.
- Model invocation.
- MCP discovery and invocation.
- Dataset access.
- Artifact storage.
- Event publication and subscription.
- Configuration.
- Health reporting.
- Structured logging.
- Telemetry.

The SDK must be backed by language-neutral contracts so other languages can be supported later.

## 11. Control Plane API and Contracts

The control plane will expose versioned management APIs.

The following namespaces summarize the intended domain capabilities. The canonical external REST route catalog is maintained in the Platform Backend API Specification (Document 10); this list must not be interpreted as an independent or competing route definition.

- `/api/v1/components`
- `/api/v1/installations`
- `/api/v1/marketplace` (planned Marketplace API; detailed contract is future scope)
- `/api/v1/harnesses`
- `/api/v1/workflows`
- `/api/v1/workflow-executions`
- `/api/v1/models`
- `/api/v1/model-deployments`
- `/api/v1/model-invocations`
- `/api/v1/mcp-servers`
- `/api/v1/connectors` (planned Connector API; detailed contract is future scope)
- `/api/v1/data/resources`
- `/api/v1/data/datasets`
- `/api/v1/artifacts`
- `/api/v1/roles`
- `/api/v1/policies`
- `/api/v1/resources`
- `/api/v1/nodes` (distributed node operations; P2/future scope)
- `/api/v1/operations`
- `/api/v1/audit/events`
- `/api/v1/usage`
- `/api/v1/billing` (managed-cloud/future billing scope)

Generic `/instances`, `/tasks`, `/deployments`, `/mcp`, and `/audit` roots are not canonical public resource collections. Instance, task, deployment, MCP, and audit operations are exposed through their owning domain routes in Document 10.

The task contract below describes a logical execution request. It does not require a generic public `/tasks` endpoint; workflow task execution is inspected through the workflow-execution API, while infrastructure task delivery remains internal.

### 11.1 Common task contract

A task should contain:

- Task ID.
- Harness ID.
- Instance ID.
- Operation.
- Input.
- Constraints.
- Requested resources.
- Creation timestamp.
- Correlation ID.
- Idempotency key.

Task results should contain:

- Task ID.
- Execution status.
- Output.
- Artifacts.
- Errors.
- Execution metrics.
- Completion timestamp.

### 11.2 API requirements

- Explicit API versioning.
- Schema validation.
- Structured errors.
- Correlation IDs.
- Idempotent task submission.
- Authentication and authorization.
- Explicit timeouts.
- Auditable management operations.

Management and execution interfaces should have separate authorization scopes.

## 12. Security and Trust Architecture

Security is a foundational platform requirement.

### 12.1 Identity

The platform must distinguish:

- Users.
- Organizations.
- Platform installations.
- Components.
- Harness instances.
- Service identities.
- Nodes.
- Model deployments.

### 12.2 Authorization

Support:

- Role-based access control.
- Fine-grained capability permissions.
- Component-specific permissions.
- Data access policies.
- Model invocation policies.
- Resource allocation policies.
- Organization boundaries.

### 12.3 Runtime isolation

Containers should use:

- Non-root execution.
- Dropped Linux capabilities.
- Read-only root filesystems where possible.
- Seccomp.
- AppArmor or equivalent.
- Resource quotas.
- Network restrictions.
- Scoped persistent volumes.
- No privileged containers by default.

### 12.4 Secrets

Credentials must not be stored in component manifests or container images.

The platform should provide scoped secret injection and rotation.

### 12.5 Marketplace trust

Requirements:

- Verified publisher identities.
- Signed packages.
- Artifact integrity checks.
- Dependency scanning.
- Vulnerability scanning.
- SBOM generation.
- Permission declarations.
- User approval for sensitive permissions.
- Component revocation.
- Emergency disable capability.

Package signatures establish provenance, not authorization.

A signed component must still undergo permission evaluation and runtime isolation.

## 13. Deployment Architecture

The platform must support three primary deployment profiles.

### 13.1 Single-machine deployment

Initial deployment target.

Characteristics:

- Docker Compose.
- Single Linux host.
- Local PostgreSQL.
- Local object storage.
- Local event infrastructure.
- Local or remote model providers.
- Containerized harnesses.
- Persistent volumes.
- Local monitoring.

The installation must be manageable through the platform UI and CLI.

### 13.2 Managed VPS deployment

First remote hosting target.

Characteristics:

- Remote control plane.
- Persistent databases.
- Persistent artifact storage.
- Secure external access.
- Containerized workloads.
- Managed backups.
- Resource limits.
- Optional remote inference providers.

A modest VPS must not be assumed to support large local model inference.

### 13.3 Distributed deployment

Future deployment profile.

Characteristics:

- Multiple compute nodes.
- Centralized management.
- Node registration.
- Resource-aware scheduling.
- GPU-aware placement.
- Shared data infrastructure.
- Local artifact caches.
- Persistent workload state.
- Failure detection and recovery.

The same component packages must operate across single-node and distributed deployments.

### 13.4 Runtime abstraction

The platform should initially implement Docker.

Runtime adapters should allow future support for:

- Podman.
- Kubernetes.
- k3s.
- Other compatible container execution systems.

The architecture must not couple harness business logic to a specific container runtime.

## 14. Technology Baseline

The following summary is aligned with the selected implementation directions in the Technical Architecture Decision Register (Document 07). Where an earlier technology candidate differs from a recorded TADR, the TADR is authoritative. Priorities distinguish the initial foundation from production-readiness and distributed capabilities.

| Area | Selected direction | Priority/status |
|---|---|---|
| Primary language | Python 3.14+ | P0 |
| API framework and validation | FastAPI and Pydantic v2 | P0 |
| ORM and migrations | SQLAlchemy 2 async and Alembic | P0 |
| Relational database | PostgreSQL | P0 |
| Cache | Redis for transient state and cache | P1 |
| Artifact storage | Filesystem through a replaceable storage abstraction | P0 |
| Object storage | S3-compatible adapter | P1 |
| Runtime | OCI-compatible interface; Docker and Docker Compose initially | P0 |
| Alternative runtimes | Podman and Kubernetes adapters | P2/deferred |
| Initial task and event durability | PostgreSQL-backed task queue and transactional outbox | P0 |
| Distributed messaging | NATS JetStream adapter | P2/deferred |
| Workflow execution | Native durable workflow engine; no mandatory Temporal dependency | P0 |
| External workflow backend | Temporal may be evaluated as an optional future backend | Deferred |
| Analytics | Parquet, DuckDB, Polars | P1 |
| Vector retrieval | pgvector initially | P1 |
| Model integration | Provider adapter architecture | P0 |
| Local model runtimes | Ollama and llama.cpp as candidate integrations; select per deployment requirements | Candidate integrations, not mandated dependencies |
| Identity | Native local identity | P0 |
| External identity | Optional OIDC | P1 |
| Authorization | Native deterministic RBAC/ABAC | P0 |
| External policy engine | OPA adapter | P2/deferred |
| Secrets | Native encrypted secrets interface and local backend | P0 |
| External secrets backend | OpenBao adapter | P2/deferred |
| Observability | OpenTelemetry | P1 |
| Metrics and dashboards | Prometheus and Grafana candidates | Optional integrations |

The architecture should favor a modular monolith initially rather than prematurely creating numerous independently deployed microservices. This table summarizes the current implementation baseline; detailed rationale, alternatives, and validation requirements remain in Document 07.

## 15. Multi-Tenancy and Cloud Architecture

Managed cloud must support multiple isolated customers.

The platform must distinguish:

- Customer.
- Organization.
- User.
- Installation.
- Component subscription.
- Harness instance.
- Model deployment.
- Resource allocation.
- Data namespace.

Customer boundaries must apply to:

- Databases.
- Storage.
- Model deployments.
- Credentials.
- Workflows.
- Harness execution.
- Logs and audit records.
- Marketplace transactions.

The cloud architecture should support increasingly isolated execution environments as customer requirements and risk levels increase.

A customer must never gain access to another customer's resources through shared services.

## 16. Business and Pricing Architecture

The platform will have a free self-hosted edition and a paid managed-cloud service.

### 16.1 Self-hosted

Initial pricing: Free.

Users provide their own:

- Compute.
- Storage.
- Model infrastructure.
- Network infrastructure.
- Maintenance.

The self-hosted edition must support private registries, BYOM, and independent operation.

Individual marketplace components may have separate commercial prices.

### 16.2 Managed cloud

Proposed entry subscription:

**$10/month**

The platform subscription provides managed control-plane access and a defined baseline of platform services.

The subscription must not imply unlimited compute, storage, or inference.

### 16.3 Harness subscriptions

Proposed first-party harness price:

**$5/month per harness.**

Third-party publishers may establish their own component pricing.

### 16.4 Model pricing

Each model may have its own pricing.

Supported commercial models:

- Free model downloads.
- One-time model artifact purchases.
- Model-specific hosted inference rates.
- Dedicated model deployment subscriptions.
- Usage-based inference.
- BYOM without a platform model surcharge.

Hosted inference pricing should disclose input and output costs, applicable caching rates, and other relevant charges.

### 16.5 Additional services

Potential paid services:

- Additional storage.
- Additional execution capacity.
- Dedicated compute.
- Dedicated GPU deployments.
- Premium data sources.
- Managed backups.
- Enterprise governance.
- Managed support.

### 16.6 Marketplace revenue

The platform may collect a commission on paid third-party components.

An illustrative 80/20 revenue split may be considered, subject to payment processing, taxes, refunds, and commercial agreements.

### 16.7 Billing and metering

Usage tracking must be implemented early, even during the free development phase.

Track:

- Platform subscriptions.
- Harness subscriptions.
- Component purchases.
- Model inference.
- GPU time.
- CPU and memory consumption.
- Storage.
- Workflow executions.
- Data transfer.

Provide spending limits, budgets, and per-harness cost attribution.

The platform must never execute unbounded paid workloads without respecting configured spending and resource policies.

## 17. Observability and Operations

The platform must provide:

- Structured logs.
- Metrics.
- Distributed traces.
- Health checks.
- Component status.
- Harness execution history.
- Workflow execution history.
- Resource utilization.
- Model inference metrics.
- Storage utilization.
- Audit events.
- Failure diagnostics.

Users should be able to understand what each harness is doing, which models it is using, what tools it invoked, and what resources it consumed.

Sensitive information must be protected in logs.

## 18. Proposed Monorepo Structure

```text
ai-harness-platform/
├── apps/
│   ├── control-plane/
│   ├── management-ui/
│   ├── marketplace-ui/
│   ├── model-store-ui/
│   ├── publisher-portal/
│   └── platform-cli/
│
├── platform/
│   ├── component-registry/
│   ├── component-manager/
│   ├── dependency-resolver/
│   ├── lifecycle-manager/
│   ├── capability-registry/
│   ├── scheduler/
│   ├── resource-manager/
│   ├── identity/
│   ├── policy/
│   ├── secrets/
│   └── billing/
│
├── marketplace/
│   ├── catalog/
│   ├── artifact-registry/
│   ├── publisher-service/
│   ├── distribution/
│   ├── package-validation/
│   └── trust/
│
├── models/
│   ├── catalog/
│   ├── artifact-registry/
│   ├── runtime-manager/
│   ├── model-gateway/
│   ├── provider-adapters/
│   └── benchmark-service/
│
├── services/
│   ├── mcp-registry/
│   ├── mcp-gateway/
│   ├── data-service/
│   ├── data-access/
│   ├── workflow-engine/
│   ├── event-service/
│   └── observability/
│
├── runtime/
│   ├── container-runtime/
│   ├── docker-adapter/
│   ├── podman-adapter/
│   ├── cluster-adapter/
│   ├── harness-supervisor/
│   └── health-monitor/
│
├── sdk/
│   ├── python/
│   ├── schemas/
│   └── examples/
│
├── components/
│   ├── harnesses/
│   ├── mcp-servers/
│   ├── skills/
│   ├── agents/
│   ├── connectors/
│   ├── workflows/
│   └── evaluators/
│
├── infrastructure/
│   ├── compose/
│   ├── single-node/
│   ├── vps/
│   ├── distributed/
│   ├── storage/
│   ├── databases/
│   ├── monitoring/
│   └── security/
│
├── specifications/
│   ├── platform-architecture/
│   ├── component-package/
│   ├── harness/
│   ├── model/
│   ├── workflow/
│   ├── sdk/
│   ├── marketplace/
│   └── security/
│
├── tests/
│   ├── unit/
│   ├── integration/
│   ├── contract/
│   ├── security/
│   ├── runtime/
│   ├── marketplace/
│   └── end_to_end/
│
├── docs/
├── scripts/
├── pyproject.toml
├── compose.yaml
└── README.md
```

The directory structure is logical and does not require every subsystem to become an independent service.

Third-party components must ultimately be publishable from independent repositories.

## 19. Development Roadmap

### Phase 1 — Platform Foundation

Implement:

- Repository structure.
- FastAPI control plane.
- PostgreSQL metadata.
- Pydantic contracts.
- Docker runtime adapter.
- Basic identity.
- Management API.

Acceptance criteria:

A user can register, start, stop, and monitor a containerized example harness.

### Phase 2 — Universal Component Specification

Implement:

- Component manifest.
- Component package validation.
- Versioning.
- Dependency declarations.
- Capability declarations.
- Permission declarations.
- Compatibility validation.

Acceptance criteria:

A component can be registered and validated without modifying platform source code.

### Phase 3 — Dynamic Component Management

Implement:

- Component registry.
- Installation manager.
- Dependency resolver.
- Lifecycle manager.
- Runtime provisioning.
- Health monitoring.
- Removal and rollback.

Acceptance criteria:

A component can be installed, configured, started, stopped, updated, and removed through the platform.

### Phase 4 — Harness SDK

Implement:

- Python SDK.
- Task contracts.
- Event contracts.
- Model client.
- MCP client.
- Data access client.
- Artifact client.
- Health reporting.

Acceptance criteria:

A separately developed harness can be packaged and installed without modifying the platform.

### Phase 5 — Shared Data Plane

Implement:

- Object storage.
- PostgreSQL catalog.
- Data access gateway.
- Shared and private namespaces.
- Artifact versioning.
- Access control.
- Provenance.

Acceptance criteria:

Multiple harnesses can access authorized shared datasets and artifacts without gaining access to each other's private data.

### Phase 6 — Model Store

Implement:

- Model catalog.
- Model artifact registry.
- Model runtime manager.
- Model gateway.
- BYOM provider adapters.
- Model profiles.
- Model compatibility checks.
- Model usage tracking.

Acceptance criteria:

A model can be registered, installed, deployed, shared across authorized harnesses, and invoked through a common API.

### Phase 7 — MCP and Skills Infrastructure

Implement:

- MCP registry.
- MCP gateway.
- MCP server packaging.
- Tool permission management.
- Skill packaging and installation.
- Capability discovery.

Acceptance criteria:

Harnesses can discover and use authorized tools and skills without direct implementation dependencies.

### Phase 8 — Marketplace

Implement:

- Catalog UI.
- Artifact distribution.
- Publisher registration.
- Package signing.
- Component search.
- Installation from marketplace.
- Version management.
- Private registries.

Acceptance criteria:

A third-party publisher can publish a component and a user can discover and install it.

### Phase 9 — Workflow Platform

Implement:

- Workflow definitions.
- Workflow execution.
- Scheduling.
- Events.
- Branching.
- Parallel execution.
- Retry and timeout handling.
- Human approvals.
- Execution history.
- Durable execution backend interface.

Acceptance criteria:

A workflow can coordinate multiple harnesses, tools, and models, recover from supported failures, and provide an auditable execution history.

### Phase 10 — Security and Governance

Implement:

- Organization identity.
- Fine-grained authorization.
- Secret management.
- Package trust.
- Runtime hardening.
- Audit.
- Resource limits.
- Network policies.

Acceptance criteria:

Sensitive operations require explicit authorization and all relevant component access can be audited.

### Phase 11 — VPS Deployment

Implement:

- Production deployment profile.
- Secure remote access.
- Persistent storage.
- Backup and restore.
- Monitoring.
- Update mechanisms.
- Billing and metering foundation.

Acceptance criteria:

The platform can be installed and operated reliably on a VPS.

### Phase 12 — Managed Cloud and Distributed Execution

Implement:

- Multi-tenancy.
- Subscription management.
- Resource metering.
- Node registration.
- Multi-node scheduling.
- GPU-aware allocation.
- Tenant isolation.
- Managed model hosting.
- Managed component distribution.

Acceptance criteria:

Multiple customers can operate isolated environments, and harnesses can execute across available compute nodes.

## 20. Initial Reference Harness

The first reference implementation should be a Research Harness.

It will validate:

- Component installation.
- Harness lifecycle.
- SDK integration.
- Model invocation.
- MCP access.
- Shared dataset access.
- Private storage.
- Workflow integration.
- Artifact generation.
- Execution monitoring.

The Research Harness should accept research tasks, access approved datasets, invoke authorized models and tools, produce structured reports, and publish completion events.

It should not require financial execution permissions or unrestricted access to external services.

## 21. Foundational Design Decisions

Cross-specification authority, subsystem ownership, and shared architectural contracts are governed by the Platform Architecture Baseline (Document 06). Technical implementation selections are governed by the Technical Architecture Decision Register (Document 07). The canonical backend API contract is governed by the Platform Backend API Specification (Document 10).

The following decisions form the current project baseline:

1. The platform is an extensible AI infrastructure product, not simply an automation application.
2. The platform core and control plane will be developed in-house.
3. The universal component architecture is the primary extensibility mechanism.
4. Harnesses are one component category among several.
5. The Component Marketplace and Model Store are separate product subsystems.
6. Model artifacts are stored in the shared data plane.
7. Model artifacts, deployments, and endpoints are distinct entities.
8. Authorized harnesses can reuse shared models and datasets.
9. Harnesses retain private domain-specific storage.
10. BYOM is a first-class capability.
11. The platform will develop its own workflow automation and orchestration subsystem.
12. n8n will not be a mandatory dependency.
13. Durable workflow backends must be replaceable.
14. Docker is the initial container runtime.
15. Single-machine and distributed deployment are architectural requirements.
16. Self-hosted operation must not require vendor cloud services.
17. Managed cloud is an optional subscription service.
18. First-party harnesses have a proposed $5/month price.
19. Managed cloud has a proposed $10/month entry subscription.
20. Model prices vary by model and deployment arrangement.
21. Third-party publishers may monetize components.
22. Billing and resource metering must be designed into the platform early.
23. The architecture starts as a modular monolith with independently deployable workloads, not an unnecessarily fragmented microservice system.
24. Security, isolation, and auditability are foundational requirements.

## 22. Outstanding Decisions

The following areas require further technical and commercial evaluation before implementation:

- Final component manifest schema.
- Model artifact format and metadata standards.
- Workflow definition language.
- Native workflow engine implementation boundaries.
- Durable workflow backend selection.
- Event broker selection.
- Identity provider selection.
- Secrets management implementation.
- Policy engine selection.
- Object storage implementation.
- Database deployment strategy.
- Marketplace payment processor.
- Third-party publisher verification.
- Commercial licensing model.
- Cloud infrastructure provider.
- Tenant isolation tiers.
- Subscription allowances and resource pricing.
- Model licensing and distribution requirements.

These are intentionally not treated as finalized technology choices.

---

## 23. Definition of Success

The initial product will be considered architecturally successful when a user can:

1. Install the platform on a Linux machine or VPS.
2. Access the management interface.
3. Browse a component marketplace.
4. Install a harness without modifying platform code.
5. Install MCP servers and skills.
6. Register or download a model.
7. Use the model across multiple authorized harnesses.
8. Connect a BYOM provider.
9. Create and execute workflows.
10. Share approved datasets and artifacts.
11. Keep private harness data isolated.
12. Monitor executions and resource consumption.
13. Update and remove components.
14. Operate without mandatory cloud connectivity.

The commercial platform will be considered successful when the same architecture can support:

- Free self-hosted installations.
- Paid managed-cloud subscriptions.
- Per-component subscriptions.
- Model-specific pricing.
- Third-party marketplace transactions.
- Managed inference and compute.
- Distributed execution.

**The ultimate objective is to create an extensible AI infrastructure ecosystem in which users can assemble and operate complete AI-powered systems from independently developed components, without having to build the underlying infrastructure themselves.**


## Security ratification alignment

Security is native and mandatory; optional security integrations augment detection and response through Security-owned interfaces. See Architecture Baseline §29 and Security §30.
