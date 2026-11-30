# Phase 2 — Durable Execution and Workflow

**Document ID:** 02_Durable_Execution_and_Workflow  
**Version:** 0.1.0  
**Status:** Ratified implementation plan — Phase 2 entry baseline  
**Parent Plan:** [00 - DEVELOPMENT_PLAN.md](00%20-%20DEVELOPMENT_PLAN.md)  
**Prerequisites:** [01_Platform_Foundation.md](01_Platform_Foundation.md)  
**Governing Specifications:** [04 - Workflow Specification](../specs/04%20-%20Workflow%20Specification.md); [06 - Architecture Baseline](../specs/06%20-%20Architecture%20Baseline.md); [07 - Technical Architecture Decision Register](../specs/07%20-%20Technical%20Architecture%20Decision%20Register.md); [05 - Security Specification](../specs/05%20-%20Security%20Specification.md); [10 - Platform Backend API Specification](../specs/10%20-%20Platform%20Backend%20API%20Specification.md)  
**Phase Scope:** Build the native Zentronic Workflow subsystem on top of Phase 1's durable task, worker, persistence, event, and outbox foundations.

---

## 1. Purpose

This document defines the detailed development approach for native workflow orchestration and durable workflow execution.

Phase 1 supplies generic infrastructure-level task execution and event delivery as specified in Document 08. Phase 2 builds the Workflow subsystem's domain model and orchestration behavior. These are related but distinct responsibilities: a task queue transports work; the Workflow subsystem owns workflow definitions, versions, executions, task coordination, and recovery.

Zentronic must provide native workflow capabilities. n8n, Temporal, or another external engine must not be a mandatory dependency. Optional external orchestration integrations must remain behind an adapter boundary and must not replace Zentronic's canonical workflow contracts.

## 2. Objectives

1. Define and validate canonical workflow definitions and immutable versions.
2. Persist workflow executions and task execution state independently of worker processes.
3. Coordinate sequential, parallel, conditional, loop, and subworkflow control flow.
4. Implement scheduling, worker coordination, retries, timeouts, idempotency, and failure policies.
5. Support manual, API, schedule, event, and secured webhook triggers.
6. Support signals, human approvals, suspension, cancellation, and manual intervention.
7. Provide deterministic recovery, execution history, observability, and usage attribution.
8. Enforce execution identity, delegated authority, least privilege, and component permissions.
9. Expose stable, versioned workflow APIs and typed internal contracts.

## 3. Scope

### 3.1 In scope

- Workflow definitions, validation, immutable publication, and version references.
- Workflow execution, workflow task, task execution, trigger, and signal entities.
- Execution state machine and desired-versus-observed state.
- Execution coordinator, task scheduler, trigger manager, signal manager, state manager, recovery manager, event publisher.
- Durable execution state and task scheduling backed by the selected PostgreSQL persistence architecture.
- Task handler contract and initial task types.
- Dependency graphs, sequential/parallel execution, conditional branching, loops, and subworkflows.
- Input/output schemas and execution context.
- Bounded retry, idempotency, at-least-once delivery handling, timeout, failure policies, compensation, and saga-style coordination.
- Manual/API/scheduled/event/webhook triggers.
- Worker leases, stale claim handling, restart recovery, and ambiguous external side-effect reconciliation.
- Human approvals and auditable manual intervention.
- Workflow execution identity and scoped delegated authorization.
- Artifact references through the Data Plane contracts; no private storage access.
- Workflow domain APIs and execution inspection.
- Execution history, metrics, tracing, and redaction.

### 3.2 Out of scope

- Component installation and lifecycle ownership.
- Model inference implementation or model artifact ownership.
- Harness runtime provisioning and isolation implementation.
- General identity/authentication implementation.
- External connector/MCP implementations; workflows invoke those through authorized subsystem contracts as they become available.
- Visual workflow editor implementation beyond maintaining definition/API compatibility; the editor requires the frontend specification and its own planned work.
- Making an external workflow engine mandatory.

### 3.3 Integration staging and dependency gates

Phase 2 is responsible for the native Workflow subsystem and its platform-owned execution semantics. It is not a shortcut for implementing later owning subsystems.

