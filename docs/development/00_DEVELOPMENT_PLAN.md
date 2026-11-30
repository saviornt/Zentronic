# Zentronic Development Plan

**Product:** Zentronic — An AI Harness Platform  
**Document ID:** 00 - Development Plan  
**Version:** 0.1.0  
**Status:** Initial development roadmap  
**Parent Specification:** 06 - Architecture Baseline  
**Related Documents:** 00 - Platform Architecture Specification; 07 - Technical Architecture Decision Register; 08 - Platform Foundation Implementation Specification; 09 - Harness Runtime Specification; 10 - Platform Backend API Specification  
**Scope:** Overall development strategy, implementation phases, sequencing, dependencies, delivery governance, and platform-level completion criteria.

---

## 1. Purpose

This document establishes the general development roadmap for Zentronic. It translates the platform architecture and reconciled technical direction into a phased approach for building, validating, and evolving the platform.

It is the top-level development plan. It defines **what major areas will be developed, why they are sequenced in a particular order, how the phases depend on one another, and what outcomes are expected**. It does not attempt to specify every implementation task, source file, API operation, database table, or test case.

Detailed implementation planning belongs in separate phase-specific development documents under `docs/development/`. Those documents must remain consistent with this roadmap and the governing specifications.

The plan is intended to evolve as implementation experience, validated prototypes, and approved architecture decisions provide additional information. Changes to sequencing or scope must not silently alter authoritative platform contracts.

## 2. Development objectives

Development should progressively deliver a platform that:

1. Provides a reliable, maintainable application foundation.
2. Enforces explicit subsystem ownership and stable interfaces.
3. Supports secure identity, authentication, authorization, and audit from the beginning.
4. Provides durable execution and workflow coordination.
5. Supports installable and independently managed universal components.
6. Provides governed storage and data access through the Data Plane.
7. Supports model registration, provider integration, routing, and deployment.
8. Runs harnesses and other executable components in controlled environments.
9. Exposes consistent backend APIs to user-facing applications and authorized integrations.
10. Supports local-first, self-hosted operation initially, while preserving a path to managed, hybrid, and distributed deployments.
11. Remains testable, observable, recoverable, and extensible as capabilities are added.

The objective is not to build every capability at once. Each phase should establish usable, verifiable platform capabilities that become foundations for later work.

## 3. Governing architecture and source documents

Development must follow the repository's specification hierarchy and the authority rules in **06 - Architecture Baseline**.

The primary planning inputs are:

| Document | How it governs development |
|---|---|
| [00 - Platform Architecture Specification](../specs/00%20-%20Platform%20Architecture%20Specification.md) | Product vision, platform capabilities, deployment goals, and overall architectural direction |
| [01 - Universal Component Specification](../specs/01%20-%20Universal%20Component%20Specification.md) | Component identity, manifests, packaging, dependencies, installation, and lifecycle |
| [02 - Data Plane Specification](../specs/02%20-%20Data%20Plane%20Specification.md) | Resource and artifact storage, metadata, namespaces, access, integrity, and lifecycle |
| [03 - Model Specification](../specs/03%20-%20Model%20Specification.md) | Model registration, providers, artifacts, inference, profiles, deployments, and lifecycle |
| [04 - Workflow Specification](../specs/04%20-%20Workflow%20Specification.md) | Workflow definitions, durable execution, tasks, scheduling, recovery, and orchestration |
| [05 - Security Specification](../specs/05%20-%20Security%20Specification.md) | Identity, authentication, authorization, secrets, isolation, trust, and audit |
| [06 - Architecture Baseline](../specs/06%20-%20Architecture%20Baseline.md) | Authoritative cross-platform contracts, subsystem ownership, and conflict resolution |
| [07 - Technical Architecture Decision Register](../specs/07%20-%20Technical%20Architecture%20Decision%20Register.md) | Technical decision status, priorities, dependencies, and required validation |
| [08 - Platform Foundation Implementation Specification](../specs/08%20-%20Platform%20Foundation%20Implementation%20Specification.md) | Repository and application foundation, bootstrap, persistence, migrations, testing, and foundation acceptance |
| [09 - Harness Runtime Specification](../specs/09%20-%20Harness%20Runtime%20Specification.md) | Harness runtime contracts, isolation, lifecycle, supervision, and recovery |
| [10 - Platform Backend API Specification](../specs/10%20-%20Platform%20Backend%20API%20Specification.md) | Frontend API/BFF, domain APIs, internal communication, external integrations, and API governance |

