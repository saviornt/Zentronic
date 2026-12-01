# Zentronic Harness Runtime Specification

**Product:** Zentronic — An AI Harness Platform  
**Document ID:** Harness Runtime Specification  
**Version:** 0.1.0  
**Status:** Initial technical specification draft  
**Parent Specification:** Platform Architecture Baseline  
**Scope:** Harness instance provisioning, execution, runtime isolation, lifecycle supervision, resource allocation, configuration, health monitoring, communication, persistence, recovery, and runtime adapter management.

---

## 1. Purpose

This specification defines the runtime environment responsible for executing Zentronic harnesses.

A harness is an independently deployable operational unit that coordinates agents, models, MCP servers, workflows, connectors, data resources, and other authorized platform capabilities.

The Harness Runtime provides the infrastructure required to execute harness instances safely and reliably.

It defines:

- Harness instance provisioning.
- Runtime creation and configuration.
- Execution lifecycle management.
- Runtime isolation and security boundaries.
- CPU, memory, GPU, VRAM, storage, and network allocation.
- Runtime health and supervision.
- Harness configuration and secret access.
- Data and artifact access.
- Inter-harness communication.
- Runtime logging and observability.
- Shutdown, recovery, and restart behavior.
- Runtime adapter interfaces.
- Single-node and future distributed execution.

The runtime must support multiple harness instances, including multiple instances of the same published harness component.

The runtime must not assume that all harnesses use the same language, framework, model provider, or execution model.

## 2. Architectural position

Harness Management and Harness Runtime are distinct but coordinated responsibilities. Harness Management owns the harness definition, configuration, deployment intent, and operational governance of a harness instance. Harness Runtime owns runtime-instance provisioning, isolation, supervision, runtime health, runtime execution state, and recovery. The Universal Component System owns package installation and component lifecycle.

The Harness Runtime belongs to the Execution Plane of Zentronic and is responsible for executing installed harness instances under platform-governed conditions.

It interacts with several platform subsystems:

| Subsystem | Relationship |
|---|---|
| Component Management | Supplies validated, installed harness components and manages installation lifecycle |
| Identity | Supplies runtime identities and principal context |
| Authorization | Determines which operations and resources a harness may access |
| Security | Defines isolation, secrets, trust, and security enforcement |
| Data Plane | Provides authorized access to artifacts and persistent data |
| Model Management | Provides model deployments, profiles, and inference endpoints |
| Workflow Engine | Coordinates harness invocations and execution |
| MCP Management | Provides authorized tool and MCP access |
| Connector Management | Provides authorized external integrations |
| Resource Management | Provides resource allocation and scheduling |
| Observability | Collects runtime logs, metrics, and traces |
| Audit | Records security-sensitive and administrative operations |
| Metering | Records resource and service usage |

The runtime must interact with these subsystems through defined interfaces.

It must not directly manipulate their private persistence structures.

## 3. Core architectural principles

### 3.1 Independent harness instances

A harness instance must be an independently identifiable and manageable runtime unit.

Multiple instances may use the same component version while maintaining separate:

- Configuration.
- Runtime identity.
- Permissions.
- Resource allocations.
- Persistent data namespaces.
- Execution state.
- Runtime health.
- Lifecycle state.

An instance must not implicitly inherit another instance's private state or credentials.

### 3.2 Execution independence

A harness should be able to operate independently of central orchestration when its operation and dependencies permit.

The runtime must distinguish between:

- Local harness execution.
- Centrally coordinated execution.
- Event-triggered execution.
- Scheduled execution.
- Workflow-invoked execution.
- Long-running harness services.

A central orchestration outage must not automatically terminate unrelated, already-authorized harness workloads.

### 3.3 Explicit isolation

Every executable harness must have an explicit isolation profile.

Isolation must cover process execution, filesystem access, network access, secrets, resource limits, and platform communication.

A container alone is not considered a sufficient security boundary.

### 3.4 Runtime portability

Harnesses must not depend directly on Docker-specific APIs.

The runtime must use a replaceable execution adapter.

Docker is the proposed initial implementation. Other OCI-compatible runtimes may be introduced later.

### 3.5 Desired versus observed state

The platform must distinguish desired runtime state from observed runtime state.

For example, a harness instance may have a desired state of `running` while its observed state is `failed`.

The runtime supervisor reports actual execution conditions. The control plane determines the desired lifecycle state.

### 3.6 No implicit privilege escalation

A harness must not receive additional permissions simply because it executes within the Zentronic runtime.

Its access is determined by its runtime identity, granted permissions, and applicable policies.

### 3.7 Persistent state outside ephemeral execution

Harness persistent data must not depend on the continued existence of a runtime container.

Container replacement, restart, or upgrade must not silently delete persistent user data.

