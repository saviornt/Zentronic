# Universal Component Specification

**Product:** Zentronic — An AI Harness Platform  
**Document ID:** Universal Component Specification  
**Version:** 0.1.0  
**Status:** Initial technical specification draft  
**Parent Specification:** Platform Architecture Specification  
**Scope:** Universal component packaging, discovery, installation, configuration, dependencies, capabilities, and lifecycle management.

---

## 1. Purpose

The Universal Component System defines how functionality is packaged, distributed, discovered, installed, configured, executed, and managed within Zentronic.

It provides a standardized extension architecture that allows first-party and third-party developers to introduce new functionality without modifying the platform's core implementation.

All installable components must use a common metadata and management contract while retaining category-specific behavior.

The component system must support both executable and non-executable components.

## 2. Component Categories

Initial component categories:

| Kind | Description | Execution requirement |
|---|---|---|
| Harness | Complete operational AI system | Yes |
| Agent | Specialized AI worker | Usually |
| MCP Server | Tool and resource provider | Yes |
| Skill | Reusable knowledge and procedures | Not inherently |
| Workflow | Orchestration definition | Through workflow runtime |
| Connector | External system integration | Depends on implementation |
| Model | Model artifact and associated metadata | Through model runtime |
| Evaluator | Testing and assessment functionality | Depends on implementation |
| Data Package | Dataset, schema, or reference collection | No |

The architecture must support additional categories without requiring modifications to the universal package contract.

## 3. Universal Component Identity

Every component must have a globally unique, stable identifier.

Proposed identifier format:

`publisher.component-name`

Examples:

- `zentronic.research-harness`
- `zentronic.workflow-engine`
- `community.web-research-mcp`
- `publisher.financial-analysis`
- `publisher.research-methodology`

Component identifiers must remain stable across versions.

A component must never be identified exclusively by its display name.

## 4. Universal Component Manifest

Every component must provide a validated manifest.

The manifest contains a common metadata envelope and a category-specific specification.

Proposed initial structure:

```yaml
api_version: zentronic.io/v1
kind: Harness

metadata:
  id: example.research-harness
  name: Research Harness
  version: 1.0.0
  publisher: example
  description: Specialized research system

  license:
    identifier: Apache-2.0

  compatibility:
    platform:
      minimum: 0.1.0

spec:
  runtime:
    type: container
    image: registry.example/research:1.0.0

  dependencies:
    components: []
    services: []
    capabilities: []

  capabilities:
    provides:
      - research.execute
      - research.report

  permissions:
    requested:
      - model.invoke
      - dataset.read

  resources:
    cpu:
      minimum: 1
      recommended: 2
    memory:
      minimum: 2Gi
      recommended: 4Gi

  storage:
    private:
      - research-state
      - research-artifacts

  configuration:
    schema: config.schema.json

  lifecycle:
    healthcheck:
      type: http
      path: /health
```

This is a proposed schema. The final schema must be defined using versioned Pydantic models and published JSON Schema.

Category-specific schemas must extend the common manifest without redefining common fields.

## 5. Package Structure

A component package should contain:

```text
research-harness/
├── component.yaml
├── README.md
├── LICENSE
├── CHANGELOG.md
├── config.schema.json
├── dependencies.lock
├── src/
├── resources/
├── tests/
├── documentation/
└── artifacts/
```

The actual contents depend on the component category.

For example, a Skill package may contain Markdown instructions, structured metadata, and supporting resources without requiring a container image.

A Model package may reference large artifacts stored in the model artifact registry rather than embedding weights inside a conventional component archive.

## 6. Component Registry

The Component Registry maintains the authoritative records of components known to a platform installation.

It must support:

- Component registration.
- Component identity.
- Version discovery.
- Publisher information.
- Component category.
- Manifest metadata.
- Compatibility information.
- Dependency information.
- Artifact references.
- Installation state.
- Trust and signature status.

The registry must distinguish between:

1. Components available in a marketplace.
2. Components registered with the installation.
3. Components installed locally.
4. Components actively running.
5. Components available through private registries.

Marketplace discovery must not automatically install or execute a component.

## 7. Dependency Resolution

Components may declare dependencies on other components, services, capabilities, and runtime features.

The dependency resolver must:

- Identify required dependencies.
- Resolve compatible versions.
- Detect dependency conflicts.
- Detect circular dependencies.
- Validate platform compatibility.
- Identify unavailable dependencies.
- Produce an installation plan.
- Identify required permissions.
- Identify required infrastructure resources.

Dependencies must support explicit version constraints.

The resolver must not silently replace an installed dependency with an incompatible version.

Installation plans must be inspectable before execution.

## 8. Capability System

Components must declare the capabilities they provide and the capabilities they require.

Capabilities represent functionality, not authorization.

Examples:

- `research.execute`
- `research.report`
- `model.invoke`
- `dataset.read`
- `market-data.read`
- `workflow.execute`
- `repository.read`

Capability declarations allow the platform to discover functionality without understanding component internals.

The platform must distinguish:

- Capability declaration.
- Capability discovery.
- Capability invocation.
- Authorization to invoke.

Declaring a capability does not grant permission to use it.

## 9. Installation Lifecycle

The Component Manager must implement a standardized installation process.

Proposed sequence:

1. Resolve component identity.
2. Retrieve manifest.
3. Validate manifest schema.
4. Verify publisher and artifact provenance.
5. Verify artifact integrity.
6. Resolve dependencies.
7. Validate platform compatibility.
8. Calculate resource requirements.
9. Display requested permissions.
10. Obtain required authorization.
11. Retrieve artifacts.
12. Provision required resources.
13. Install component.
14. Register component capabilities.
15. Configure component.
16. Execute applicable health checks.
17. Mark installation successful.