When planning or implementing a capability, developers must consult its owning specification alongside the Architecture Baseline and relevant technical decisions. This roadmap does not replace those documents or redefine their requirements.

The phase order below follows the dependency-oriented implementation sequence in Document 07 and the foundation milestones in Document 08. One sequencing distinction is intentional: Document 08 includes durable task persistence, worker lifecycle, and transactional outbox as part of the initial platform foundation; Phase 2 in this roadmap builds the native Workflow subsystem on those primitives rather than postponing the primitives themselves. The broader capability roadmap in the Platform Architecture Specification remains useful for understanding the product's intended evolution; this document organizes those capabilities into an implementation sequence that accounts for the reconciled architecture and foundational dependencies.

## 4. Development principles

All phases must follow these principles:

- **Architecture before implementation:** Confirm subsystem ownership, contracts, and dependencies before introducing implementation-specific coupling.
- **Modular monolith initially:** Build logical subsystem boundaries within the initial application deployment. Do not introduce microservices without a documented requirement and approved decision.
- **Security from the foundation:** Identity, authorization, secrets handling, tenant boundaries, and audit are foundational concerns, not late-stage additions.
- **Explicit interfaces and dependency injection:** Subsystems must depend on declared contracts and injected services, not hidden global state or private implementation details.
- **Authoritative state ownership:** A subsystem may not take ownership of or directly mutate another subsystem's authoritative state.
- **Durability where required:** Tasks, events, workflows, and other long-running operations must use the persistence and recovery guarantees defined by their specifications.
- **Replaceable infrastructure:** Provider, storage, messaging, and runtime implementations must remain behind platform-level interfaces where specified.
- **Local-first operation:** Initial development and normal self-hosted operation must not depend on a mandatory vendor-hosted service.
- **Testable increments:** Each meaningful change must include appropriate automated tests and verifiable acceptance criteria.
- **Documented decisions:** Material changes to accepted technical directions must be recorded through the Technical Architecture Decision Register or an appropriately linked implementation decision.
- **No premature expansion:** Deferred distributed infrastructure and optional integrations must not become prerequisites for the initial single-node platform.
- **Implemented status must be earned:** A specification, design, or planned milestone is not evidence that functionality exists. Completion requires implementation and validation.

## 5. Overall development phases

The platform will be developed through six major phases. The phases describe the intended order of capability delivery, not a requirement that all work within one phase be completed in a single branch or pull request.

### Phase 1 — Platform Foundation

**Status:** Repository implementation acceptance complete on `f2a31c983c580d4710c9590f1300956ab11b177e`; full CI #1294 passed. Production deployment acceptance remains a separate environment-specific gate tracked under [Phase 1 deployment acceptance in the Milestones Task List](Milestones%20Task%20List.md#phase-1-deployment-acceptance--per-environment).

**Objective:** Establish the runnable, secure, modular application foundation on which all other platform capabilities depend.

Major areas:

- Repository and Python project structure.
- Reproducible dependency and development toolchain.
- Automated quality checks and continuous integration.
- Configuration and application lifecycle.
- Dependency container and subsystem registration.
- PostgreSQL persistence, SQLAlchemy integration, and Alembic migrations.
- Initial API application and versioning foundation.
- Foundational identity, local authentication, authorization, and audit integration.
- Organization and tenant context.
- Initial storage, secrets, and OCI-compatible runtime adapter contracts.
- PostgreSQL-backed durable task persistence, worker lifecycle, leasing, and recovery foundations.
- Transactional outbox and initial event dispatcher.
- Health, readiness, structured logging, and application diagnostics.