## 4. Terminology and entities

The following entities must remain distinct.

### 4.1 Harness component

A published component package representing a harness product and a specific version.

It defines the package metadata, runtime requirements, configuration schema, declared capabilities, requested permissions, and execution requirements.

### 4.2 Harness installation

A locally installed version of a harness component.

An installation represents the availability of a validated component package within a Zentronic deployment.

### 4.3 Harness instance

A configured operational instance of an installed harness component.

It has its own identity, configuration, permission grants, resource allocation, and desired lifecycle state.

### 4.4 Runtime instance

The concrete execution environment assigned to a harness instance.

It may be implemented using a container, process supervisor, or another supported runtime adapter.

A harness instance may have multiple runtime instances over time due to restart, replacement, or upgrade.

### 4.5 Execution

A particular operation performed by a harness instance.

An execution may be short-lived or long-running.

### 4.6 Runtime deployment

The placement and configuration of a runtime instance on a specific node or execution environment.

A single-node deployment initially maps to the local host.

Future distributed deployments may place runtime instances on other registered nodes.

### 4.7 Runtime profile

A reusable policy describing execution characteristics such as isolation, resource limits, networking, storage, and permitted runtime capabilities.

A runtime profile is not a permission grant by itself.

## 5. Harness runtime responsibilities

The Harness Runtime owns:

- Runtime instance creation.
- Runtime instance supervision.
- Runtime execution state.
- Runtime process and container management.
- Runtime health reporting.
- Resource enforcement integration.
- Runtime log collection.
- Runtime restart and recovery.
- Runtime termination.
- Runtime adapter management.
- Runtime-specific security enforcement.

The Harness Runtime does not own:

- Component publication.
- Component version approval.
- Component marketplace distribution.
- Component installation policy.
- User identity.
- Organization membership.
- Authorization policy definitions.
- Model artifact registration.
- Model deployment ownership.
- Workflow definitions.
- Workflow execution state.
- Shared artifact catalog ownership.
- Secret master-key management.
- Harness-internal agent definitions, agent sessions, task decomposition, or agent orchestration policy.

Those responsibilities belong to their respective subsystems or to the harness implementation.

### 5.1 Boundary between runtime supervision and harness-level orchestration

The Harness Runtime executes and supervises the harness as a workload. It is not the harness's internal agent orchestrator.

A harness may run an internal orchestration framework within its runtime, bundle or reference agent implementations, launch agent processes, delegate to authorized agent services, and maintain its own internal execution state. The Harness Runtime must provide the declared execution environment and enforce platform controls without assuming a particular agent framework or taking ownership of the harness's internal orchestration semantics.

The platform-level Workflow System coordinates harness invocations and cross-harness workflows. It interacts with a harness through the supported Harness Management and runtime invocation contracts. It may supply scoped inputs, execution identity, permission context, deadlines, cancellation requests, and correlation identifiers, and receive status and results. It must not need direct access to private agent sessions or internal task graphs.

The following state boundaries must remain distinct:

- Workflow execution state is owned by the Workflow System.
- Harness domain-operation and internal agent execution state is owned by the harness or its explicitly integrated agent service.
- Harness instance governance is owned by Harness Management.
- Runtime instance state and health are owned by Harness Runtime.
- Platform authorization and resource enforcement remain owned by their authoritative platform subsystems.

Runtime isolation, resource limits, granted permissions, secret access, network policy, and data access remain enforceable regardless of how many agents a harness launches or how it delegates work. Internal agent orchestration must not grant privileges beyond the harness's authorized execution context.

## 6. Harness execution model

The platform must support different harness execution patterns.

### 6.1 Long-running service harness

A harness that remains active to provide a persistent capability.

Examples include:

- Research harnesses.
- Monitoring harnesses.
- Persistent automation services.
- Interactive AI environments.

The runtime supervises the process and reports its health.

### 6.2 On-demand harness

A harness that starts when invoked and terminates after completing its work.

Examples include:

- Document processing.
- Data transformation.
- Research tasks.
- Scheduled reports.

The runtime must avoid retaining unnecessary resources after execution completes.

### 6.3 Workflow-invoked harness

A harness invoked as part of a workflow execution.

The workflow engine owns the orchestration state.

The harness runtime owns the actual harness execution.

The invocation must include a scoped execution context and correlation identifiers.

### 6.4 Scheduled harness

A harness activated by a scheduled trigger.

Scheduling ownership belongs to the workflow or scheduling subsystem.

The Harness Runtime receives and executes the authorized invocation.

### 6.5 Event-triggered harness

A harness activated in response to a platform or external event.

The event system and trigger subsystem determine delivery.

The runtime validates the invocation context and executes the operation.