Installation must be transactional where practical.

A failed installation must not leave an installation in an inconsistent or partially registered state.

## 10. Component Lifecycle

The universal lifecycle model must support:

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

Not every category requires every state.

For example, a Skill does not need a running state. The universal lifecycle describes component registration, validation, installation, configuration, and operational status where applicable; it does not require every component to be an executable process.

The installation sequence above is a process, not a list of additional lifecycle states. Provisioning may occur as an installation step or as a category-specific runtime operation; it is not a universal component state.

Harness instance and runtime-instance states are owned by Harness Management and Harness Runtime respectively, as defined by the Architecture Baseline and Harness Runtime Specification. Category-specific lifecycle adapters must map the universal lifecycle to the behavior of the component without taking ownership of another subsystem's state.

The platform must distinguish desired state from observed state.

## 11. Configuration

Components must provide validated configuration schemas.

Configuration must support:

- Defaults.
- Required fields.
- Optional fields.
- Secret references.
- Environment-specific values.
- Runtime configuration.
- Configuration versioning.

Secrets must never be embedded directly in component manifests or public marketplace artifacts.

Configuration must be validated before installation or runtime activation.

## 12. Resource Requirements

Components may declare:

- CPU requirements.
- Memory requirements.
- GPU requirements.
- VRAM requirements.
- Storage requirements.
- Network requirements.
- Runtime requirements.

The scheduler and resource manager must evaluate these requirements against available infrastructure.

The platform must distinguish minimum requirements from recommended requirements.

A component must not receive unlimited resources simply because it requests them.

## 13. Component Communication

Components must communicate through supported platform interfaces.

Supported communication mechanisms include:

- Versioned REST APIs.
- Event contracts.
- Platform SDK interfaces.
- MCP.
- Workflow invocation.
- Authorized data-plane access.

Components must not depend on another component's private implementation details.

Direct access to another component's internal database is prohibited unless explicitly established as a supported integration contract.

## 14. Updates and Rollbacks

Component versions must be immutable after publication.

The Update Manager must support:

- Update discovery.
- Compatibility checks.
- Dependency re-resolution.
- Permission change detection.
- Update planning.
- Backup of required persistent state.
- Update execution.
- Health verification.
- Rollback.

Updates must not silently expand permissions.

Any newly requested permission must be evaluated and approved separately.

Persistent data migrations must be versioned and recoverable where practical.

## 15. Removal

Removing a component must distinguish between:

- Removing the installed runtime.
- Removing component configuration.
- Removing component-owned persistent data.
- Removing cached artifacts.
- Revoking component credentials.
- Removing component registrations.

Persistent data must not be deleted implicitly unless the user has explicitly authorized deletion under the applicable retention policy.

Dependencies still required by other components must not be removed without a dependency resolution decision.

## 16. Third-Party Publishing

The publishing system must support:

- Publisher registration.
- Publisher verification.
- Package submission.
- Manifest validation.
- Artifact scanning.
- Signature verification.
- Version publication.
- Documentation.
- Pricing metadata.
- Release management.

Third-party components must be treated as untrusted until they pass the applicable validation and trust checks.

## 17. Compatibility

Compatibility must be declared across:

- Platform API versions.
- Component specification versions.
- Runtime types.
- Required platform services.
- Hardware requirements.
- Dependency versions.

The platform must reject incompatible packages or clearly identify unsupported features.

Backward compatibility must be maintained for published component contracts according to the platform's versioning policy.

## 18. Observability

The Component Manager must expose:

- Installation history.
- Lifecycle transitions.
- Component health.
- Dependency state.
- Runtime state.
- Resource consumption.
- Configuration changes.
- Update history.
- Errors.
- Relevant audit events.

Every component instance must have a unique instance identifier separate from its package identifier.

## 19. Required Interfaces

The component system must provide interfaces for:

- Component registration.
- Component discovery.
- Manifest validation.
- Dependency resolution.
- Installation planning.
- Installation execution.
- Configuration.
- Lifecycle management.
- Capability registration.
- Health reporting.
- Updates.
- Rollback.
- Removal.

All interfaces must be versioned.

## 20. Acceptance Criteria

The Universal Component System is considered functional when:

1. A developer can create a component independently of the Zentronic repository.
2. The component can be packaged and validated.
3. The platform can discover the component.
4. The platform can resolve its dependencies.
5. The platform can display requested permissions.
6. The component can be installed without modifying platform source code.
7. The platform can configure and manage its lifecycle.
8. Capabilities can be discovered and authorized.
9. The component can be updated and rolled back.
10. The component can be removed without accidentally deleting unrelated resources.
11. Private and public registries can both be used.
12. The component can operate in supported self-hosted and cloud deployments.

## 21. Related Specifications

This specification depends on and integrates with:

- Platform Architecture Specification.
- Data Plane Specification.
- Model Specification.
- Workflow Specification.
- Security Specification.

## Important architectural contracts

The Universal Component Specification defines common package and lifecycle contracts. Specialized specifications define category-specific behavior.

Cross-specification contracts we should preserve:

1. Component identity is not runtime identity. One published harness package can have many installed instances.
2. A component is not necessarily executable. Skills, model artifacts, and data packages may be installed without starting a container.
3. Capabilities are not permissions. Declaring that a component provides dataset.read does not authorize it to read every dataset.
4. Artifacts are not deployments. This is especially important for models, but applies to other components too.
5. The marketplace is not the runtime. A marketplace distributes packages; the local installation controls what gets installed and executed.
These boundaries will prevent several classes of architectural coupling.


## Security ratification alignment

Security integration plugins follow the component trust, manifest, installation and revocation contracts. Detection capability grants no containment authority; Security mediates scoped response requests. See Security §30.6.
