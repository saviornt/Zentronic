# Zentronic Milestones Task List

**Purpose:** Central rolling checklist for development tasks, features, milestones, and phase acceptance across Zentronic.
**Governing roadmap:** [00 — Development Plan](00_DEVELOPMENT_PLAN.md)
**Phase plans:** [Phase 1](01_Platform_Foundation.md) · [Phase 2](02_Durable_Execution_and_Workflow.md) · [Phase 3](03_Universal_Components_and_Data_Plane.md) · [Phase 4](04_Model_Infrastructure.md) · [Phase 5](05_Harness_Runtime_and_Operational_Maturity.md) · [Phase 6](06_Distributed_Architecture_and_Ecosystem_Expansion.md)
**Status:** Rolling document — maintained throughout development; not a frozen or exhaustive specification.
**GitHub tracking:** [Open milestone and phase issues](https://github.com/saviornt/Zentronic/issues?q=is%3Aissue+is%3Aopen) coordinate work; this document remains the roadmap-level progress register.
**Checkpoint plan:** [Development Checkpoints](DEVELOPMENT_CHECKPOINTS.md) defines active checkpoint scope and sequence; this list remains the canonical acceptance register.
**Persistent development state:** [Autonomous Development Journal (#123)](https://github.com/saviornt/Zentronic/issues/123) records execution state, session handoffs, and checkpoint evidence, not roadmap acceptance.

---

## 1. How to use this list

This document is the **single progress-tracking checklist** for Zentronic's development roadmap. It consolidates actionable work and completion tracking across phases. The phase plans and specifications remain authoritative for requirements, architecture, detailed behavior, and acceptance criteria; this document records progress and links implementation evidence.

- Check the repository's current state, relevant specifications, phase plans, open pull requests, and CI before selecting or changing work.
- Work through dependencies in order. A task may be split into smaller independently reviewable features or pull requests when appropriate.
- Update this list as scope, dependencies, implementation findings, or architecture decisions change. Add, refine, split, reorder, defer, or remove tasks when justified, and record why material changes were made.
- A checkbox means the work has been **implemented, merged into the intended target branch, and validated against its acceptance criteria**. A passing PR CI on an unmerged branch is progress, not completion.
- Do not check off a feature merely because a design, schema, interface, placeholder, or PR exists. Required behavior, negative cases, security controls, failure/recovery behavior, documentation, and applicable automated tests must be verified.
- A milestone may be checked only when all applicable child tasks are complete and its exit criteria are demonstrated. A phase may be checked only after its full acceptance gate and integration review pass.
- Keep deployment/environment-specific readiness separate from repository implementation completion. Record evidence for each target environment; do not infer production readiness from repository CI.
- When a task is deferred, superseded, or removed, retain a short rationale and reference the approving specification/decision or replacement task. Do not silently erase requirements.
- Record useful evidence beside completed milestones: PRs, merge commits, CI runs, acceptance reports, runbooks, and relevant specification/decision references. Prefer links over copying long evidence narratives into this checklist.
- Re-check live GitHub status before relying on PR numbers, branch names, CI run numbers, or completion claims in this rolling document.

### Completion convention

- `[ ]` Not yet accepted.
- `[x]` Accepted and verified against the criteria above.
- **In progress** may be noted beside an unchecked item with its active PR/branch; it does not change checkbox semantics.
- **Deferred / conditional** work remains unchecked and must state its dependency or reason. If it is intentionally outside a phase's approved scope, identify the owning later phase.

This list does not replace GitHub issues, pull requests, formal GitHub milestones, specifications, or architecture decision records. The permanently open development journal (#123) complements this list; its entries never change checkbox semantics. GitHub PRs remain the reviewable delivery mechanism; this document is the consolidated roadmap-level progress view.

---

## 2. Cross-phase governance and engineering

These responsibilities apply continuously and must be completed for each affected feature or phase.

- [ ] Read the latest relevant journal entries in [#123](https://github.com/saviornt/Zentronic/issues/123), reconcile with live GitHub state, and resume the next eligible task.
- [ ] Inspect current `main`, relevant specifications, phase plans, existing implementations, dependencies, open PRs, and CI before implementation.
- [ ] Append meaningful progress, actual validation, blockers, checkpoint reports, and actionable handoffs to #123 during execution; preserve history, redact sensitive data, and coordinate overlapping workstreams. Journal entries do not authorize changes or establish acceptance.
- [ ] Confirm subsystem ownership and preserve the platform-level versus harness-level orchestration boundary.
- [ ] Define explicit interfaces, authorization context, data ownership, lifecycle, failure behavior, and compatibility impact before adding cross-subsystem behavior.
- [ ] Use focused branches and pull requests; never commit directly to `main`.
- [ ] Include tests, migration impact, security review, operational considerations, and documentation updates in each relevant PR.
- [ ] Run formatting verification, lint, strict typing, unit/integration/architecture tests, migration checks, security scans, and build checks as applicable.
- [ ] Review complete diffs for regressions, unrelated changes, secrets, and undocumented scope changes.
- [ ] Verify required CI and review status before requesting merge; do not merge without explicit authorization.
- [ ] Revalidate dependent stacked PRs after prerequisite merges and confirm their intended target/base.
- [ ] Re-audit completed phases against original acceptance criteria; passing CI alone is insufficient.
- [ ] Keep README, architecture baseline, subsystem specifications, API contracts, TADR, phase plans, and operational documentation consistent.
- [ ] Maintain a record of deferred work, discovered gaps, risks, and follow-up actions.
- [ ] Review this rolling task list after each meaningful implementation increment and update task status/evidence.
- [x] Standardize Google-style Python docstrings across application code and active PRs; configure Ruff enforcement and Sphinx/Napoleon API documentation (tracking: [#85](https://github.com/saviornt/Zentronic/issues/85)).
- [x] Correct stale repository status and document the verified source, test, and documentation build workflows (tracking: [#85](https://github.com/saviornt/Zentronic/issues/85)).

**Checkpoint A acceptance evidence:** #55 and #85 are closed. Reference deployment acceptance is recorded in [the reference deployment evidence](../operations/REFERENCE_DEPLOYMENT_ACCEPTANCE.md), including [merged main CI](https://github.com/saviornt/Zentronic/actions/runs/46538329257). The documentation stack #139–#146 is incorporated into `main` at `2cf82d41f9eac353e793de2a9742526e8b41e9f4` ([CI](https://github.com/saviornt/Zentronic/actions/runs/46560466709)). Consolidated [#152](https://github.com/saviornt/Zentronic/pull/152) merged into `phase-2/workflow-foundation` at `a65a8adfd7a55a40750861e3291ac69b8f4056ea` ([post-merge CI](https://github.com/saviornt/Zentronic/actions/runs/46563868549)). Target-environment acceptance remains #105. Next security increment: #115 before dependent #114 implementation; neither Phase 2 acceptance nor security completion is implied.

---

## 3. Phase 1 — Platform Foundation

**Status: Repository implementation accepted.**

**Objective:** Establish the runnable, secure, modular platform foundation, including identity, persistence, shared infrastructure contracts, durable task delivery, and event/outbox primitives.

**Acceptance baseline:** Phase 1 repository implementation acceptance was ratified after the final remediation PRs and consolidated audit. PRs [#34](https://github.com/saviornt/Zentronic/pull/34), [#35](https://github.com/saviornt/Zentronic/pull/35), and [#36](https://github.com/saviornt/Zentronic/pull/36) are merged. The final audit recorded full `main` CI #1294 as passing. This records repository implementation acceptance, **not** production deployment sign-off.

### Milestone 1.1 — Repository, toolchain, and CI

- [x] Establish Python 3.14+ package structure and reproducible dependency management.
- [x] Commit and validate the dependency lockfile.
- [x] Configure Ruff formatting/lint, strict typing, pytest, and test conventions.
- [x] Establish CI for build/compile, tests, migrations, security analysis, dependency review, and secret detection.
- [x] Establish development setup documentation and safe configuration examples.

### Milestone 1.2 — Application bootstrap and subsystem lifecycle

- [x] Implement application factory and explicit startup/shutdown lifecycle.
- [x] Implement typed layered configuration and validation.
- [x] Implement dependency container and subsystem registration contracts.
- [x] Validate subsystem dependency ordering and reject missing/cyclic/duplicate registrations.
- [x] Handle partial initialization rollback and reverse-order cleanup.
- [x] Implement health/readiness and request/correlation context.

### Milestone 1.3 — Database and migrations

- [x] Establish PostgreSQL and SQLAlchemy asynchronous engine/session infrastructure.
- [x] Establish scoped session and transaction ownership conventions.
- [x] Establish Alembic migrations and data-preserving migration validation.
- [x] Validate migration failure rollback and safe retry behavior.
- [x] Validate PostgreSQL backup and restore in CI.

### Milestone 1.4 — Identity, authorization, and audit

- [x] Implement local human identity and authentication without mandatory external identity services.
- [x] Implement secure password hashing, opaque sessions, expiry, rotation, revocation, and CSRF protections.
- [x] Implement TOTP MFA, replay prevention, recovery codes, and privileged-account enforcement.
- [x] Implement shared authentication throttling and abuse protections.
- [x] Implement distinct service principals and scoped, short-lived service credentials/JWT verification.
- [x] Implement organization-scoped RBAC/ABAC authorization and deny-by-default enforcement.
- [x] Enforce authorization at application-service boundaries and verify tenant/resource isolation.
- [x] Implement persistent, tamper-evident audit records and signed offline export/verification.

### Milestone 1.5 — Shared infrastructure contracts and protected data

- [x] Establish replaceable storage, secret-encryption, task-queue, event, and runtime contracts.
- [x] Implement filesystem artifact storage with bounded/atomic operations and versioning.
- [x] Implement encrypted local secret storage, key identifiers, rotation/recovery helpers, and access auditing.
- [x] Establish OCI-compatible runtime contracts without coupling domain services to Docker-specific behavior.
- [x] Verify adapter substitution and enforce subsystem ownership boundaries.

### Milestone 1.6 — Durable task, worker, and event foundations

- [x] Implement PostgreSQL-backed task persistence, idempotency, task attempts, and initiator/delegation metadata.
- [x] Implement worker identity, lifecycle, claim/lease, heartbeat, stale-worker fencing, and bounded shutdown.
- [x] Implement retry, cancellation, expired-lease recovery, and process-loss recovery.
- [x] Verify concurrent workers cannot claim/execute the same task attempt concurrently.
- [x] Preserve the boundary that platform workers do not execute harness-internal work.
- [x] Implement transactional outbox and leased event dispatcher.
- [x] Implement at-least-once delivery, retry, inbox deduplication, stale-lease recovery, and retention behavior.

### Milestone 1.7 — API, operations, observability, and acceptance

**GitHub issue:** [#55](https://github.com/saviornt/Zentronic/issues/55) covers repository implementation and reproducible reference deployment acceptance. Close it only after that scope is implemented, merged, and validated. Record evidence in the [reference deployment record](../operations/REFERENCE_DEPLOYMENT_ACCEPTANCE.md).

- [x] Establish versioned REST API foundations, typed contracts, standard errors, and OpenAPI.
- [x] Establish structured logging, sensitive-field redaction, metrics, and optional tracing hooks.
- [x] Establish Docker Compose development infrastructure and operational entrypoints.
- [x] Document PostgreSQL backup/restore and secrets key-management procedures.
- [x] Validate application health/readiness, startup failure handling, and clean shutdown.
- [x] Validate JWT negative cases, algorithm/issuer/audience/type/expiry checks, and key rotation.
- [x] Validate architecture rules for subsystem dependency direction, table ownership, and platform/harness separation.
- [x] Complete final post-merge audit and verify full required CI on `main`.

### Phase 1 repository acceptance

- [x] Reproducible installation and engineering quality gates.
- [x] Configuration, application lifecycle, subsystem initialization, and clean shutdown.
- [x] PostgreSQL persistence, reviewed migrations, and data preservation.
- [x] Local authentication, MFA, service identity, and secure session/token behavior.
- [x] Authorization, tenant isolation, and security audit persistence.
- [x] Artifact and protected-secret storage through explicit interfaces.
- [x] Durable task submission, execution, lease recovery, and duplicate-safe behavior.
- [x] Transactional outbox publication and event dispatch.
- [x] Accurate health/readiness and observability foundations.
- [x] Automated unit, integration, architecture, migration, security, and acceptance validation.
- [x] Final acceptance remediation and post-merge audit.

**Evidence:** PRs #34–#36; final audit and CI #1294 recorded in the Phase 1 closeout work. Detailed domain requirements remain in [Phase 1 plan](01_Platform_Foundation.md), [Foundation specification](../specs/08%20-%20Platform%20Foundation%20Implementation%20Specification.md), [Architecture Baseline](../specs/06%20-%20Architecture%20Baseline.md), and [Security specification](../specs/05%20-%20Security%20Specification.md).

### Phase 1 deployment acceptance — per environment

**GitHub issue:** [#105](https://github.com/saviornt/Zentronic/issues/105) covers target-environment configuration, deployment validation, security controls, recovery evidence, and operational approval. Leave these items open until actual evidence is available. This issue does not block Phase 2 or later development unless a specific technical or security dependency requires it. Use the [deployment acceptance procedures](../operations/PHASE_1_DEPLOYMENT_ACCEPTANCE.md) for detailed checks and evidence requirements.

- [ ] Define approved RPO/RTO, backup frequency, retention, encryption, and off-host storage.
- [ ] Restrict backup/restore access and perform a full-environment restore drill, including database, artifacts, and encryption keys.
- [ ] Record measured recovery time, restored migration revision, and data-integrity results.
- [ ] Configure signed audit exports, independently administered off-host replication, immutable retention where required, and periodic offline verification.
- [ ] Establish signing-key generation, custody, access, backup, rotation, revocation, and legal-hold procedures.
- [ ] Configure production secret/key storage and prove historical-key and MFA-secret recovery without exposing plaintext.
- [ ] Configure SMTP/password-reset delivery and selected event transport/broker.
- [ ] Verify delivery acknowledgements, retry, duplicate handling, terminal-failure inspection, retention, and alerting.
- [ ] Align ingress/proxy upload limits with application limits and verify rejected uploads leave no orphaned data.
- [ ] Configure worker supervision, restart/backoff, concurrency, pool sizing, lease/heartbeat timing, and failure alerts.
- [ ] Verify process termination, replacement-worker recovery, stale-worker fencing, and duplicate behavior in the deployment topology.
- [ ] Configure authenticated OTLP/Prometheus collection, dashboards, and alerts.
- [ ] Verify deployed telemetry and logs do not expose credentials, reset tokens, secret values, or sensitive payloads.

**Environment evidence record:** For each deployment, record environment/version, date/operator, configuration references (never secret values), test/change reference, expected/observed result, measured RPO/RTO, and follow-up actions.

---

## 4. Phase 2 — Durable Execution and Workflow Foundation

**Objective:** Deliver Zentronic's native durable Workflow subsystem on Phase 1's task, worker, persistence, and outbox foundations.

**Entry dependencies:** Phase 1 repository implementation acceptance; PostgreSQL/session and migration contracts; identity, authorization, audit, durable task/worker/lease, outbox/event, API, and observability foundations. The Phase 2 Workflow specification and implementation plan define the staged scope. Production integrations must wait for the owning subsystem contracts.

**Current progress note:** Consolidated PR #152 merged into `phase-2/workflow-foundation` and post-merge CI passed. Preserve that integration baseline while completing the approved #115 and #114 security increments before resuming Phase 2 checkpoint acceptance. Phase 2 milestone checkboxes remain subject to their own acceptance audits.

### Milestone 2.1 — Workflow domain model, schema, and registry

**GitHub issue:** [#56](https://github.com/saviornt/Zentronic/issues/56)

- [ ] Define canonical workflow/task schemas and versioned JSON/Pydantic contracts.
- [ ] Validate task definitions, input/output contracts, graph structure, dependencies, and cycle detection.
- [ ] Validate permissions and referenced component/capability declarations without granting permissions implicitly.
- [ ] Publish immutable workflow versions and preserve exact version references.
- [ ] Reject unsupported task types when no real registered handler/owning contract exists.
- [ ] Implement authorized workflow definition create/read/update/publish/list operations and version history.

### Milestone 2.2 — Workflow-owned execution persistence and coordinator

**GitHub issue:** [#57](https://github.com/saviornt/Zentronic/issues/57)

- [ ] Persist workflow execution, task execution, attempt, transition, and execution-history records in Workflow-owned persistence.
- [ ] Implement explicit execution/task state machines and validated transitions.
- [ ] Track desired versus observed state for asynchronous controls.
- [ ] Enforce concurrency-safe transitions, tenant isolation, and coordinator ownership.
- [ ] Bind each execution to an immutable workflow version and initiating principal.
- [ ] Ensure queue records remain delivery infrastructure, not authoritative workflow state.

### Milestone 2.3 — Handler contracts and core execution

**GitHub issue:** [#58](https://github.com/saviornt/Zentronic/issues/58)

- [ ] Define typed task-handler registration, construction, context, input/output, and error contracts.
- [ ] Implement deterministic condition evaluation with a restricted expression language.
- [ ] Implement bounded deterministic transform tasks without arbitrary Python or shell execution.
- [ ] Implement sequential dependency scheduling and readiness evaluation.
- [ ] Implement parallel branches with configured concurrency limits.
- [ ] Implement bounded loops with explicit iteration/resource limits.
- [ ] Implement subworkflow invocation pinned to immutable versions.
- [ ] Validate task input/output schemas and persist outcomes before advancing workflow state.

### Milestone 2.4 — Durable scheduler and platform worker integration

**GitHub issue:** [#59](https://github.com/saviornt/Zentronic/issues/59)

- [ ] Schedule eligible Workflow tasks through the Phase 1 durable queue.
- [ ] Preserve worker identity, task execution identity, lease expiry/renewal, and stale-claim fencing.
- [ ] Persist claims and outcomes with correct transaction boundaries.
- [ ] Treat duplicate queue delivery as expected and safely idempotent.
- [ ] Recover expired leases and interrupted tasks without losing logical execution state.
- [ ] Distinguish infrastructure cancellation/lease loss from explicit Workflow cancellation.
- [ ] Keep API, coordinator, scheduler, and worker roles independently configurable.
- [ ] Verify Workflow handlers cannot mutate definitions or bypass coordinator transitions.

### Milestone 2.5 — Retry, timeout, idempotency, and failure policies

**GitHub issue:** [#60](https://github.com/saviornt/Zentronic/issues/60)

- [ ] Define bounded retry policies, retryable error categories, backoff, jitter, maximum delay, and deadlines.
- [ ] Preserve stable logical operation identity across retries.
- [ ] Distinguish task delivery retries, task attempts, and intentional new workflow executions.
- [ ] Implement timeout semantics and reconcile ambiguous external operation outcomes.
- [ ] Implement stop/continue/retry/compensate/manual-intervention failure policies where supported.
- [ ] Record compensation actions/outcomes without claiming compensation is guaranteed rollback.
- [ ] Prevent duplicate triggers or delivery from duplicating logical side effects where idempotency is possible.

### Milestone 2.6 — Triggers, signals, approvals, and long-running workflows

**GitHub issue:** [#61](https://github.com/saviornt/Zentronic/issues/61)

- [ ] Implement authorized manual and API invocation.
- [ ] Implement schedule triggers with durable scheduling and deduplication.
- [ ] Implement platform event triggers through the event/outbox contract.
- [ ] Implement authenticated webhook triggers with signature verification, replay protection, rate limits, and request validation.
- [ ] Persist wait/suspension state and release worker capacity while awaiting input.
- [ ] Implement authorized signals and resume only the matching waiting execution.
- [ ] Implement human approvals, authorization, expiry, audit, and decision history.
- [ ] Implement cancellation/suspension with accurate desired/observed state and safe concurrent transitions.

### Milestone 2.7 — Execution identity, security, and observability

**GitHub issue:** [#62](https://github.com/saviornt/Zentronic/issues/62)

- [ ] Establish distinct Workflow execution identity and bounded delegated authority.
- [ ] Record initiating principal, workflow owner/version, execution/task IDs, and effective authorization context.
- [ ] Re-check target authorization at invocation and honor permission revocation.
- [ ] Resolve secrets through Security; never place plaintext secrets in definitions or ordinary execution state.
- [ ] Redact sensitive values from logs, traces, errors, and execution history.
- [ ] Provide inspectable execution/task history, metrics, traces, and correlation IDs.
- [ ] Implement workflow definition/version/execution/task/trigger/approval/signal API contracts through Document 10.

### Milestone 2.8 — Recovery, integration, and phase acceptance

**GitHub issue:** [#63](https://github.com/saviornt/Zentronic/issues/63)

- [ ] Validate API/coordinator/scheduler/worker restart recovery.
- [ ] Validate database/queue interruption, lease expiry, stale worker, and ambiguous side-effect scenarios.
- [ ] Validate concurrent workers, parallel branches, cancellation races, duplicate triggers, and transition conflicts.
- [ ] Validate authorization, delegated scopes, tenant isolation, revocation, and secret redaction.
- [ ] Validate native workflow operation without a mandatory external workflow engine.
- [ ] Integrate Component, Data Plane, Model, Harness Runtime, MCP, and Connector only through their published owning contracts.
- [ ] Emit and verify explicit terminal `execution.failed` / `execution.cancelled` events alongside task-attempt outcomes ([Issue #90](https://github.com/saviornt/Zentronic/issues/90)).
- [ ] Complete end-to-end acceptance, architecture review, security review, documentation, and handoff to Phase 3.

**Phase 2 exit gate:** A native Workflow can be defined, validated, immutably published, invoked, executed, inspected, suspended, cancelled, and recovered with durable state and verifiable authorization. Every acceptance criterion in [Phase 2 plan](02_Durable_Execution_and_Workflow.md) and [Workflow specification](../specs/04%20-%20Workflow%20Specification.md) must be demonstrated.

---

## 5. Phase 3 — Universal Components and Data Plane

**Objective:** Deliver the universal component system and governed Data Plane as separate owning subsystems integrated through explicit contracts.

### Milestone 3.1 — Component identity, manifest, and package contracts

**GitHub issue:** [#64](https://github.com/saviornt/Zentronic/issues/64)

- [ ] Define stable publisher-scoped component IDs and separate package/instance identities.
- [ ] Define common manifest envelope and category-specific schema extensions.
- [ ] Implement versioned manifest models and publish canonical JSON Schema.
- [ ] Validate package layout, metadata, dependencies, configuration, compatibility, licensing, and artifact references.
- [ ] Preserve category-specific lifecycle behavior; do not require every component to be executable.

### Milestone 3.2 — Registry, publisher, and dependency resolution

**GitHub issue:** [#65](https://github.com/saviornt/Zentronic/issues/65)

- [ ] Implement authoritative component registry and version metadata.
- [ ] Distinguish marketplace availability, registered, installed, and runtime-observed states.
- [ ] Support public/private registry sources and publisher verification.
- [ ] Implement package submission, scanning/signature/provenance validation, version publication, and release metadata.
- [ ] Resolve version constraints, dependencies, services, capabilities, and compatibility.
- [ ] Detect missing, conflicting, circular, and incompatible dependencies.
- [ ] Produce inspectable installation plans without silently activating or replacing components.

### Milestone 3.3 — Trust, permissions, and component lifecycle

**GitHub issue:** [#66](https://github.com/saviornt/Zentronic/issues/66)

- [ ] Separate capability declarations from authorization grants.
- [ ] Present required/optional/elevated/network/data/secret/admin permissions before activation.
- [ ] Integrate consent, grant/revoke, and renewed consent for privilege expansion.
- [ ] Validate package trust, publisher identity, integrity, and provenance before installation.
- [ ] Implement staged installation and failure cleanup/compensation.
- [ ] Implement configuration validation and versioning.
- [ ] Implement update, rollback, suspension, archive, and removal behavior.
- [ ] Preserve component data and avoid deleting unrelated resources.
- [ ] Keep universal component lifecycle separate from Harness Management and Harness Runtime lifecycle.

### Milestone 3.4 — Data Plane catalog, identity, and storage

**GitHub issue:** [#67](https://github.com/saviornt/Zentronic/issues/67)

- [ ] Define resource/artifact identities separately from backend storage keys.
- [ ] Implement PostgreSQL metadata catalog and owner/namespace/version/digest/provenance/retention metadata.
- [ ] Support platform, organization, user, project, harness, component-instance, public, and private-registry namespaces as specified.
- [ ] Integrate filesystem artifact storage through the Phase 1 replaceable storage contract.
- [ ] Keep large binary payloads outside PostgreSQL.
- [ ] Implement immutable artifact versions and digest verification.
- [ ] Implement staged upload, promotion, quarantine, validation, and revocation.

### Milestone 3.5 — Data Access Gateway and governance

**GitHub issue:** [#68](https://github.com/saviornt/Zentronic/issues/68)

- [ ] Implement authenticated, authorized resource/artifact access through the Data Access Gateway.
- [ ] Enforce namespace isolation, ownership, grants, quotas, and audit.
- [ ] Implement scoped signed upload/download references with resource/version/operation/expiry constraints.
- [ ] Prevent arbitrary storage credentials, backend paths, or cross-tenant visibility from reaching components.
- [ ] Implement resource sharing, deletion/restore, retention, and policy-aware garbage collection.
- [ ] Preserve private harness/component data isolation.

### Milestone 3.6 — Datasets, provenance, reconciliation, and integration

**GitHub issue:** [#69](https://github.com/saviornt/Zentronic/issues/69)

- [ ] Implement dataset registration and immutable snapshots.
- [ ] Persist provenance, lineage, and artifact/resource references.
- [ ] Implement interrupted-upload recovery, orphan reconciliation, and metadata/object mismatch handling.
- [ ] Publish lifecycle/access events through the platform event contract.
- [ ] Implement component-to-runtime handoff contracts without taking runtime ownership.
- [ ] Integrate Workflow and Model through stable published contracts.
- [ ] Validate optional S3-compatible storage and Redis transient cache adapters without making them authoritative.
- [ ] Complete security, failure, migration, API, and end-to-end acceptance.

---

## 6. Phase 4 — Model Infrastructure

**Objective:** Provide platform-level model registration, discovery, authorized inference, routing, and deployment management while keeping model artifacts in the Data Plane.

### Milestone 4.1 — Model identity, metadata, and registry

**GitHub issue:** [#70](https://github.com/saviornt/Zentronic/issues/70)

- [ ] Define model identities, metadata, ownership, versions, capabilities, and lifecycle states.
- [ ] Implement model registry and authorized discovery.
- [ ] Reference immutable Data Plane artifacts; do not duplicate artifact storage ownership.
- [ ] Distinguish model artifact lifecycle from model runtime/deployment lifecycle.

### Milestone 4.2 — Provider adapters and Model Gateway

**GitHub issue:** [#71](https://github.com/saviornt/Zentronic/issues/71)

- [ ] Define provider-neutral model adapter contracts.
- [ ] Implement and validate initial provider integrations selected by approved scope.
- [ ] Implement Model Gateway request/response contracts and provider error normalization.
- [ ] Handle provider credentials through Security-managed secrets.
- [ ] Enforce model access authorization, tenant boundaries, quotas, and safe request handling.

### Milestone 4.3 — Profiles, routing, and inference operations

**GitHub issue:** [#72](https://github.com/saviornt/Zentronic/issues/72)

- [ ] Define model profiles and capability declarations.
- [ ] Implement capability-based model selection and routing.
- [ ] Implement bounded fallback behavior consistent with policy and user intent.
- [ ] Record inference metadata, usage, latency, errors, and operational events.
- [ ] Integrate Workflow invocation through published Model contracts.
- [ ] Validate provider outages, timeouts, retries, and ambiguous inference outcomes.

### Milestone 4.4 — Model deployment and acceptance

**GitHub issue:** [#73](https://github.com/saviornt/Zentronic/issues/73)

- [ ] Implement model deployment/endpoint lifecycle where locally managed models are in scope.
- [ ] Integrate local model runtimes through replaceable runtime contracts.
- [ ] Enforce resource, secret, network, and execution isolation.
- [ ] Validate API contracts, security, provider substitution, observability, and usage attribution.
- [ ] Complete Model phase acceptance and document unsupported/deferred providers and deployment modes.

---

## 7. Phase 5 — Harness Runtime and Operational Maturity

**Objective:** Deliver secure, supervised execution of harnesses and executable components and mature single-node operations.

### Milestone 5.1 — Harness identity, management, and invocation contract

**GitHub issue:** [#74](https://github.com/saviornt/Zentronic/issues/74)

- [ ] Define harness identity, instance metadata, lifecycle, and execution identity separately from users, components, and runtime containers.
- [ ] Implement Harness Management interfaces and authorized invocation contracts.
- [ ] Define explicit bounded delegation; never inherit unrestricted user/admin privileges.
- [ ] Preserve harness autonomy and its ownership of internal agents, tools, memory, and execution loop.

### Milestone 5.2 — Runtime adapters and provisioning

**GitHub issue:** [#75](https://github.com/saviornt/Zentronic/issues/75)

- [ ] Implement the initial Docker runtime adapter behind the OCI-compatible contract.
- [ ] Implement runtime provisioning, configuration, start/stop, health, and cleanup.
- [ ] Keep Docker-specific objects and behavior inside the adapter.
- [ ] Integrate component installation handoff without merging component and runtime lifecycles.

### Milestone 5.3 — Isolation, resource governance, and supervision

**GitHub issue:** [#76](https://github.com/saviornt/Zentronic/issues/76)

- [ ] Enforce filesystem, network, process, and resource isolation.
- [ ] Apply CPU, memory, GPU, storage, and concurrency constraints through Resource Management.
- [ ] Implement runtime supervision, restart policy, health checks, and desired/observed reconciliation.
- [ ] Implement safe shutdown, termination, replacement, and failure recovery.
- [ ] Enforce secrets, identity, authorization, and audit boundaries inside runtime execution.

### Milestone 5.4 — Persistence, observability, and operations

**GitHub issue:** [#77](https://github.com/saviornt/Zentronic/issues/77)

- [ ] Integrate persistent harness data through Data Plane resources and authorized access.
- [ ] Implement runtime logs, metrics, traces, diagnostics, and execution correlation.
- [ ] Implement backup/restore coordination across database and artifact data.
- [ ] Implement operational runbooks, incident handling, and recovery procedures.
- [ ] Validate resource accounting, usage metering, and operational alerts.
- [ ] Validate optional OIDC and other P1 integrations only where approved.
- [ ] Validate P1 vector search/analytical capabilities where included, preserving Data Plane ownership.

### Milestone 5.5 — Harness autonomy and phase acceptance

**GitHub issue:** [#78](https://github.com/saviornt/Zentronic/issues/78)

- [ ] Demonstrate supported harness operations independently of the platform Workflow engine.
- [ ] Demonstrate platform invocation of a harness through its declared contract.
- [ ] Verify platform workers never execute harness-internal orchestration.
- [ ] Validate runtime isolation, revocation, restart, data persistence, recovery, and observability.
- [ ] Complete security and single-node operational acceptance.

---

## 8. Phase 6 — Distributed Architecture and Ecosystem Expansion

**Objective:** Extend the validated single-node platform to distributed nodes and optional infrastructure without weakening local-first operation or subsystem ownership.

### Milestone 6.1 — Node identity and membership

**GitHub issue:** [#79](https://github.com/saviornt/Zentronic/issues/79)

- [ ] Define node identity distinct from user, organization, component, harness, and runtime identities.
- [ ] Implement secure node enrollment, registration, authenticated membership, and capability reporting.
- [ ] Implement node health, lifecycle, trust, credential rotation, suspension, revocation, and decommissioning.
- [ ] Secure node-to-node/service communication, including mutual authentication where required.

### Milestone 6.2 — Node manager and distributed scheduler

**GitHub issue:** [#80](https://github.com/saviornt/Zentronic/issues/80)

- [ ] Implement node manager, registry, and desired/observed reconciliation.
- [ ] Define workload eligibility, placement constraints, and capability matching.
- [ ] Integrate Resource Management for capacity, reservations, priorities, and allocation.
- [ ] Support CPU/memory/GPU/runtime/storage/security/affinity constraints.
- [ ] Make scheduling decisions observable and explainable.

### Milestone 6.3 — Cross-node execution and recovery

**GitHub issue:** [#81](https://github.com/saviornt/Zentronic/issues/81)

- [ ] Implement cross-node task/harness/model execution coordination through owning contracts.
- [ ] Preserve authoritative task/workflow state independently of message transport.
- [ ] Implement leases, fencing, idempotency, and stale-result rejection.
- [ ] Define and test node-loss, partition, restart, reconnect, and rescheduling behavior.
- [ ] Reconcile ambiguous external side effects rather than blindly replaying them.

### Milestone 6.4 — Distributed messaging and Data Plane

**GitHub issue:** [#82](https://github.com/saviornt/Zentronic/issues/82)

- [ ] Prototype and validate NATS JetStream (TADR-009) before production adoption.
- [ ] Implement event transport behind the existing event contract; retain transactional outbox as publish intent.
- [ ] Define ordering scope, durable subscriptions, retention, redelivery, idempotency, and poison-event handling.
- [ ] Implement node-aware artifact cache/replication with digest verification.
- [ ] Preserve Data Access Gateway authorization across cache and replication paths.
- [ ] Ensure cache eviction cannot delete authoritative artifacts.

### Milestone 6.5 — Optional adapters and ecosystem expansion

**GitHub issue:** [#83](https://github.com/saviornt/Zentronic/issues/83)

- [ ] Evaluate and implement Podman/Kubernetes adapters only where justified (TADR-026).
- [ ] Evaluate optional OPA policy adapter (TADR-014) without removing native local authorization.
- [ ] Evaluate optional OpenBao secrets adapter (TADR-018) without removing local self-hosted operation.
- [ ] Keep all optional integrations replaceable and fail safely.
- [ ] Extend API routing and integrations without changing established public contracts incompatibly.

### Milestone 6.6 — Distributed operations and acceptance

**GitHub issue:** [#84](https://github.com/saviornt/Zentronic/issues/84)

- [ ] Validate distributed observability, backup/restore, upgrades, incident response, and node decommissioning.
- [ ] Test network partitions, node loss, clock skew, duplicate delivery, stale leases, and partial replication.
- [ ] Validate authorization, node impersonation resistance, revoked-node behavior, and secret/policy outage handling.
- [ ] Preserve supported single-node local-first operation without mandatory external distributed infrastructure.
- [ ] Complete required P2 prototypes and record outcomes in the TADR/implementation ADRs.
- [ ] Complete distributed phase acceptance and document limitations.

---

## 9. Cross-phase release and platform acceptance

**GitHub issue:** [#86](https://github.com/saviornt/Zentronic/issues/86)

- [ ] Verify each phase's acceptance criteria against its owning phase plan and specifications.
- [ ] Verify security, authorization, audit, tenant isolation, and secret-handling requirements across all implemented subsystems.
- [ ] Verify platform/harness orchestration boundaries and subsystem state ownership.
- [ ] Verify public API contracts, OpenAPI, compatibility, and internal application-service boundaries.
- [ ] Verify migrations, backup/restore, recovery, and operational runbooks.
- [ ] Verify observability, sensitive-data redaction, and actionable health/readiness.
- [ ] Verify local-first/self-hosted operation and absence of mandatory vendor-hosted dependencies.
- [ ] Reconcile deferred items and known limitations before phase/release declaration.
- [ ] Perform repository-wide audit after major phase completion and repeat until no further actionable findings remain.

---

## 10. Change log

| Date | Change | Rationale / evidence |
|---|---|---|
| 2026-11-30 | Initial consolidated task list; Phase 1 repository acceptance recorded; Phase 1 deployment gates retained as environment-specific tasks; Phases 2–6 decomposed from the current roadmap and phase plans. | Consolidates fragmented Phase 1 checklists and provides one rolling progress register for all six development phases. |