| Capability | Phase 2 treatment | Dependency / acceptance gate |
|---|---|---|
| Workflow definitions, validation, immutable versions | Implement natively in Phase 2 | Phase 1 persistence, schemas, authorization, and API foundation |
| Sequential, parallel, conditional, bounded-loop, and subworkflow control flow | Implement in staged core engine PRs | Workflow-owned state machine, deterministic expression evaluation, graph validation, concurrency limits |
| Workflow task handler registry and execution contracts | Implement in Phase 2 | Typed handler interface; handlers execute only registered platform-approved operations |
| Generic durable task scheduling, retries, timeouts, idempotency, leases, and recovery | Implement using Phase 1 task/worker infrastructure | Queue transports delivery; Workflow persistence is authoritative |
| Manual/API triggers, schedule/event triggers, signals, approvals, suspension, cancellation | Implement in Phase 2 | Phase 1 API, outbox, Security, and authorization contracts |
| `event.publish` and platform-native task handlers | Implement where a Phase 1 owning contract already exists | Use published service/event contracts; no direct foreign-table access |
| Component invocation | Contract boundary only until Phase 3 Component subsystem is available | Do not create a second component registry or lifecycle manager |
| Data Plane read/write and artifact persistence | Contract boundary only until Phase 3 Data Plane is available | Workflow stores references and execution metadata; Data Plane owns artifact contents/resources |
| Model invocation | Contract boundary only until Phase 4 Model subsystem is available | Do not implement provider adapters, model registry, or model routing in Workflow |
| MCP and Connector invocation | Contract boundary only until their owning gateway/subsystem contracts are implemented | Do not implement MCP authorization or connector credential/lifecycle ownership |
| Harness invocation | Contract boundary only until Phase 5 Harness Management/Runtime is available | Workflow passes scoped inputs/delegation; harness retains its internal agent/tool orchestration |
| Visual workflow editor | Deferred to frontend/UI planning | Must consume the canonical workflow schema and Document 10 API; no parallel execution engine |

A task type may be represented in the extensible definition schema before its owning integration is available, but it must fail validation/publication or remain unavailable until a real, authorized handler is registered. Do not ship no-op handlers, simulated production integrations, or placeholders that claim support.


## 4. Governing decisions and architecture

- TADR-007 and TADR-008 provide the underlying PostgreSQL task queue and transactional outbox.
- TADR-010 selects a native Zentronic Workflow Engine.
- TADR-011 selects PostgreSQL workflow state.
- TADR-012 excludes a mandatory Temporal dependency.
- Document 06 defines Workflow as the authoritative owner of workflow definitions, versions, execution state, scheduling/orchestration, and recovery.
- Document 04 defines explicit boundaries with Universal Component, Data Plane, Model, Security, Harness Runtime, MCP, Connector, and Observability responsibilities.

The queue is not the authoritative workflow state. Task delivery is not task completion. Workflow execution is not component lifecycle. Workflow orchestration does not make every harness dependent on the central orchestrator.

**Platform-level orchestration** is owned by the Workflow subsystem and coordinates platform-defined workflows across components, harnesses, models, data resources, and external integrations. **Harness-level orchestration** is the internal coordination performed by a harness within its own execution boundary, such as coordinating its agents, tools, and model interactions. The Workflow subsystem may invoke a harness through Harness Management, but it does not own the harness's internal orchestration state or logic. Harness-level activity remains governed by the harness identity, granted permissions, runtime isolation, resource limits, and audit requirements.

## 5. Workstreams

### 5.1 Workflow domain model and registry

- Define Pydantic schemas for workflow definitions and task definitions.
- Validate schema, graph structure, dependencies, cycles, input/output contracts, permissions, and component references.
- Publish immutable workflow versions.
- Require every execution to reference an exact workflow version.
- Keep workflow definition storage and execution-state persistence logically distinct.

### 5.2 Execution state and coordinator

Implement the defined execution lifecycle, including created, validating, queued, running, waiting, suspended, cancelling, cancelled, completed, failed, timed_out, compensating, and compensated where applicable.

- Persist execution state and transitions.
- Track desired and observed state for asynchronous controls.
- Ensure state transitions are concurrency-safe.
- Coordinate task readiness and dependencies.
- Do not let workers independently change workflow definitions or bypass the coordinator.

### 5.3 Task handlers and graph execution

