# Phase 6 — Distributed Architecture and Ecosystem Expansion

**Document ID:** 06_Distributed_Architecture_and_Ecosystem_Expansion  
**Version:** 0.1.0  
**Status:** Initial phase development plan  
**Parent Plan:** [00 - DEVELOPMENT_PLAN.md](00%20-%20DEVELOPMENT_PLAN.md)  
**Prerequisites:** [01_Platform_Foundation.md](01_Platform_Foundation.md); [02_Durable_Execution_and_Workflow.md](02_Durable_Execution_and_Workflow.md); [03_Universal_Components_and_Data_Plane.md](03_Universal_Components_and_Data_Plane.md); [04_Model_Infrastructure.md](04_Model_Infrastructure.md); [05_Harness_Runtime_and_Operational_Maturity.md](05_Harness_Runtime_and_Operational_Maturity.md)  
**Governing Specifications:** [06 - Architecture Baseline](../specs/06%20-%20Architecture%20Baseline.md); [07 - Technical Architecture Decision Register](../specs/07%20-%20Technical%20Architecture%20Decision%20Register.md); [09 - Harness Runtime Specification](../specs/09%20-%20Harness%20Runtime%20Specification.md); [02 - Data Plane Specification](../specs/02%20-%20Data%20Plane%20Specification.md); [05 - Security Specification](../specs/05%20-%20Security%20Specification.md); [10 - Platform Backend API Specification](../specs/10%20-%20Platform%20Backend%20API%20Specification.md)  
**Phase Scope:** Extend the validated single-node platform to multiple nodes and optional distributed infrastructure, while preserving local-first operation, authoritative subsystem ownership, and replaceable contracts.

---

## 1. Purpose

Phase 6 expands Zentronic beyond its initial single-node deployment. It introduces distributed node identity, membership, workload placement, cross-node execution, artifact availability, and optional infrastructure adapters where validated requirements justify them.

This is the final roadmap phase because distributed operation increases failure modes, security boundaries, coordination requirements, and operational complexity. It must build on a reliable and observable single-node platform rather than compensate for incomplete foundational behavior.

## 2. Objectives

1. Establish secure node identity, registration, membership, health, and revocation.
2. Implement distributed workload placement and scheduling through explicit resource/runtime contracts.
3. Support cross-node execution, failure detection, recovery, and reconciliation.
4. Provide distributed event messaging through a replaceable transport adapter.
5. Support artifact availability, caching, and replication across authorized nodes.
6. Introduce deferred runtime, policy, and secrets adapters as optional integrations.
7. Extend API routing and operational visibility for distributed deployments.
8. Preserve local-first/single-node deployment as a valid supported topology.

## 3. Scope

### 3.1 In scope

- Node identity and authenticated membership.
- Node registration, health, capabilities, labels, and lifecycle.
- Node trust, revocation, and secure service-to-service communication.
- Distributed node manager and scheduler.
- Workload eligibility, placement constraints, resource capacity, affinity/anti-affinity, and policy.
- Cross-node task/harness/model execution coordination where supported.
- Node disconnection, heartbeat loss, stale leases, execution recovery, and placement reconciliation.
- Distributed event messaging adapter (NATS JetStream under TADR-009 when validated).
- Distributed artifact cache/replication and cache integrity.
- Alternative runtime adapters such as Podman/Kubernetes under TADR-026, after capability and security validation.
- Optional OPA policy adapter under TADR-014.
- Optional OpenBao secrets adapter under TADR-018.
- API gateway/routing readiness for independent deployment.
- Multi-node observability, backup, recovery, and operational controls.

### 3.2 Out of scope

- Replacing the platform's native workflow definitions or subsystem contracts with vendor-specific systems.
- Making NATS, OPA, OpenBao, Kubernetes, or any external service mandatory for single-node self-hosted operation.
- Assuming distributed execution provides exactly-once external side effects.
- Automatic cross-node access to private data or secrets.
- Marketplace/payment/business features not specified by approved platform contracts.
- Expanding into managed cloud or SaaS operation without a separate deployment, tenancy, compliance, and operations plan.

## 4. Governing decisions and architecture

This phase implements or validates deferred P2 directions in Document 07:

- TADR-009 NATS JetStream for future distributed messaging.
- TADR-014 OPA as an optional future policy adapter.
- TADR-018 OpenBao integration.
- TADR-026 Podman and Kubernetes deferred runtime adapters.
- TADR-033 deferred distributed node manager.

The phase also extends existing P0/P1 contracts; it does not reopen them without a TADR revision. Document 06 remains authoritative for subsystem ownership, node boundaries, resource management, runtime behavior, and cross-system communication.

Distributed execution must preserve:
- PostgreSQL/domain records as authoritative state where specified.
- Durable task/workflow state independent of message transport.
- Data Access Gateway and namespace enforcement across nodes.
- Explicit service/node identity and authorization.
- Desired-versus-observed state and reconciliation.
- Replaceable runtime, storage, messaging, and policy adapters.
- Local-first deployment and operation.