**Expected outcome:** A clean development environment can run the application, validate configuration, connect to the database, apply migrations, initialize registered subsystems, authenticate a local user, authorize protected operations, persist foundational records, store/retrieve artifacts and protected secrets through interfaces, submit and execute durable tasks, publish/dispatch outbox events, report health, and shut down cleanly.

**Key dependencies:** P0 decisions and the Platform Foundation Implementation Specification.

### Phase 2 — Durable Execution and Workflow Foundation

**Status:** Entry baseline ratified in `02_Durable_Execution_and_Workflow.md` and `docs/specs/04 - Workflow Specification.md`; implementation begins with the Workflow-owned core and staged task-handler contracts. Cross-subsystem integrations remain gated on the later owning phases.

**Objective:** Build Zentronic's native workflow orchestration subsystem on the durable task, worker, and event infrastructure established in Phase 1.

Major areas:

- Workflow definitions, schema/graph validation, registry, and immutable versions.
- Workflow execution and task execution state, persisted independently of workers.
- Execution coordinator, scheduler, task handlers, and workflow control flow.
- Sequential, parallel, conditional, loop, and subworkflow execution.
- Manual, API, schedule, event, and secured webhook triggers.
- Signals, human approvals, suspension, and cancellation.
- Bounded retries, timeouts, idempotency, failure policies, and compensation.
- Workflow recovery, execution history, and observability.

**Expected outcome:** Native workflow definitions can be validated, versioned, invoked, executed, inspected, and recovered using the durable infrastructure from Phase 1, without requiring an external orchestration engine.

**Key dependencies:** Phase 1 persistence, identity, authorization, task queue, worker lifecycle, outbox, and event foundations.

### Phase 3 — Universal Components and Data Plane

**Objective:** Establish the platform's extensibility and governed resource foundation.

Major areas:

- Universal component identities and manifests.
- Component registry and version management.
- Manifest and package validation.
- Compatibility and dependency resolution.
- Capability and permission declarations.
- Installation, configuration, update, rollback, and removal lifecycle.
- Data Plane resource and artifact identities.
- Artifact metadata and storage abstraction.
- Initial filesystem storage adapter, followed by optional P1 S3-compatible storage and Redis transient cache adapters.
- Namespaces, ownership, and access policies.
- Data Access Gateway.
- Artifact integrity, versioning, provenance, and lifecycle management.
- Initial component provisioning integration with runtime contracts.

**Expected outcome:** Components can be validated, registered, installed, configured, and managed through explicit lifecycle contracts. Authorized platform services can store, discover, and retrieve artifacts through the Data Plane without bypassing resource ownership or access controls.

**Key dependencies:** Phase 1 security, persistence, storage, task, and outbox contracts; Phase 2 workflow integration where component operations are invoked or coordinated by workflows.

**Boundary:** Not every component category is executable. Component lifecycle and category-specific runtime state must remain distinct.

### Phase 4 — Model Infrastructure

**Objective:** Provide a consistent platform service for model registration, discovery, invocation, and deployment management.

Major areas:

- Model identities, metadata, and registry.
- Model artifact references and Data Plane integration.
- Provider adapter contracts and initial provider integrations.
- Model profiles and capability declarations.
- Model Gateway and inference request/response contracts.
- Capability-based routing and applicable fallback behavior.
- Model deployment and endpoint management.
- Locally managed model runtime integration where applicable.
- Model access security and credential handling.
- Inference usage and operational metadata.

**Expected outcome:** Authorized platform workloads can discover eligible models and invoke them through a consistent gateway, independently of provider-specific request formats or deployment implementations.

**Key dependencies:** Phase 1 security and API foundations; Phase 3 component and Data Plane contracts.

### Phase 5 — Harness Runtime and Operational Maturity

**Objective:** Deliver controlled execution of harnesses and executable components, and establish the operational capabilities required to run the platform reliably.

Major areas:

- Harness instance and runtime integration.
- Runtime adapter implementation, initially using the selected Docker direction.
- Runtime provisioning, lifecycle, and supervision.
- Execution identity and authorization enforcement.
- Filesystem, network, and resource isolation.
- Runtime health, logs, metrics, and state reconciliation.
- Runtime restart, recovery, and persistent data behavior.
- Integration with Workflow, Model, Data Plane, and component services.
- Structured logging, metrics, and distributed tracing.
- Operational diagnostics and failure reporting.
- Backup and restore procedures.
- Usage metering and resource accounting.
- External identity integration where approved (including the optional OIDC direction).
- Vector search and analytical processing capabilities where required by the platform scope.
- Additional security and operational validation.
- Harness autonomy and bounded independent operation.

**Expected outcome:** The platform can provision and supervise authorized harness runtimes, enforce isolation and resource constraints, recover runtime state, and provide sufficient operational visibility and recovery procedures for a dependable single-node deployment.

**Key dependencies:** Phases 1–4 and the Harness Runtime Specification. The phase must preserve the ownership boundaries between component installation, harness management, runtime execution, workflow state, and resource allocation.

### Phase 6 — Distributed Architecture and Ecosystem Expansion

**Objective:** Extend the validated single-node platform to support distributed execution and additional infrastructure and ecosystem capabilities.

Major areas:

- Node identity, registration, and health.
- Distributed workload placement and scheduling.
- Cross-node execution and recovery behavior.
- Distributed event messaging through the selected adapter direction.
- Alternative runtime adapters.
- External policy and secrets integrations where approved.
- Artifact availability and replication across execution nodes.
- Deferred distributed storage, caching, and messaging capabilities.
- Additional provider and platform integrations.
- Expanded component ecosystem and marketplace capabilities.
- Managed and hybrid deployment evolution.

**Expected outcome:** Zentronic can expand beyond its initial single-node deployment without weakening the contracts, security boundaries, or local-first behavior established by earlier phases.

**Key dependencies:** A validated and operationally mature single-node platform, approved P2 decisions, and explicit implementation plans for distributed behavior.

## 6. Cross-phase workstreams

Some responsibilities span multiple phases and must be managed continuously rather than treated as isolated features.

### 6.1 Backend API and communication contracts

The Platform Backend API Specification governs frontend-to-backend communication, domain APIs, internal subsystem interfaces, events, and external integrations.

API work should progress alongside the owning subsystem. Domain business rules and authoritative state remain within their owning subsystems. The Frontend API/BFF must not become a competing domain implementation.

Document 10's six API implementation phases are an API-specific workstream sequence, not the same numbering as this master roadmap. API Foundation and Internal API Boundaries align with Phase 1; Frontend API aggregation requires the separate frontend/UI architecture to be approved; Core Domain APIs are delivered as their owning subsystems become available; External Integration APIs are scheduled when approved integrations are ready; and API Operational Maturity progresses with the platform's operational work, especially Phase 5 and Phase 6.

### 6.2 Frontend and user-facing applications

The current specification set defines backend API boundaries but does not constitute a complete frontend/UI architecture and design specification.

Before substantial frontend implementation, create and approve a dedicated frontend specification covering the intended client architecture, interaction patterns, authentication/session behavior, API consumption, accessibility, and UI conventions.

Frontend development may proceed incrementally once its architecture and the relevant backend contracts are sufficiently defined. It must not bypass backend authorization or access platform databases and infrastructure directly.

### 6.3 Security and governance

Security requirements apply to every phase. Authorization must be enforced by platform services and protected execution boundaries, not delegated to prompts, UI visibility, or model output.

Security testing, threat review, permission review, and audit coverage must grow with the capabilities being introduced.

### 6.4 Quality engineering

Automated testing and architecture checks begin in Phase 1 and expand with the platform. Appropriate test layers include unit, integration, architecture, security, failure/recovery, migration, and acceptance tests.

A phase is not complete merely because its code merges. Its acceptance criteria and required validation must pass.

### 6.5 Documentation and technical decision governance