- Define typed task handler registration and invocation.
- Implement initial platform task types.
- Execute sequential dependencies in order.
- Run independent tasks concurrently within configured limits.
- Evaluate conditional branches and bounded loops.
- Support subworkflow invocation with explicit version references.
- Validate task inputs and outputs.
- Invoke components through their public contracts; do not reach into component internals.

### 5.4 Scheduling, queue integration, and worker lifecycle

- Build the Workflow scheduler on Phase 1's durable task infrastructure.
- Claim eligible task work through leases or equivalent ownership.
- Include worker identity, task execution identity, lease expiration, renewal, and stale-claim protection.
- Persist outcomes before advancing execution state.
- Treat duplicate queue delivery as expected and handle it safely.
- Keep API, coordinator, scheduler, and worker roles independently configurable even if initially deployed together.

### 5.5 Retry, idempotency, failure, and compensation

- Support bounded attempts, retryable error categories, backoff, jitter, maximum delay, and retry deadline.
- Use stable logical operation identities across retries.
- Distinguish repeated attempts, new intentional executions, and duplicate triggers.
- Assume at-least-once task delivery where recovery can redeliver work.
- Do not claim exactly-once side effects across arbitrary external systems.
- Implement stop, continue, retry, compensate, and manual_intervention policies where supported.
- Record compensation actions and outcomes; compensation is not guaranteed rollback.
- Treat timeouts as ambiguous where an external operation may have completed.

### 5.6 Triggers, signals, approvals, and long-running workflows

- Manual and authorized API triggers.
- Schedule triggers.
- Platform event triggers through the event contract.
- Webhook triggers with authentication, signature verification, replay protection, rate limits, and request validation.
- Signal delivery and approval lifecycle.
- Human approval enforcement and audit.
- Persist waiting state and release workers while awaiting approvals or external events.
- Resume only when the correct authorized signal/event is received.

### 5.7 Security and execution identity

- Give each execution a distinct identity and record initiating principal, workflow owner/version, execution ID, participating components, and effective authorization context.
- Define explicit delegated authority and bounded lifetime/scope.
- Apply least privilege; do not inherit unrestricted administrator permissions from the initiating user.
- Re-check target component authorization on every invocation.
- Resolve secrets through the Security subsystem; never store plaintext secrets in workflow definitions or ordinary execution state.
- Execute custom handlers and executable components under applicable runtime isolation; never execute arbitrary workflow-supplied code inside the privileged coordinator.

### 5.8 Artifacts, observability, and APIs

- Persist execution metadata in Workflow-owned persistence.
- Store large inputs/outputs and artifacts in the Data Plane by immutable references.
- Provide inspectable execution history and task-level status.
- Record retry, timeout, approval, cancellation, recovery, and compensation activity.
- Redact sensitive values from ordinary logs.
- Expose metrics and traces with correlation to execution and task identities.
- Implement workflow definition, version, execution, task, trigger, approval, and signal APIs through Document 10 contracts.

## 6. Dependencies and sequencing

| Workstream | Depends on | Enables |
|---|---|---|
| Workflow model/registry | Phase 1 persistence, schemas, API foundation | Validated workflow publication |
| Execution state/coordinator | Workflow model and persistence | Durable orchestration |
| Task handlers/graph | Coordinator and task infrastructure | Workflow behavior |
| Scheduler/workers | Phase 1 task queue, worker lifecycle, leases | Reliable task execution |
| Retry/recovery | Durable state and worker leases | Failure-safe execution |
| Triggers/signals/approvals | Event/outbox and identity/authz | Event-driven and human-controlled workflows |
| Component/model/runtime integration | Owning subsystem contracts from later phases | Cross-platform orchestration |
| APIs/observability | API and telemetry foundations | Operable workflow capability |

Integrate with Components, Model, Data Plane, MCP, Connector, and Harness Runtime only through published contracts when those owning subsystems are available. The staged dependency gates in §3.3 are normative: Phase 2 may establish typed invocation boundaries, but it must not implement those subsystems, use direct database access, or register placeholder handlers that claim production support.

## 7. Proposed pull-request sequence