### 6.6 Interactive harness

A harness that exposes a persistent or session-based interaction interface.

The runtime must support session lifecycle, scoped authentication, cancellation, timeouts, and resource limits.

Interactive execution must not expose unrestricted runtime control to clients.

## 7. Runtime lifecycle

The runtime must expose a defined lifecycle.

### 7.1 Desired states

Proposed desired states:

- `stopped`
- `running`
- `suspended`
- `removed`

These describe the target condition requested by the control plane or authorized administrator.

### 7.2 Observed states

Proposed observed states:

- `unprovisioned`
- `provisioning`
- `created`
- `starting`
- `running`
- `degraded`
- `stopping`
- `stopped`
- `suspended`
- `restarting`
- `failed`
- `unknown`
- `removed`

These describe the runtime's reported condition.

### 7.3 State transitions

The runtime supervisor must validate state transitions.

A typical startup sequence:

1. Receive an authorized start request.
2. Validate the harness instance.
3. Validate component compatibility.
4. Resolve configuration and secret references.
5. Validate resource allocation.
6. Prepare isolated runtime resources.
7. Prepare authorized storage access.
8. Prepare network policy.
9. Create the runtime instance.
10. Start the workload.
11. Perform startup health checks.
12. Report observed state.
13. Publish the runtime-ready event.

A typical shutdown sequence:

1. Receive an authorized stop request.
2. Stop accepting new invocations.
3. Request graceful workload shutdown.
4. Allow a configured grace period.
5. Terminate remaining processes if necessary.
6. Release runtime resources.
7. Persist final runtime state.
8. Report observed state.
9. Publish the runtime-stopped event.

### 7.4 State ownership

The Component Management subsystem owns installation and component lifecycle governance.

The Harness Runtime owns runtime instance state.

The Harness Management service coordinates the relationship between the harness instance and its runtime.

The runtime must not independently mark an uninstalled component as installed or override a component's authorization state.

## 8. Runtime provisioning

### 8.1 Provisioning inputs

Runtime provisioning requires:

- Harness instance identifier.
- Component identifier.
- Exact component version.
- Runtime configuration.
- Runtime profile.
- Granted permissions.
- Resource allocation.
- Storage references.
- Secret references.
- Network policy.
- Execution identity.
- Node or placement requirements.

All inputs must be validated before execution.

### 8.2 Runtime provisioning sequence

1. Validate the harness instance registration.
2. Verify installation and artifact integrity.
3. Verify component compatibility.
4. Resolve the runtime adapter.
5. Resolve the runtime image or execution package.
6. Validate the runtime profile.
7. Request or verify resource allocation.
8. Provision isolated storage access.
9. Provision scoped secrets.
10. Apply network restrictions.
11. Create the runtime instance.
12. Record runtime metadata.
13. Perform initial health validation.

Provisioning must be idempotent where possible.

Repeated provisioning requests for the same desired instance must not create uncontrolled duplicate runtime instances.

### 8.3 Runtime image handling

Container-based harnesses must reference immutable or digest-pinned images.

The runtime must verify image integrity and provenance according to platform security policy.

Images must not be modified silently after validation.

### 8.4 Provisioning failure

Failed provisioning must leave the platform in a recoverable state.

Partially created resources must be identified and cleaned up.

Provisioning errors must be recorded with sufficient information for troubleshooting without exposing secrets.

## 9. Runtime isolation and security

Runtime isolation is a mandatory part of the Harness Runtime.

### 9.1 Process isolation

The runtime must support isolated execution for untrusted or third-party harnesses.

Processes must not execute with unrestricted host privileges.

### 9.2 Container security

The initial Docker runtime should enforce the following where compatible with the workload:

- Non-root user.
- Dropped Linux capabilities.
- No privileged container mode.
- Read-only root filesystem where possible.
- Restricted writable mounts.
- Seccomp restrictions.
- AppArmor or equivalent mandatory access controls where available.
- Explicit CPU and memory limits.
- Process count limits.
- Restricted device access.
- No host Docker socket access.
- No unrestricted host namespace access.

Security exceptions must be explicit, reviewed, and auditable.

### 9.3 Filesystem isolation

Each runtime instance must have a controlled filesystem view.

It must not receive unrestricted access to:

- Host filesystem.
- Other harness private storage.
- Platform configuration.
- Database files.
- Secret storage.
- Other runtime instances' writable directories.

Temporary storage must have an explicit lifecycle.

Persistent data must be provided through governed storage interfaces or explicitly authorized volumes.

### 9.4 Network isolation

Network access must be explicitly controlled.

The platform should support:

- No-network profiles.
- Restricted outbound access.
- Approved service access.
- Controlled inter-harness communication.
- Explicit inbound exposure.
- Rate and connection limits where supported.