Specifications, development plans, implementation notes, and operational documentation must evolve with the code. Cross-subsystem contract changes must be reconciled across affected documents. Python modules, classes, and callables use the repository's Google-style docstring standard, with Sphinx autodoc and Napoleon providing the generated API reference; see [Python Documentation Standards](PYTHON_DOCUMENTATION.md).

Technical prototypes must be completed where the Technical Architecture Decision Register requires validation. Prototype outcomes and any resulting decision changes must be recorded before dependent implementation treats the choice as final.

### 6.6 Platform and harness orchestration boundary

Platform-level orchestration belongs to the native Workflow subsystem: it owns platform workflow definitions and versions, cross-subsystem execution state, task coordination, triggers, scheduling, approvals, and recovery. Harness-level orchestration belongs within the harness's own execution boundary: a harness may coordinate its internal agents, tools, model calls, and local procedures according to its own implementation and granted capabilities. The platform may invoke and govern a harness through Harness Management and Harness Runtime, but must not take ownership of the harness's internal orchestration state or require every harness operation to be represented as a platform workflow. Both layers remain subject to Security authorization, runtime isolation, resource limits, and audit requirements.

## 7. Phase planning and development documentation

This document is the general roadmap. Detailed planning will be maintained as separate documents in this directory.

The intended document sequence is:

| Document | Intended purpose |
|---|---|
| `00_DEVELOPMENT_PLAN.md` | Overall development strategy, phases, dependencies, and governance |
| `Milestones Task List.md` | Central rolling checklist for tasks, features, milestones, phase acceptance, and evidence; the only progress checkbox register |
| `01_Platform_Foundation.md` | Detailed Phase 1 scope, work breakdown, dependencies, acceptance criteria, and PR sequence |
| `02_Durable_Execution_and_Workflow.md` | Detailed Phase 2 native workflow implementation plan |
| `03_Universal_Components_and_Data_Plane.md` | Detailed Phase 3 implementation plan |
| `04_Model_Infrastructure.md` | Detailed Phase 4 implementation plan |
| `05_Harness_Runtime_and_Operational_Maturity.md` | Detailed Phase 5 implementation plan |
| `06_Distributed_Architecture_and_Ecosystem_Expansion.md` | Detailed Phase 6 implementation plan |

These filenames describe the intended planning structure. A phase-specific document should be created when that phase is ready for detailed planning; the presence of a planned filename in this table does not mean the document already exists.

The [Milestones Task List](Milestones%20Task%20List.md) is the roadmap-level progress register across all phases. GitHub Issues linked from each milestone coordinate implementation discussion, dependencies, blockers, pull requests, and acceptance evidence; they do not duplicate the master checklist. Pull requests carry the actual implementation, review, and CI evidence. GitHub Milestones are not required for this tracking model. Phase plans and specifications define requirements and acceptance criteria; their acceptance criteria are written as requirements, not maintained as competing progress registers. Update the central task list only as merged work is validated, and revise it whenever scope, dependencies, or implementation findings change.

A phase-specific plan should define, at minimum:

- Scope and objectives.
- Governing specifications and decision records.
- Entry criteria and prerequisites.
- Workstreams and implementation sequence.
- Dependencies and integration points.
- Security and operational considerations.
- Testing strategy.
- Acceptance criteria and exit conditions.
- Proposed pull-request breakdown.
- Documentation updates and known risks.

Phase-specific plans may be refined as implementation reveals necessary detail. Material changes to the overall roadmap should be reflected here.

## 8. Delivery and change-management model

Implementation should proceed through small, reviewable pull requests rather than a single long-running implementation branch.

Each pull request should:

1. State its purpose and bounded scope.
2. Reference the governing specifications and relevant development-plan section.
3. Identify affected subsystem ownership and contracts.
4. Describe implementation and architectural impact.
5. Include or update automated tests.
6. Address security, failure handling, and migration implications where applicable.
7. Update relevant documentation.
8. Demonstrate the applicable acceptance criteria.

Changes should be merged only after required checks and reviews pass. Foundational interfaces and shared contracts deserve particular scrutiny because regressions there can affect multiple subsystems.

