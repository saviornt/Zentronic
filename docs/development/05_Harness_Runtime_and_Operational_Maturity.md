# Phase 5 — Harness Runtime and Operational Maturity

**Document ID:** 05_Harness_Runtime_and_Operational_Maturity  
**Version:** 0.1.0  
**Status:** Initial phase development plan  
**Parent Plan:** [00 - DEVELOPMENT_PLAN.md](00%20-%20DEVELOPMENT_PLAN.md)  
**Prerequisites:** [01_Platform_Foundation.md](01_Platform_Foundation.md); [02_Durable_Execution_and_Workflow.md](02_Durable_Execution_and_Workflow.md); [03_Universal_Components_and_Data_Plane.md](03_Universal_Components_and_Data_Plane.md); [04_Model_Infrastructure.md](04_Model_Infrastructure.md)  
**Governing Specifications:** [09 - Harness Runtime Specification](../specs/09%20-%20Harness%20Runtime%20Specification.md); [05 - Security Specification](../specs/05%20-%20Security%20Specification.md); [06 - Architecture Baseline](../specs/06%20-%20Architecture%20Baseline.md); [07 - Technical Architecture Decision Register](../specs/07%20-%20Technical%20Architecture%20Decision%20Register.md); [02 - Data Plane Specification](../specs/02%20-%20Data%20Plane%20Specification.md); [03 - Model Specification](../specs/03%20-%20Model%20Specification.md); [10 - Platform Backend API Specification](../specs/10%20-%20Platform%20Backend%20API%20Specification.md)  
**Phase Scope:** Implement controlled harness runtime execution and supervision, complete single-node operational maturity, and deliver the P1 security, observability, metering, backup, and advanced data capabilities assigned to this phase.

---

## 1. Purpose

Phase 5 turns the platform's runtime contracts into a dependable single-node execution environment and strengthens operational maturity. It implements the Harness Runtime subsystem while preserving separate ownership for component installation, harness governance, workflow orchestration, model deployment, data access, and resource allocation.

Security is continuous across all phases. Phase 1 establishes local identity, authorization, secrets, and audit foundations; Phase 3 and Phase 4 enforce their respective component/data/model boundaries; Phase 5 implements and validates runtime isolation and completes the P1 security/operational capabilities assigned by Document 07.

## 2. Objectives

1. Provision, supervise, inspect, and stop isolated harness runtime instances.
2. Enforce runtime identity, least privilege, filesystem/network isolation, and resource limits.
3. Persist desired/observed runtime state and reconcile runtime state after process/host failures.
4. Preserve persistent harness data independently of ephemeral containers.
5. Integrate harness execution with Workflow, Model, Data Plane, Security, and Resource Management contracts.
6. Deliver logs, metrics, traces, audit, and resource usage reporting.
7. Complete operational maturity capabilities: observability, usage ledger, backup/recovery, and validated harness autonomy.
8. Implement approved P1 integrations/capabilities such as optional OIDC, vector search, and analytical processing without making them mandatory for the self-hosted baseline.

## 3. Scope

### 3.1 Harness Runtime

- Harness component/installation/instance/runtime/execution/deployment entity distinctions.
- Explicit separation: Component Management owns package installation; Harness Management owns harness definition, configuration, deployment intent, and instance governance; Harness Runtime owns runtime-instance provisioning, supervision, runtime state, health, and recovery.
- Support long-running service, on-demand, workflow-invoked, scheduled, event-triggered, and interactive harness execution patterns.
- Runtime profiles and configuration versioning.
- Runtime adapter interface and initial Docker adapter.
- Image inspection/verification, container creation/start/stop/remove/inspect, resource configuration, health, logs, and runtime events.
- Provisioning sequence and failure cleanup.
- Desired/observed state, lifecycle transitions, and ownership.
- Runtime identity and delegated execution identity.
- Filesystem, process, container, network, and secret isolation.
- CPU, memory, GPU/VRAM, storage, process, and network resource limits where enforceable.
- Persistent harness storage and Data Plane access.
- Runtime endpoints and authorized communication.
- Process/container/application/dependency/readiness/resource health categories; bounded restart policies, supervision, reconciliation, crash recovery, upgrades, and rollback.
- Runtime logs, metrics, traces, audit, and metering integration.
- Workflow invocation and Model Gateway integration.

### 3.2 Operational maturity and P1 capabilities

- OpenTelemetry instrumentation and trace propagation.
- Structured logs, metrics, health and diagnostic improvements.
- Native usage event ledger and attribution.
- Coordinated database/artifact backup and demonstrated restore.
- Optional OIDC identity integration (TADR-016) without replacing native local identity.
- pgvector-based vector search capability where required (TADR-022).
- Parquet/DuckDB/Polars analytical processing capability where required (TADR-023).
- Harness autonomy testing (TADR-037).
- Production security profiles, runtime hardening, incident/audit readiness, and operational runbooks.