A harness must not gain unrestricted network access simply because it requires one external connector.

### 9.5 Runtime identity

Each harness instance must receive a distinct runtime identity.

The identity must be associated with:

- Component identity.
- Harness instance identity.
- Organization.
- Runtime instance.
- Applicable permissions.
- Execution context.

The runtime identity must not be equivalent to the administrator's identity.

### 9.6 Secret injection

Secrets must be obtained through the Secrets subsystem.

Secret values must not be embedded in images or manifests.

The runtime should use short-lived references or controlled secret delivery mechanisms.

Secrets must not be exposed through environment inspection, logs, diagnostics, or unauthorized process interfaces.

### 9.7 Security enforcement

Security must be enforced by the runtime and supporting platform services.

A harness declaration or prompt must not override runtime security settings.

The platform must support security profiles appropriate to trusted first-party and untrusted third-party components.

## 10. Resource management

The runtime must enforce resource limits and report actual consumption.

### 10.1 CPU

CPU allocation must support:

- Requested CPU capacity.
- Maximum CPU limits.
- CPU shares or scheduling weight where supported.
- Runtime usage reporting.

### 10.2 Memory

Memory allocation must support:

- Requested memory.
- Hard memory limits.
- Memory usage monitoring.
- Out-of-memory detection.
- Controlled restart or failure behavior.

### 10.3 GPU and VRAM

GPU access must be explicitly granted.

The runtime must support:

- Device visibility restrictions.
- GPU resource requirements.
- VRAM requirement declarations.
- GPU usage reporting where available.
- GPU device assignment.
- Compatibility validation.

The platform must not assume that GPU memory can be partitioned safely or precisely on every device.

### 10.4 Storage

Each harness instance must have explicit storage allocations.

The runtime must distinguish:

- Temporary runtime storage.
- Persistent harness data.
- Shared authorized artifacts.
- Cached artifacts.
- Logs and diagnostic output.

Storage quotas and cleanup behavior must be defined.

### 10.5 Network resources

The runtime should monitor network traffic and connection use where supported.

Future resource policies may impose bandwidth, connection, and request limits.

### 10.6 Resource enforcement

The Resource Management subsystem owns allocation decisions and scheduling policy.

The Harness Runtime enforces the assigned limits through its execution adapter and reports actual usage.

The runtime must not independently allocate unlimited resources.

## 11. Runtime profiles

The platform must support reusable runtime profiles.

A profile describes execution constraints and defaults.

Proposed profile categories:

| Profile | Intended use |
|---|---|
| `restricted` | Untrusted or third-party harnesses with minimal access |
| `standard` | Ordinary first-party harness execution |
| `compute` | CPU-intensive workloads |
| `gpu` | GPU-enabled workloads |
| `interactive` | Session-oriented workloads |
| `isolated` | Strict network and filesystem isolation |
| `custom` | Explicitly configured advanced runtime |

Profiles must be versioned.

A profile is not a substitute for per-instance authorization or resource allocation.

Runtime profile changes must be evaluated against existing instances before being applied.

## 12. Harness configuration

The runtime must receive validated configuration for each harness instance.

Configuration sources may include:

- Component defaults.
- Organization settings.
- Harness instance settings.
- Execution-specific input.
- Authorized runtime overrides.

The effective configuration must be validated against the component's configuration schema.

The runtime must distinguish ordinary configuration from secret references.

### 12.1 Configuration versioning

The runtime should record the configuration version or digest used by each execution.

Changes to configuration must have defined application behavior.

Long-running harnesses must not receive arbitrary configuration mutations without a controlled reload or restart process.

### 12.2 Configuration isolation

One harness instance must not access another instance's private configuration.

Runtime configuration must not expose unrelated platform secrets.

## 13. Storage and data access

Harnesses must access data through the Data Plane or explicitly authorized runtime storage interfaces.

### 13.1 Persistent harness storage

Each harness instance may have a private persistent namespace.

The namespace must remain independent of the runtime container lifecycle.

Removing or replacing a runtime must not automatically remove persistent harness data.

### 13.2 Shared artifacts

Harnesses may access shared artifacts when authorized.

Examples include:

- Model artifacts.
- Datasets.
- Component resources.
- Generated files.
- Workflow outputs.

Shared access must use scoped references and Data Access Gateway policies.

### 13.3 Temporary storage

Temporary files must have explicit retention and cleanup policies.

The runtime must be able to clean up abandoned temporary storage following failed execution.

### 13.4 Data isolation

A harness must not gain access to another harness's persistent namespace by guessing a storage path or identifier.

Data access must be authorized independently of runtime placement.

## 14. Harness communication

The platform must support controlled communication between harnesses and other components.