## 5. Workstreams

### 5.1 Node identity and membership

- Define node identity distinct from organization, user, component, harness, and runtime identities.
- Implement secure node enrollment/registration and authenticated membership.
- Record node capabilities, runtime adapters, resource capacity, location/labels, health, and lifecycle.
- Support authorization, trust establishment, suspension, revocation, and decommissioning.
- Secure service-to-service and node-to-node communication; use mutual TLS where required.
- Ensure node credentials can be rotated and revoked.

### 5.2 Node manager and distributed scheduler

- Implement node registry/manager and health state.
- Define workload placement inputs and eligible node capabilities.
- Integrate with Resource Management ownership for allocation policy.
- Support constraints for CPU, memory, GPU, runtime compatibility, storage/data locality, security profile, availability, and workload policy.
- Support scheduling priorities, reservations, concurrency, and placement outcomes.
- Keep scheduler decisions observable and explainable.
- Avoid assuming reported total capacity is equivalent to currently available capacity.

### 5.3 Cross-node execution and recovery

- Coordinate workflow tasks and harness/model runtime placement across nodes.
- Maintain durable task/workflow records in authoritative stores.
- Use leases, fencing/ownership tokens, and idempotency to prevent stale workers from overwriting newer outcomes.
- Define node-loss, network partition, restart, and reconnect behavior.
- Reconcile desired workload placement against observed node/runtime state.
- Avoid blindly replaying ambiguous external side effects.
- Support graceful rescheduling only when task semantics, artifact availability, and security policy permit.
- Record node-level execution history and failure causes.

### 5.4 Distributed messaging

- Validate NATS JetStream prototype and acceptance requirements before production integration.
- Implement transport adapter behind platform event contracts.
- Preserve transactional outbox as the source of publish intent.
- Define event envelope, ordering scope, durable subscriptions, retention, redelivery, consumer idempotency, and dead-letter/poison-event behavior.
- Keep PostgreSQL authoritative domain state; message transport is not the source of truth.
- Ensure duplicate delivery and reconnect behavior are tested.

### 5.5 Distributed Data Plane and artifact availability

- Implement node-aware artifact cache and optional replication.
- Verify content digests before cache use and after transfer.
- Preserve namespace/owner/access checks regardless of physical cache location.
- Define cache identity, eviction, freshness, offline behavior, and authoritative storage references.
- Support artifact availability decisions for placement.
- Ensure cache eviction never deletes authoritative artifacts.
- Coordinate replication/recovery with retention and backup policies.
- Do not expose bucket/object credentials to workloads.

### 5.6 Alternative runtime adapters

- Implement Podman and/or Kubernetes adapters only when validated use cases require them.
- Map adapter capabilities to the existing OCI-compatible runtime contract.
- Explicitly declare unsupported features and security limitations.
- Preserve runtime identity, isolation, resource enforcement, health, logs, and reconciliation semantics.
- Add adapter-specific integration and security tests.
- Do not leak adapter-specific objects into Harness Management or other domain services.

### 5.7 Optional policy and secrets backends

- Implement OPA only as an optional policy adapter behind the native authorization contract; deterministic local authorization must remain available.
- Implement OpenBao only as an optional secrets backend behind the Zentronic Secrets interface.
- Define outage, timeout, cache, key/secret recovery, migration, and revocation behavior.
- External service failure must fail closed for protected operations; no silent authorization bypass or secret fallback.
- Preserve local encrypted secrets backend and local policy operation for self-hosted deployments.

### 5.8 API and operational evolution

- Add node and distributed workload APIs under versioned domain namespaces.
- Extend API gateway/routing for multiple backend nodes while preserving public contract compatibility.
- Add node/workload correlation, traces, metrics, logs, and alerting.
- Define distributed backup/recovery and restore validation.
- Update deployment, upgrade, incident response, and decommissioning runbooks.
- Maintain OpenAPI and integration compatibility tests.

## 6. Dependencies and sequencing

| Workstream | Depends on | Enables |
|---|---|---|
| Node identity | Security identity, secrets, audit, service communication | Trusted membership |
| Node manager | Node registry and health | Scheduling |
| Distributed scheduler | Resource Manager, runtime capabilities, workload contracts | Cross-node placement |
| Cross-node recovery | Durable tasks/workflows, leases, idempotency, runtime reconciliation | Resilient execution |
| Messaging | Outbox and event contracts | Distributed event delivery |
| Artifact distribution | Data Plane catalog, immutable artifacts, gateway, cache rules | Data locality and execution |
| Runtime adapters | OCI runtime contract and conformance tests | Alternative deployment topologies |
| OPA/OpenBao | Native authorization/secrets interfaces | Optional enterprise integrations |
| API/operations | Existing API and telemetry foundation | Operable distributed platform |

Distributed rollout must be incremental. Node identity and membership precede scheduling; scheduling precedes general workload placement; artifact availability and runtime capability validation precede broad workload migration.

## 7. Required prototypes and validation gates