### 3.3 Out of scope

- Podman/Kubernetes and alternative runtime adapters (P2; Phase 6).
- Distributed node manager/scheduler and cross-node execution (P2; Phase 6).
- NATS JetStream as required transport, OpenBao, and OPA as mandatory dependencies (P2 optional integrations; Phase 6).
- Changing component installation ownership or implementing a new workflow engine.
- Mandatory external identity provider or mandatory cloud observability service.

## 4. Governing decisions and architecture

- TADR-024 OCI-compatible runtime interface and TADR-025 Docker/Compose initial runtime direction.
- TADR-016 optional OIDC, TADR-022 pgvector, TADR-023 analytical stack, TADR-034 OpenTelemetry, TADR-035 usage event ledger, TADR-036 coordinated backup/recovery, and TADR-037 harness autonomy.
- Document 09 defines runtime entities, state, provisioning, isolation, resources, supervision, recovery, and adapter contracts.
- Document 05 requires deterministic security enforcement and defense in depth.
- Resource Management owns allocation and scheduling policy; Harness Runtime enforces assigned limits and reports observed consumption.

## 5. Workstreams

### 5.1 Runtime entities, persistence, and adapter contract

- Implement runtime domain entities and persistent records for harness/runtime/execution relationships.
- Keep component identity, harness instance identity, runtime instance identity, and execution identity distinct.
- Preserve Harness Management ownership of the harness instance's desired configuration and deployment intent; runtime observations and runtime-instance lifecycle remain owned by Harness Runtime.
- Persist desired state and observations without treating runtime adapter state as the sole source of truth.
- Define adapter capability discovery, timeouts, idempotency, cancellation, normalized errors, and observations.
- Keep Docker-specific objects inside the Docker adapter.

### 5.2 Docker provisioning and lifecycle

- Inspect and verify images before use.
- Validate runtime profile, configuration, permissions, resource requirements, storage, and network policy.
- Provision container with explicit identity and labels/ownership metadata.
- Start, inspect, health-check, stop gracefully, and remove runtime.
- Enforce bounded operation timeouts and idempotent retries.
- Preserve diagnostic evidence when provisioning or shutdown fails.
- Avoid destructive cleanup of unknown runtime resources.

### 5.3 Runtime security and isolation

Apply secure defaults appropriate to the deployment profile:

- Non-root execution and rootless containers where supported.
- Drop Linux capabilities; no privileged containers by default.
- Read-only root filesystem where practical and explicit writable mounts.
- Seccomp and AppArmor/SELinux where available.
- No host PID namespace, unrestricted host networking, or unrestricted host filesystem mounts by default.
- Filesystem separation among install files, ephemeral temp, persistent harness data, shared authorized artifacts, and logs.
- Process isolation and explicit service-to-service identity.
- Default-deny egress profiles and destination/port/protocol restrictions where supported.
- Explicit secret delivery via Secrets subsystem; never embed secrets in images/manifests or expose them through logs/process inspection.
- Enforce authorization at runtime boundaries; prompts and component declarations cannot override security settings.

### 5.4 Resource enforcement and integration

- Enforce CPU, memory, process, storage, execution-duration, network, and GPU visibility limits where supported.
- Distinguish requested, allocated, configured limit, and observed consumption.
- Integrate with Resource Management for allocation decisions; runtime must not allocate unlimited resources independently.
- Report usage and limit violations through telemetry/metering interfaces.
- Explicitly document hardware/runtime capabilities that cannot be reliably partitioned or enforced.

### 5.5 Storage and communication

- Keep persistent harness state outside ephemeral container writable layers.
- Integrate private harness namespaces and shared artifacts through the Data Access Gateway.
- Use scoped mounts only when required, read-only by default, auditable, and revocable.
- Register runtime endpoints through authorized contracts.
- Apply explicit communication context and authorization.
- Never expose Docker daemon or arbitrary host control interfaces to harness workloads.

### 5.6 Health, supervision, recovery, and replacement

- Implement process, container, application, dependency, readiness, and resource health categories and health-check contract.
- Support explicit restart policies (`never`, `on_failure`, `always`, `unless_stopped`) with bounded attempts/backoff and degraded state.
- Supervisor compares persisted desired/observed state with actual adapter state.
- Reconcile missing, orphaned, unexpected, or incompletely provisioned runtime instances using verified ownership metadata.
- Recover after application, worker, daemon, and host restarts.
- Do not delete unknown containers merely because they are not in the database.
- Preserve persistent data across runtime replacement and rollback.
- Record failed/unknown recovery states and prevent destructive retry loops.