### 14.1 Supported communication mechanisms

- Platform APIs.
- Workflow invocations.
- Authorized events.
- MCP.
- Connector interfaces.
- Model Gateway.
- Data Access Gateway.
- Explicitly registered runtime endpoints.

### 14.2 Direct communication

Direct harness-to-harness communication may be supported where required.

It must use authenticated identities and authorized service discovery.

Direct network access must not become an alternative to platform authorization.

### 14.3 Runtime endpoint registration

A harness that exposes a service must register its endpoint with the platform.

The platform must control endpoint visibility and access.

Unregistered container ports must not be exposed automatically.

### 14.4 Communication context

Cross-component operations should carry:

- Principal identity.
- Organization context.
- Source component.
- Source instance.
- Target resource.
- Correlation identifier.
- Delegated authorization context.

Credentials must not be passed as unrestricted bearer secrets between harnesses.

## 15. Health monitoring and supervision

The runtime must continuously monitor long-running workloads.

### 15.1 Health categories

The runtime should distinguish:

- Process health.
- Container health.
- Application health.
- Dependency health.
- Readiness.
- Runtime resource health.

A running process does not necessarily indicate a healthy harness.

### 15.2 Health checks

Harnesses may provide health-check definitions through their component manifest.

Supported checks may include:

- Process existence.
- HTTP health endpoint.
- TCP connectivity.
- Command execution.
- Application-specific checks.

Health checks must have bounded execution time and resource usage.

### 15.3 Degraded state

A harness may be running but degraded.

Examples:

- An optional model endpoint is unavailable.
- A nonessential connector has failed.
- Resource pressure is high.
- A dependency is intermittently unavailable.

The runtime must report degraded conditions without automatically treating every dependency failure as total process failure.

### 15.4 Restart policies

The platform must support explicit restart policies.

Proposed options:

- `never`
- `on_failure`
- `always`
- `unless_stopped`

Restart policies must include limits, backoff, and failure reporting.

Unbounded rapid restart loops are prohibited.

### 15.5 Runtime supervision

The runtime supervisor must track:

- Runtime instance identity.
- Process or container identity.
- Start time.
- Last health check.
- Restart count.
- Exit status.
- Resource usage.
- Failure reason.

## 16. Execution management

The runtime must support short-lived and long-running harness operations.

### 16.1 Execution identity

Every harness execution must have a unique execution identifier.

Execution records should include:

- Harness instance.
- Component version.
- Runtime instance.
- Initiating principal.
- Organization.
- Invocation type.
- Configuration version.
- Input reference.
- Output reference.
- Start and completion times.
- Execution status.

### 16.2 Execution states

Proposed execution states:

- `created`
- `queued`
- `starting`
- `running`
- `waiting`
- `completed`
- `failed`
- `cancel_requested`
- `cancelled`
- `timed_out`
- `interrupted`

The Workflow Engine may maintain its own execution states.

The runtime must not substitute runtime execution state for workflow execution state.

### 16.3 Timeouts

Execution timeouts must be explicit.

A timeout must not imply that an external operation definitely did not complete.

The runtime must report timeout and termination behavior accurately.

### 16.4 Cancellation

Cancellation must be cooperative where possible.

The runtime should first request graceful termination.

After the configured grace period, it may terminate the process.

Cancellation does not reverse external side effects.

### 16.5 Concurrency

The runtime must support configurable concurrency limits per harness instance and per organization.

Concurrency must account for available CPU, memory, GPU, and other constrained resources.

## 17. Runtime adapter architecture

The Harness Runtime must use a replaceable adapter interface.

### 17.1 Initial Docker adapter

Docker is the proposed initial implementation.

The adapter must support:

- Image inspection.
- Image verification.
- Container creation.
- Container start.
- Container stop.
- Container removal.
- Container inspection.
- Resource configuration.
- Health inspection.
- Log retrieval.
- Runtime event monitoring.

The Docker adapter must not expose Docker-specific objects to subsystem domain services.

### 17.2 Adapter interface

A proposed conceptual interface:

```python
from typing import Protocol


class RuntimeAdapter(Protocol):
    async def create_instance(
        self,
        specification: "RuntimeSpecification",
    ) -> "RuntimeHandle":
        ...

    async def start_instance(
        self,
        handle: "RuntimeHandle",
    ) -> None:
        ...

    async def stop_instance(
        self,
        handle: "RuntimeHandle",
        *,
        timeout_seconds: int,
    ) -> None:
        ...

    async def remove_instance(
        self,
        handle: "RuntimeHandle",
    ) -> None:
        ...

    async def inspect_instance(
        self,
        handle: "RuntimeHandle",
    ) -> "RuntimeObservation":
        ...

    async def get_logs(
        self,
        handle: "RuntimeHandle",
    ) -> "RuntimeLogStream":
        ...
```