Development branches should be based on the current `main` branch. Work should not assume that an earlier plan or branch still reflects the current repository state; inspect the current source before each implementation effort.

## 9. Phase entry, exit, and progression

A phase may begin when its scope is sufficiently understood, its governing contracts are available, and its prerequisites are implemented or explicitly scheduled. Phase 2's scope and dependency staging are ratified in the Phase 2 plan and Workflow Specification; its initial implementation is limited to Workflow-owned persistence, validation, execution coordination, and the core handler/graph contracts.

A phase may be considered complete when:

- Its approved scope has been implemented.
- Its acceptance criteria have been demonstrated.
- Required automated tests pass.
- Relevant security and failure cases have been validated.
- Documentation and technical decisions are updated.
- Integration with previously completed phases is verified.
- Outstanding limitations and deferred items are recorded.

A phase may contain multiple increments and pull requests. Work on a later phase may begin in parallel when dependencies permit, but it must not force incomplete or unstable contracts into foundational code.

Phase completion does not imply that every optional, deferred, or future capability mentioned in the related specifications has been implemented.

## 10. Initial release direction

The first major platform release target is a dependable **single-node Zentronic foundation**, not the complete platform ecosystem.

It should demonstrate the foundational capabilities defined in Document 08, including:

- Application startup, configuration, subsystem initialization, and clean shutdown.
- PostgreSQL connectivity and reproducible migrations.
- Local user authentication and protected authorization decisions.
- Security-relevant audit persistence.
- Persistence across application restarts.
- Artifact storage and retrieval through the storage abstraction.
- Protected secret storage and authorized retrieval.
- Durable task submission and execution.
- Event publication and dispatch through the outbox.
- Accurate application and subsystem health reporting.
- Automated unit, integration, architecture, and acceptance validation.

This is a foundation acceptance target. Component marketplace breadth, full model deployment management, the complete harness runtime, distributed execution, and other later capabilities remain subject to their respective phase plans and specifications.

## 11. Risks and sequencing constraints

The following risks must be considered throughout development:

| Risk | Planning constraint |
|---|---|
| Conflicting subsystem ownership | Use Document 06 and the owning subsystem specification to resolve boundaries before implementation |
| Premature infrastructure complexity | Keep the initial deployment modular and single-node; defer P2 distributed adapters |
| Security added too late | Implement foundational identity, authorization, secrets, and audit early and extend enforcement with every subsystem |
| Unreliable asynchronous work | Establish persistence, idempotency, outbox, leasing, and recovery contracts before relying on background execution |
| API/domain coupling | Keep the Frontend API, domain APIs, and internal application-service interfaces distinct |
| Runtime and lifecycle confusion | Preserve the separation between component installation, harness instance governance, runtime observations, and workflow execution |
| Data access leakage | Route protected data and artifact access through the Data Access Gateway and enforce namespace ownership |
| Unvalidated technical choices | Complete required prototypes and record their outcomes before treating conditional decisions as production-ready |
| Documentation drift | Update affected specifications and development plans alongside changes to shared contracts |

## 12. Roadmap maintenance

This plan must be reviewed when:

- The Architecture Baseline changes.
- A technical decision is accepted, superseded, or materially revised.
- A phase dependency changes.
- A prototype invalidates an implementation assumption.
- A new specification introduces a capability or contract that changes the roadmap.
- Implementation experience identifies a material risk or a better sequence.

Roadmap revisions must preserve the purpose of the document: a concise, authoritative overview of how Zentronic development is organized. Detailed requirements and implementation-specific decisions belong in the phase plans, specifications, or linked decision records. The Milestones Task List is intentionally a rolling document, not a fixed baseline: keep it synchronized with the current roadmap and phase plans, and update it as tasks, dependencies, priorities, and acceptance evidence evolve.

---

## 13. Governing rule

**Build and validate the platform foundation before expanding the platform ecosystem.**

Every capability must be implemented within its owning subsystem, through explicit contracts, with security and operational requirements treated as platform-wide responsibilities. The initial single-node platform must become reliable before distributed architecture and optional infrastructure are introduced.