### 5.7 Platform integration and harness autonomy

- Integrate workflow invocation without making every harness operation dependent on central orchestration. The Workflow subsystem owns orchestration state; Harness Runtime owns execution of the invoked harness.
- Integrate Model Gateway access through model APIs, not direct provider credentials.
- Integrate Data Plane access through authorized gateway contracts.
- Integrate MCP/Connector only through their approved interfaces as those specifications and implementations become available.
- Define and test independent harness operation boundaries and bounded autonomous activity.
- Preserve harness-level orchestration: a harness may coordinate its own agents, tools, and model interactions inside its runtime without requiring every internal action to become a platform workflow. The platform Workflow subsystem remains responsible for platform-level orchestration and may invoke the harness through Harness Management.
- Ensure autonomous operations remain subject to identity, permission, resource, audit, and revocation controls.
- Keep runtime operations as internal Harness Runtime service contracts; public REST route ownership and schemas are governed by Document 10. Do not expose unrestricted container-engine controls or create a competing runtime API namespace.

### 5.8 Operational telemetry and metering

- Propagate request, trace, workflow, harness, runtime, and execution correlation identifiers.
- Emit structured logs with sensitive values redacted.
- Add OpenTelemetry traces and metrics with local/self-hosted export options.
- Establish native usage events and attribution dimensions (organization, component/harness, model, workflow, resource, operation).
- Keep usage measurement distinct from billing/pricing decisions.
- Provide dashboards/diagnostics through API contracts; frontend implementation remains governed by the future UI specification.

### 5.9 Backup, restore, and data operations

- Coordinate PostgreSQL metadata and artifact payload backups.
- Document consistency boundaries and backup sequencing.
- Demonstrate restore into a clean environment and verify references/integrity.
- Define retention, encryption, access control, and recovery objectives as implementation decisions.
- Add pgvector and analytical processing only against defined Data Plane contracts and validated use cases. S3-compatible storage and Redis transient caching are planned in Phase 3 in accordance with the dependency order in Document 07.

### 5.10 Optional external identity

- Implement OIDC as an optional adapter, preserving local identity and local administrator recovery.
- Map external identities to Zentronic principals and organization membership explicitly.
- Define issuer/audience validation, claims mapping, session behavior, account linking, revocation, and fallback behavior.
- External identity outage must not silently grant access or disable local recovery.

### 5.11 Operational security governance

- Complete the security operational requirements that span the platform: policy versioning and rollback, secure audit retention/integrity/availability, and emergency recovery procedures.
- Validate additional human authentication protections required by the Security Specification, including MFA/passkey support and recovery controls where approved for the deployment profile; preserve local authentication and local administrator recovery.
- Implement security monitoring and alerting for policy violations and suspicious activity, with incident records and authorized containment/isolation actions.
- Enforce administrative separation for sensitive operations, policy modification, and break-glass access; break-glass use must be time-bounded and audited.
- Define and validate development, self-hosted, and production security profiles. Keep external identity and hosted security services optional.
- Verify revocation behavior across sessions, credentials, permissions, runtime access, and external integrations.
- Maintain threat-model and incident-response documentation as implementation changes introduce new trust boundaries.

## 6. Dependencies and sequencing

| Workstream | Depends on | Enables |
|---|---|---|
| Runtime records/adapter | Phase 1 runtime contract and persistence | Docker provisioning |
| Docker lifecycle | Runtime entities and validated component install | Harness execution |
| Security isolation | Security identities, permissions, secrets, network/data policies | Safe runtime operation |
| Resource enforcement | Resource allocation contracts | Bounded execution |
| Storage/communication | Data Plane gateway and endpoint contracts | Authorized workload access |
| Supervision/recovery | Persisted desired/observed state and adapter inspection | Reliable runtime operation |
| Workflow/Model integration | Phases 2 and 4 stable APIs | Full platform workloads |
| Telemetry/metering/backup | Foundation logging, DB, Data Plane, and event contracts | Operational maturity |
| Optional P1 adapters | Validated interfaces and explicit acceptance needs | Production readiness |

## 7. Proposed pull-request sequence

1. Runtime entities, persistence, and adapter capability contracts.
2. Docker adapter image inspection and provisioning.
3. Runtime lifecycle, desired/observed state, and operation idempotency.
4. Runtime identity, authorization, and secret delivery.
5. Container hardening and filesystem/network isolation.
6. CPU/memory/storage limits and resource reporting.
7. Data Plane mount/access integration and endpoint registration.
8. Health checks, supervisor, restart policies, and reconciliation.
9. Crash recovery, replacement, rollback, and persistent storage validation.
10. Workflow and Model integration.
11. OpenTelemetry, structured diagnostics, and operational metrics.
12. Usage event ledger and attribution.
13. Coordinated backup/restore.
14. Optional OIDC adapter.
15. P1 storage/cache/vector/analytical adapters as individually justified.
16. Harness autonomy, security, failure, and production-readiness acceptance.