This is a proposed interface, not an existing Zentronic API.

The final interface must account for:

- Adapter capability discovery.
- Runtime operation timeouts.
- Idempotency.
- Cancellation.
- Error normalization.
- Runtime-specific feature limitations.
- Health and resource observations.

### 17.3 Future adapters

Potential future implementations:

- Podman.
- Kubernetes.
- Other OCI-compatible runtimes.
- Restricted process execution for trusted local workloads.

These adapters are deferred.

A future adapter must implement the same platform-level execution contract or explicitly declare unsupported capabilities.

## 18. Runtime persistence

The runtime must persist enough state to recover from process and host restarts.

### 18.1 Runtime records

Candidate records include:

- Harness instance reference.
- Runtime instance identifier.
- Runtime adapter.
- Runtime deployment.
- Runtime profile.
- Desired state.
- Observed state.
- Process or container identifier.
- Resource allocation reference.
- Configuration version.
- Runtime timestamps.
- Last health status.
- Restart count.
- Failure information.

### 18.2 Execution records

Execution persistence should include:

- Execution identity.
- Harness instance identity.
- Invocation metadata.
- Execution state.
- Input and output references.
- Timestamps.
- Failure details.
- Resource usage summary.

### 18.3 State authority

The Harness Runtime owns runtime observations and runtime instance state.

The Component Management subsystem owns installation state.

The Workflow Engine owns workflow state.

The Resource Management subsystem owns resource allocation decisions.

No subsystem may overwrite another subsystem's authoritative state.

## 19. Recovery and reconciliation

The runtime must recover from application, worker, and host failures.

### 19.1 Startup reconciliation

On startup, the runtime supervisor must compare:

- Persisted desired state.
- Persisted observed state.
- Actual runtime adapter state.

It must identify:

- Orphaned runtime instances.
- Missing runtime instances.
- Unexpectedly running instances.
- Expired execution leases.
- Incomplete provisioning.
- Incomplete shutdown.
- Resource allocation mismatches.

### 19.2 Reconciliation behavior

Reconciliation must be deterministic and policy-driven.

The runtime must not automatically delete an unknown container merely because it exists.

Ownership must be verified using registered runtime metadata and identifiers.

### 19.3 Crash recovery

If the application crashes while a harness is running, the platform must recover its observed state.

Long-running workloads may continue if the underlying runtime remains operational.

The control plane must be able to reconnect to and supervise existing runtime instances.

### 19.4 Failed recovery

Unrecoverable runtime state must be reported as failed or unknown.

The platform must preserve diagnostic information and avoid repeated destructive recovery attempts.

## 20. Upgrade and replacement behavior

Harness upgrades are governed by Component Management.

The runtime executes the resulting replacement or restart operation.

### 20.1 Upgrade preparation

Before replacing a runtime instance, the platform must:

- Validate the new component version.
- Check runtime compatibility.
- Validate configuration migration requirements.
- Verify resource availability.
- Review changed permissions.
- Protect persistent data.
- Establish a recovery strategy.

### 20.2 Replacement strategies

The platform may support:

- Stop-and-replace.
- Rolling replacement.
- Blue-green replacement.

The initial implementation should support stop-and-replace.

Other strategies may be introduced where runtime and storage capabilities allow.

### 20.3 Rollback

Rollback must restore the prior executable component version and compatible configuration.

Persistent data migrations may prevent full rollback.

Such migrations must be explicitly documented and backed up where necessary.

## 21. Runtime logging and observability

The runtime must expose operational telemetry.

### 21.1 Logs

The platform must support:

- Standard output collection.
- Standard error collection.
- Structured runtime events.
- Execution-specific log correlation.
- Log retention policies.

Logs must be redacted where sensitive values may appear.

### 21.2 Metrics

Candidate metrics include:

- Running harness instances.
- Runtime start duration.
- Runtime stop duration.
- Restart count.
- Health failures.
- CPU consumption.
- Memory consumption.
- GPU consumption.
- VRAM usage where available.
- Storage consumption.
- Network activity.
- Execution duration.
- Execution failures.
- Runtime adapter errors.

### 21.3 Tracing

Runtime operations should use distributed trace context where applicable.

Trace context must be propagated across authorized workflow, model, MCP, connector, and data access operations.

### 21.4 Audit and metering

Security-sensitive runtime operations must produce audit events.

Resource usage must be reported to Metering.

Runtime telemetry and billing records are separate concerns.

## 22. Multi-node execution readiness

The initial implementation targets one machine.

However, the runtime contract must preserve future distributed execution.

### 22.1 Node identity

A future execution node must have a stable node identity and registration state.