1. Workflow domain entities and canonical schema.
2. Workflow definition validation and immutable version registry.
3. Workflow execution persistence and state transitions.
4. Task handler contract and basic sequential execution.
5. Scheduler integration with Phase 1 task queue and worker leases.
6. Parallel execution and dependency graph evaluation.
7. Retry, timeout, idempotency, and failure policies.
8. Recovery manager and stale-worker reconciliation.
9. Manual/API triggers and execution management APIs.
10. Event and schedule triggers.
11. Signals, approvals, suspension, and cancellation.
12. Compensation and saga-style workflow support.
13. Artifact references, execution history, metrics, tracing, and usage hooks.
14. Cross-subsystem contract integration and acceptance validation, limited to owning contracts that exist by the time of implementation; defer production integration PRs until the respective later-phase subsystem is delivered.

Split each PR further where needed to keep scope reviewable.

## 8. Testing and validation

- **Unit:** schema/graph validation, transitions, scheduler eligibility, retry policy, idempotency, authorization context, trigger validation.
- **Integration:** PostgreSQL persistence, queue integration, worker leases, outbox/event triggers, API contracts, signal/approval storage.
- **Concurrency:** parallel tasks, competing workers, stale leases, concurrent cancellation, duplicate triggers, transition conflicts.
- **Failure/recovery:** API/coordinator/worker restart, database/queue interruption, ambiguous external operation, interrupted approval, stale claim recovery.
- **Security:** delegated scope, permission revocation, per-component authorization, secret redaction, webhook signature/replay checks.
- **Architecture:** no direct component lifecycle ownership; no workflow state in queue-only storage; no arbitrary handler execution inside privileged coordinator.

## 9. Phase acceptance criteria

These criteria define required outcomes. Completion status and evidence are tracked only in [Milestones Task List](Milestones%20Task%20List.md); do not maintain duplicate progress checkboxes in this phase plan.


- Workflow definitions validate against the canonical schema.
- Invalid dependency graphs and unauthorized definitions are rejected.
- Published workflow versions are immutable.
- Executions reference exact workflow versions.
- Authorized manual/API invocation works.
- Sequential, parallel, and conditional execution work as specified.
- Task inputs and outputs are validated.
- Execution and task state persist independently of workers.
- Worker restarts do not erase execution state.
- Lease expiry and stale worker claims are handled safely.
- Retry, timeout, idempotency, and failure policies are enforced.
- Duplicate delivery does not silently duplicate logical side effects.
- Cancellation and suspension are supported with accurate desired/observed state.
- Long-running workflows wait without holding an active worker.
- Human approvals and signals are authorized and auditable.
- Schedule and event triggers are supported; webhook triggers are secured.
- Interrupted executions recover from persisted state.
- Compensation actions are recorded and not misrepresented as rollback.
- Execution identity and delegated permissions are bounded and inspectable.
- Component/model/data access uses approved subsystem contracts.
- Execution history, metrics, traces, and sensitive-value redaction are available.
- Native workflow capability works without n8n, Temporal, or another mandatory external orchestration service.

## 10. Risks and controls

| Risk | Control |
|---|---|
| Queue mistaken for workflow authority | Workflow persistence is authoritative; queue is delivery infrastructure |
| Duplicate external side effects | Stable operation identity, idempotency, explicit reconciliation and compensation |
| Worker owns orchestration state | Coordinator controls state progression; workers execute task handlers only |
| Privilege inheritance | Distinct execution identity and explicit delegated authorization |
| Long-running workflows consume workers | Persist waiting state and release worker resources |
| Cross-subsystem coupling | Invoke published contracts; no direct foreign database writes |
| False exactly-once claims | Document at-least-once semantics and external side-effect uncertainty |

## 11. Completion and handoff

**Entry baseline ratification:** This plan is ratified for implementation with the dependency staging in §3.3. Phase 2 starts with Workflow-owned persistence and core control-flow/task-handler contracts. It does not depend on production Component, Data Plane, Model, MCP, Connector, or Harness Runtime implementations. Those integrations are enabled only after their owning subsystems publish stable contracts and acceptance tests.

Phase 2 is complete when the acceptance criteria are demonstrated and the Workflow subsystem can reliably define, validate, publish, invoke, execute, inspect, suspend, cancel, and recover native workflows.

**Handoff to Phase 3:** Workflows may invoke installed components and use Data Plane artifacts through explicit contracts. Phase 3 supplies the authoritative component lifecycle and governed data/resource services; Phase 2 must not implement those responsibilities itself.