## 8. Testing and validation

- **Unit:** runtime state transitions, profile validation, adapter capability/error mapping, policy enforcement, resource limits, restart/reconciliation decisions.
- **Integration:** Docker create/start/stop/remove, health, logs, persistent mounts, Data Access Gateway, Secrets, Model Gateway, Workflow invocation, and each supported harness execution pattern.
- **Security:** non-root, no privileged defaults, filesystem/network isolation, secret confidentiality, identity separation, cross-harness data denial, runtime permission enforcement, policy/audit integrity, administrative separation, break-glass audit, incident containment.
- **Failure:** daemon interruption, host/application restart, container crash, failed provisioning, incomplete shutdown, expired lease, missing/corrupt image, resource exhaustion, failed restore.
- **Observability:** trace correlation, redaction, metrics completeness, usage attribution.
- **Backup:** restore database and artifact payloads together and verify references/digests.
- **Autonomy:** supported harness operations continue independently within bounded permissions and resources; central workflow service is not a universal runtime dependency.

## 9. Phase acceptance criteria

These criteria define required outcomes. Completion status and evidence are tracked only in [Milestones Task List](Milestones%20Task%20List.md); do not maintain duplicate progress checkboxes in this phase plan.


### Harness Runtime

- A validated installed harness component can create an independently identifiable harness instance.
- Runtime identity, permissions, and resource constraints are assigned explicitly.
- Docker adapter provisions, starts, inspects, supervises, and stops the runtime.
- Runtime states distinguish desired and observed state.
- Non-root/restricted container security defaults are enforced where supported.
- Filesystem and network isolation are enforced and tested.
- Secrets are delivered through controlled Security interfaces.
- CPU/memory/storage and supported resource limits are enforced.
- Persistent harness data survives container replacement.
- Data Plane access is mediated and authorized.
- Runtime health distinguishes process, container, application, dependency, readiness, and resource conditions; logs, metrics, and audit are available.
- Bounded restart policies prevent uncontrolled restart loops.
- Application/worker/host restart recovery and reconciliation work.
- Unknown runtime resources are not destructively removed without verified ownership.
- Unauthorized runtime operations are rejected.
- Required unit, integration, security, failure, and acceptance tests pass.

### Operational maturity

- OpenTelemetry traces/metrics and structured logs are available with sensitive values redacted.
- Usage events can be attributed to relevant organizations/resources/operations.
- Coordinated database/artifact backup and restore is demonstrated.
- Optional OIDC integration does not remove native local identity or local administrator recovery.
- Security policy versioning/rollback, audit integrity/availability, and emergency recovery procedures are validated.
- Security monitoring, incident records, and authorized containment/isolation actions are available.
- Sensitive administrative operations and break-glass access are separately controlled and audited.
- Development, self-hosted, and production security profiles are documented and validated.
- P1 vector and analytical capabilities, if included, preserve Data Plane and subsystem ownership boundaries.
- Harness autonomy is validated within explicit identity, permission, resource, and audit constraints.
- Operational and recovery runbooks are documented.

## 10. Risks and controls

| Risk | Control |
|---|---|
| Container treated as harness identity | Maintain distinct component, harness, runtime, and execution identities |
| Docker-specific coupling | Keep Docker details inside adapter; preserve OCI-compatible contract |
| Privileged runtime defaults | Secure defaults, explicit exceptions, and security tests |
| Persistent data lost on replacement | Data Plane-backed persistence and restore/replacement tests |
| Runtime state drift | Desired/observed reconciliation and verified ownership |
| Resource oversubscription | Resource Management owns allocation; runtime enforces limits |
| Autonomy becomes unbounded | Explicit bounded permissions, quotas, revocation, and audit |
| Optional services become mandatory | Keep OIDC, vector/analytical services, and external telemetry replaceable/optional; Phase 3 S3/Redis adapters remain optional and behind their existing contracts |
| Backup inconsistency | Coordinate metadata and artifact recovery; verify restored references |

## 11. Completion and handoff

Phase 5 is complete when a dependable single-node deployment can provision and supervise isolated harnesses, recover runtime state, preserve persistent data, enforce security boundaries, and demonstrate operational visibility and restore procedures.

**Handoff to Phase 6:** The platform now has a validated single-node operating model and stable contracts. Distributed infrastructure may be introduced only through approved P2 decisions and phase-specific plans; it must not weaken local-first operation or subsystem ownership.