### 22.2 Placement

Runtime placement must be based on:

- Resource availability.
- Hardware compatibility.
- Runtime capabilities.
- Organization and isolation constraints.
- Data locality.
- Node health.
- Scheduling policy.

### 22.3 Node disconnection

A disconnected node must not automatically cause running workloads to be considered terminated.

The platform must distinguish:

- Node unreachable.
- Runtime unknown.
- Runtime stopped.
- Runtime failed.

### 22.4 Artifact availability

Runtime placement must account for artifact availability and authorized data access.

The runtime must not assume every node has every model or component artifact cached locally.

### 22.5 Deferred implementation

Node registration, distributed placement, cross-node migration, and cluster-wide scheduling are not required for the first implementation.

## 23. Runtime API and internal operations

The public API distinction between harness management and runtime-instance operations is defined in the Platform Backend API Specification (Document 10). This specification owns runtime behavior and state semantics; it does not independently establish a competing public REST namespace.

The runtime should expose internal service interfaces for:

- Provisioning.
- Starting.
- Stopping.
- Restarting.
- Suspending.
- Resuming.
- Inspecting.
- Health reporting.
- Log retrieval.
- Resource usage.
- Reconciliation.
- Runtime removal.

These operations must be authenticated and authorized.

External REST endpoints and their schemas are defined by the Platform Backend API Specification (Document 10).

Runtime operations must not expose unrestricted container engine controls to ordinary API consumers.

## 24. Initial implementation package structure

The proposed package structure is:

```text
subsystems/
└── harnesses/
    ├── __init__.py
    ├── module.py
    │
    ├── domain/
    │   ├── entities.py
    │   ├── states.py
    │   ├── events.py
    │   ├── exceptions.py
    │   └── value_objects.py
    │
    ├── schemas/
    │   ├── runtime.py
    │   ├── instance.py
    │   ├── execution.py
    │   └── profiles.py
    │
    ├── services/
    │   ├── harness_service.py
    │   ├── runtime_service.py
    │   ├── supervisor.py
    │   ├── provisioning.py
    │   ├── health.py
    │   ├── reconciliation.py
    │   └── recovery.py
    │
    ├── repositories/
    │   ├── interfaces.py
    │   └── postgres.py
    │
    ├── adapters/
    │   ├── interfaces.py
    │   └── docker/
    │       ├── adapter.py
    │       ├── models.py
    │       └── errors.py
    │
    ├── security/
    │   ├── isolation.py
    │   ├── networking.py
    │   └── permissions.py
    │
    ├── resources/
    │   ├── allocation.py
    │   └── monitoring.py
    │
    ├── api/
    │   └── router.py
    │
    └── tests/
```

This structure is illustrative and should be refined alongside the Platform Foundation Implementation Specification.

## 25. Testing requirements

### 25.1 Unit tests

Test:

- Lifecycle transition validation.
- Runtime state reconciliation.
- Runtime profile validation.
- Resource limit validation.
- Restart policies.
- Execution cancellation.
- Runtime adapter error normalization.

### 25.2 Integration tests

Test:

- Docker adapter provisioning.
- Runtime start and stop.
- Health checks.
- Filesystem isolation.
- Network restrictions.
- Resource limits.
- Log collection.
- Persistent storage behavior.
- Runtime recovery after application restart.

### 25.3 Security tests

Test that:

- Non-root execution is enforced where required.
- Privileged execution is rejected by default.
- Unauthorized filesystem access is blocked.
- Secret values are not exposed.
- Runtime identities cannot impersonate other instances.
- Unauthorized network access is denied.
- Container escape-sensitive configuration is not enabled by default.
- A harness cannot access another harness's private data.

### 25.4 Failure tests

Test:

- Runtime process crash.
- Container termination.
- Docker daemon interruption.
- Application restart.
- Host restart.
- Failed provisioning.
- Incomplete shutdown.
- Expired leases.
- Resource exhaustion.
- Missing image.
- Corrupted artifact.
- Unavailable dependency.

### 25.5 Acceptance tests

A successful initial runtime implementation must demonstrate:

1. Install a validated harness component.
2. Create an independently identifiable harness instance.
3. Configure the instance.
4. Assign a runtime identity.
5. Assign permissions.
6. Allocate CPU and memory.
7. Provision an isolated runtime.
8. Start and supervise the harness.
9. Execute an authorized invocation.
10. Access authorized data.
11. Report logs, metrics, and health.
12. Stop the harness gracefully.
13. Restart the platform and reconcile runtime state.
14. Replace the runtime without losing persistent data.
15. Reject unauthorized runtime operations.

## 26. Implementation phases

### Phase 1 — Runtime contracts