Before production adoption, validate the deferred decisions and integration risks:

1. NATS JetStream delivery, redelivery, durable subscription, ordering scope, outbox relay, and consumer idempotency.
2. Node identity enrollment, revocation, mutual authentication, and reconnect behavior.
3. Lease/fencing behavior under partition and stale worker recovery.
4. Scheduling correctness under capacity changes and unavailable nodes.
5. Artifact replication integrity, authorization, cache invalidation, and recovery.
6. Podman/Kubernetes conformance and security profiles, if selected.
7. OPA outage/fail-closed and local fallback behavior, if selected.
8. OpenBao outage, recovery, key/secret migration, and local operation, if selected.

Prototype outcomes must be recorded in the Technical Architecture Decision Register or linked implementation ADRs before the relevant adapter becomes a production dependency.

## 8. Proposed pull-request sequence

1. Node identity model, enrollment contract, and security design.
2. Node registration, health, membership, and revocation.
3. Node capability/resource reporting.
4. Node manager and reconciliation foundations.
5. Distributed scheduler and placement policy.
6. Lease/fencing and cross-node task execution.
7. Node-loss and partition recovery.
8. NATS JetStream prototype and decision record.
9. Event transport adapter and outbox relay integration.
10. Distributed artifact cache and integrity validation.
11. Artifact replication and authorization-preserving access.
12. Podman adapter, if approved.
13. Kubernetes adapter, if approved.
14. Optional OPA adapter, if approved.
15. Optional OpenBao adapter, if approved.
16. Distributed API routing, observability, backup/recovery, and end-to-end acceptance.

Each optional integration should be an independently reviewable PR and may be omitted if the prototype or requirements do not justify it.

## 9. Testing and validation

- **Unit:** node lifecycle, identity claims, placement constraints, capacity calculations, event adapter behavior, cache policy, capability mapping.
- **Integration:** node enrollment, mutual authentication, messaging, outbox, artifact transfer/cache, runtime adapters, policy/secrets adapters.
- **Distributed failure:** network partition, node loss, stale lease, duplicate delivery, delayed event, clock skew, reconnect, partial replication.
- **Security:** node impersonation, revoked node, cross-organization access, unauthorized artifact cache reads, secret access during outage, policy fail-closed.
- **Consistency:** domain state remains authoritative; replay/reconciliation does not duplicate unsafe external side effects.
- **Performance:** scheduler scale, event throughput, artifact transfer, cache hit/miss, control-plane responsiveness.
- **Operations:** restore, node replacement, decommissioning, observability correlation, upgrade/rollback.

## 10. Phase acceptance criteria

These criteria define required outcomes. Completion status and evidence are tracked only in [Milestones Task List](Milestones%20Task%20List.md); do not maintain duplicate progress checkboxes in this phase plan.


- Nodes have stable, independently managed identities.
- Node enrollment and membership require authenticated authorization.
- Node revocation prevents new trusted operations.
- Node health and capability state are observable.
- Workloads can be scheduled using explicit resource/runtime/security constraints.
- Stale leases and ownership are fenced against stale result writes.
- Node loss and network partition have defined, tested recovery behavior.
- Distributed messaging is implemented behind the platform event contract, if validated.
- Transactional outbox remains the source of publish intent.
- Duplicate delivery is tolerated and consumer idempotency is enforced.
- Artifact cache/replication verifies integrity and preserves authorization.
- Cache eviction cannot delete authoritative artifacts.
- Alternative runtime adapters conform to the platform contract and pass security tests, if included.
- OPA/OpenBao remain optional and fail safely, if included.
- Distributed API routing preserves versioned public contracts.
- Distributed logs, metrics, traces, backup, and recovery are validated.
- Single-node local-first deployment remains supported without mandatory external distributed infrastructure.

## 11. Risks and controls

| Risk | Control |
|---|---|
| Distributed design before single-node maturity | Require Phase 5 acceptance and documented operational readiness |
| Node impersonation | Strong node identity, authenticated membership, revocation, rotation |
| Split-brain/stale workers | Leases, fencing, authoritative state, reconciliation |
| Event transport becomes source of truth | Keep domain records and transactional outbox authoritative |
| Cache bypasses data authorization | Enforce Data Access Gateway policy at every node |
| External adapters become mandatory | Optional adapters behind native interfaces |
| Rescheduling repeats side effects | Idempotency and explicit ambiguous-outcome reconciliation |
| Distributed complexity degrades local mode | Maintain a supported single-node topology and local adapters |

## 12. Completion and long-term governance

Phase 6 is complete when the platform can operate across authorized nodes with reliable identity, placement, event delivery, artifact availability, recovery, and observability while retaining its single-node deployment model.

This phase does not imply that every possible managed-cloud, marketplace, MCP, connector, or enterprise feature is complete. New ecosystem capabilities require their own approved specifications, ownership boundaries, and implementation plans.

**Governing rule:** Distributed infrastructure extends the platform's existing contracts; it does not replace subsystem authority or weaken local-first operation.