- Runtime domain entities.
- Runtime states.
- Runtime adapter interface.
- Runtime profile model.
- Harness instance integration.
- Runtime persistence contracts.

### Phase 2 — Docker execution

- Docker adapter.
- Container provisioning.
- Container lifecycle.
- Resource limits.
- Runtime inspection.
- Log collection.

### Phase 3 — Runtime security

- Runtime identity integration.
- Isolation profiles.
- Filesystem restrictions.
- Network restrictions.
- Secret delivery.
- Authorization integration.

### Phase 4 — Supervision and recovery

- Health checks.
- Restart policies.
- Runtime supervisor.
- Startup reconciliation.
- Crash recovery.
- Runtime cleanup.

### Phase 5 — Platform integration

- Workflow invocation.
- Model Gateway integration.
- MCP integration.
- Data Plane access.
- Resource Management integration.
- Metering and audit integration.

### Phase 6 — Advanced execution

- GPU scheduling.
- Interactive runtime sessions.
- Multiple runtime adapters.
- Distributed node placement.
- Advanced deployment and replacement strategies.

## 27. Open implementation decisions

The following implementation details remain open. They do not reopen the OCI-compatible runtime boundary or the initial Docker/Compose direction selected by TADR-024 through TADR-026.

1. Which harness categories, if any, may use a trusted local-process adapter, and the security profile required for that mode.
2. Exact runtime adapter interface and capability discovery mechanism within the OCI-compatible abstraction.
3. Initial Docker SDK or API integration approach and version compatibility.
4. Whether each harness instance receives a dedicated container or may use shared runtime processes.
5. Initial networking architecture and service discovery.
6. Initial persistent storage mount and Data Access Gateway integration.
7. Secret delivery mechanism and key-management requirements.
8. Initial GPU allocation and device visibility mechanism.
9. Health-check manifest contract.
10. Runtime identity and credential rotation behavior.
11. Restart and failure policy defaults.
12. Maximum runtime provisioning and shutdown timeouts.
13. Log retention and resource usage reporting intervals.
14. Whether interactive sessions require a separate gateway.
15. Runtime reconciliation behavior during prolonged control-plane outages.
16. Initial runtime execution concurrency model.

Material changes to the selected runtime abstraction or initial runtime platform must be recorded in the Technical Architecture Decision Register. Adapter method details and other implementation refinements may be recorded as linked implementation ADRs.

## 28. Definition of completion

The initial Harness Runtime is considered complete when Zentronic can:

- Provision a harness instance from a validated installed component.
- Create an isolated runtime using the selected adapter.
- Assign a unique runtime identity.
- Apply explicit permissions and resource constraints.
- Start, supervise, inspect, and stop the runtime.
- Execute authorized harness operations.
- Access approved data and model endpoints.
- Enforce filesystem and network isolation.
- Report runtime health and resource usage.
- Recover runtime state after application restart.
- Preserve persistent data across runtime replacement.
- Record security-sensitive operations.
- Reject unauthorized runtime operations.

The implementation must pass the required unit, integration, architecture, security, failure, and acceptance tests.

## 29. Governing contract boundaries

1. Harness component identity is distinct from harness instance identity.
2. Harness instance identity is distinct from runtime instance identity.
3. Installation lifecycle is distinct from runtime lifecycle.
4. Desired state is distinct from observed state.
5. Runtime execution is distinct from workflow orchestration.
6. Runtime identity is distinct from user identity.
7. Requested permissions are distinct from granted permissions.
8. Runtime resource allocation is distinct from actual resource consumption.
9. Persistent harness data is distinct from ephemeral runtime storage.
10. Runtime health is distinct from application readiness.
11. Runtime termination is distinct from rollback of external operations.
12. Runtime adapter implementation is distinct from the platform runtime contract.

## 30. Adversarial workload containment obligations

Apply SEC-P01–P19 and Security section 30 upon ratification. Managed runtimes
MUST enforce identity, bounded delegation, non-root execution, restricted mounts,
system calls, resource limits, default-deny egress and brokered protected
operations outside the workload. No host management socket or application
database credentials. Evaluate hardened containers, gVisor, Kata and microVMs
against workload risk; do not equate ordinary containers with hostile-code
containment. Quarantine and termination must not depend on agent cooperation.
Unmanaged integrations receive bounded platform authority, not claimed host
containment. Preserve harness ownership of internal agent coordination.

Apply Security section 30.5 to any oversight access: require explicit scoped
policy authorization, preserve ownership and tenant boundaries, audit privileged
access and deny implicit delegation. Unsupported oversight paths fail closed.


## Security ratification alignment

Runtime owns observed quarantine and termination state, enforces Security-authorized deny-all containment outside the harness, and reports failure or incomplete isolation. See Security §30.6.
