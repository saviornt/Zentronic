# Phase 3 — Universal Components and Data Plane

**Document ID:** 03_Universal_Components_and_Data_Plane  
**Version:** 0.1.0  
**Status:** Initial phase development plan  
**Parent Plan:** [00 - DEVELOPMENT_PLAN.md](00%20-%20DEVELOPMENT_PLAN.md)  
**Prerequisites:** [01_Platform_Foundation.md](01_Platform_Foundation.md); [02_Durable_Execution_and_Workflow.md](02_Durable_Execution_and_Workflow.md) for workflow-driven component operations where applicable  
**Governing Specifications:** [01 - Universal Component Specification](../specs/01%20-%20Universal%20Component%20Specification.md); [02 - Data Plane Specification](../specs/02%20-%20Data%20Plane%20Specification.md); [06 - Architecture Baseline](../specs/06%20-%20Architecture%20Baseline.md); [05 - Security Specification](../specs/05%20-%20Security%20Specification.md); [07 - Technical Architecture Decision Register](../specs/07%20-%20Technical%20Architecture%20Decision%20Register.md); [10 - Platform Backend API Specification](../specs/10%20-%20Platform%20Backend%20API%20Specification.md)  
**Phase Scope:** Deliver universal component metadata, registry, validation, dependency and installation management, together with the Data Plane's resource catalog, artifact storage, namespaces, versioning, and authorized access gateway.

---

## 1. Purpose

Phase 3 implements Zentronic's extensibility and governed resource foundations. It establishes how components are described, discovered, validated, installed, configured, updated, and removed, and how platform-managed resources and artifacts are stored, versioned, protected, and accessed.

The Universal Component System and Data Plane are separate owning subsystems. They integrate through explicit contracts but must not absorb one another's responsibilities.

## 2. Objectives

1. Establish stable universal component identity and versioned manifest contracts.
2. Build a component registry and inspectable dependency-resolution/install plans.
3. Implement secure validation, publisher/artifact trust checks, consent, and installation lifecycle.
4. Support executable and non-executable component categories without forcing a universal runtime requirement.
5. Establish Data Plane resource/artifact identity, metadata catalog, namespace ownership, and immutable versioning.
6. Implement filesystem-backed artifact storage through the replaceable storage interface.
7. Implement the Data Access Gateway as the mandatory access boundary for platform-managed data.
8. Support staged ingestion, integrity verification, quarantine, revocation, reconciliation, retention, and provenance.
9. Integrate component installation and resource access with Security, Workflow, and runtime contracts without crossing ownership boundaries.

## 3. Scope

### 3.1 Universal Component System

- Stable publisher-scoped component identity and separate package/instance identifiers.
- Common manifest envelope and category-specific schema extensions.
- Versioned Pydantic manifest models and published JSON Schema.
- Package metadata, dependencies, artifacts, compatibility, and licensing references.
- Component registry distinguishing marketplace availability, registered, installed, and running states; support for public and private registries.
- Publisher registration/verification, package submission, version publication, release metadata, documentation, and pricing metadata as catalog information (not payment processing).
- Dependency resolution, conflict/cycle detection, compatibility validation, and inspectable installation plans.
- Capability declarations separated from permissions.
- Permission requests, consent, grant/revoke, and re-consent on privilege expansion.
- Manifest/package validation, publisher identity, signature/provenance/integrity checks as supported by Security and Data Plane.
- Installation, configuration, update, rollback, removal, and category-specific lifecycle adapters.
- Component health/observability and API contracts.

### 3.2 Data Plane

- Resource and artifact identities and metadata envelope.
- PostgreSQL metadata catalog and storage references.
- Filesystem adapter through the storage abstraction; no large binary payloads in PostgreSQL.
- Namespace types and explicit resource ownership.
- Immutable artifact versions and digest verification.
- Data Access Gateway for authentication, authorization, namespace isolation, quotas, auditing, and consistent access.
- Proxied streaming and narrowly scoped signed references; controlled mounts only when required.
- Staged upload/promotion, quarantine, scanning/validation hooks, revocation, reconciliation, retention, deletion, and garbage collection.
- Dataset registration/snapshots, provenance, lineage, persistent component/harness data references, quotas, and lifecycle events.
- Backup/recovery contracts and quota/usage accounting interfaces.

### 3.3 Out of scope or deferred

- Full Harness Runtime provisioning/supervision: Phase 5. Phase 3 may define installation-to-runtime handoff contracts only.
- Model registry and model deployment lifecycle: Phase 4. Model artifacts are stored via the Data Plane, but Model owns model semantics.
- Distributed artifact replication and distributed node cache: Phase 6.
- Advanced vector and analytical processing: Phase 5 (P1), while core dataset/artifact contracts are established here.
- Marketplace business, payments, and public publishing workflows beyond the component registry and publishing contracts defined by the current specs.

## 4. Governing boundaries

- Component identity is not component instance identity.
- Component registration is not installation; installation is not execution.
- Not every component category is executable. Skills, workflows, data packages, and other definitions must not be forced into container lifecycle states.
- Capability declarations are not authorization grants.
- Component installation/lifecycle is owned by Universal Component System.
- Harness instance lifecycle is owned by Harness Management; runtime instance lifecycle is owned by Harness Runtime.
- Model artifact and deployment lifecycle is owned by Model subsystem.
- Workflow definitions and executions are owned by Workflow subsystem.
- Data Plane owns resource/artifact metadata, storage references, namespaces, versions, access mediation, retention, and provenance.
- Physical shared storage does not imply shared visibility or permission.
- Components must not access arbitrary storage backend locations or unrestricted storage credentials.

## 5. Workstreams

### 5.1 Universal identity, manifest, and package contract

- Finalize stable publisher/component identifiers and version semantics.
- Define common metadata fields and category-specific schema extension mechanism.
- Implement Pydantic v2 validation models and JSON Schema publication.
- Validate package layout, required metadata, dependency declarations, configuration schema, and artifact references.
- Preserve category-specific behavior; a Skill package need not include an executable image, and a Model package may reference large artifacts held by the Data Plane.

### 5.2 Registry and dependency resolution

- Store authoritative component records and publisher/version metadata.
- Distinguish marketplace availability, installation registration, local installation, and active runtime observations.
- Resolve explicit version constraints, platform compatibility, dependencies, services, and capabilities.
- Detect missing, conflicting, incompatible, and circular dependencies.
- Produce inspectable installation plans including permissions and infrastructure requirements.
- Never silently replace installed dependencies with incompatible versions.
- Do not automatically install or execute a marketplace-discovered component.

### 5.3 Trust, permissions, and installation lifecycle

- Validate manifests and package contents before installation.
- Support publisher verification, package submission, artifact scanning, signature verification, version publication, and release management according to the current publishing contract.
- Verify artifact integrity and publisher provenance/signatures where supported.
- Integrate with Security's permission manager and installation consent process.
- Present required, optional, elevated, network, data, secret, and administrative permissions.
- Require renewed authorization when updates introduce new permissions.
- Implement installation as a staged/transactional process where practical.
- Ensure failed installation does not leave partial registry, permission, or resource state.
- Register capabilities only after the appropriate validation and installation stages.
- Map universal component lifecycle states to category-specific behavior without taking ownership of runtime states.

### 5.4 Configuration, update, rollback, and removal

- Validate component configuration against declared schemas.
- Version configuration where required.
- Define safe update and rollback sequencing.
- Preserve data and immutable package versions across upgrades.
- Handle permission changes and compatibility checks before activating updates.
- Support suspension, stop, archive, and removal semantics as appropriate to category.
- Coordinate runtime stop/removal through Harness Runtime interfaces rather than managing containers directly.

### 5.5 Data Plane catalog and identity

- Implement resource and artifact identity distinct from storage object keys.
- Store resource metadata, owner, namespace, version, digest, provenance, retention, lifecycle, and backend references in PostgreSQL.
- Define resource versus artifact semantics.
- Support Platform, Organization, User, Project, Harness, Component Instance, Public, and Private Registry namespace categories as defined by Document 02.
- Distinguish resource metadata, artifact metadata, version metadata, storage-location metadata, access-control metadata, and provenance metadata.
- Keep ownership distinct from access grants.
- Establish immutable artifact version references and integrity verification; use content-addressed storage/deduplication where supported without exposing cross-tenant resource existence or metadata.

### 5.6 Storage and ingestion

- Implement filesystem storage adapter through the Phase 1 storage contract.
- Add the P1 S3-compatible storage adapter through the same contract after filesystem behavior is validated.
- Add Redis only as transient cache/coordination/metadata acceleration; PostgreSQL remains authoritative for resource metadata and durable state, and cache loss must not lose data.
- Keep object payloads outside PostgreSQL.
- Support large artifact uploads and streaming reads.
- Stage uploads and promote only after size/digest/content validation.
- Implement quarantine and explicit availability promotion.
- Do not make an uploaded untrusted artifact executable merely because transfer completed.
- Record and recover partial uploads, orphan objects, failed promotion, missing objects, and metadata/object mismatch.
- Make recovery/reconciliation idempotent where practical.
- Do not delete ambiguous data without retention and recovery checks.

### 5.7 Data Access Gateway and namespace enforcement

- Authenticate calling human/service/component/harness identity.
- Resolve resource and exact version.
- Evaluate operation-level authorization and namespace policy.
- Enforce quotas, ownership, isolation, and audit.
- Support list, metadata read, artifact read/upload, resource create, version create, share, delete/restore/promote operations according to grants.
- Provide proxied streams or short-lived signed upload/download references scoped by resource, version, operation, and expiration.
- Treat direct runtime mounts as exceptional, scoped, auditable, and read-only by default.
- Prevent direct access to arbitrary bucket paths, storage credentials, or another harness's private data.

### 5.8 Dataset, provenance, lifecycle, and events

- Implement dataset metadata and immutable snapshot references.
- Capture provenance and lineage relationships.
- Implement retention/deletion/garbage collection that respects references and policy.
- Publish lifecycle and access events through the platform event/outbox contract.
- Expose quota and usage hooks without implementing billing ownership.
- Define coordinated backup/recovery for catalog metadata and artifact payloads.

### 5.9 API and integration

- Implement component registry, validation, installation, configuration, update, rollback, and removal domain APIs.
- Implement resource, artifact, namespace, dataset, and access APIs.
- Keep Frontend API aggregation separate from domain APIs.
- Expose typed internal interfaces for Model, Workflow, and Harness Runtime.
- Maintain OpenAPI and contract tests through Document 10 conventions.

## 6. Dependencies and sequencing

| Workstream | Depends on | Enables |
|---|---|---|
| Manifest/package | Phase 1 schema/config/security foundations | Registry and install |
| Registry/resolver | Manifest and identity | Inspectable installation plans |
| Trust/consent | Security identity, authorization, audit, secrets interfaces | Safe activation |
| Catalog/storage | Phase 1 DB and storage contracts | Governed resources/artifacts |
| Gateway/namespaces | Catalog and authorization | Secure cross-subsystem data access |
| Ingestion/reconciliation | Storage, catalog, outbox, task infrastructure | Reliable artifact lifecycle |
| Dataset/provenance | Catalog and immutable versions | Model/workflow reproducibility |
| Runtime handoff | Component lifecycle and runtime contract | Phase 5 harness provisioning |

Component registry and Data Plane work may progress in parallel, but package installation that consumes artifacts must use the Data Plane contracts and not implement its own artifact authority. Durable task and outbox primitives are supplied by Phase 1; Phase 2 is an integration dependency only for operations coordinated through native workflows.

## 7. Proposed pull-request sequence

1. Component identity, manifest models, category schema extension, and JSON Schema.
2. Component package validation and registry persistence.
3. Dependency resolver and inspectable installation plans.
4. Permission declarations, consent, and trust verification integration.
5. Component installation lifecycle and failure compensation.
6. Component configuration, update, rollback, and removal contracts.
7. Data Plane resource/artifact models and metadata repositories.
8. Filesystem adapter integration and immutable artifact versions.
9. Namespace ownership and access policy.
10. Data Access Gateway and authorized resource/artifact APIs.
11. Staged ingestion, integrity, quarantine, and promotion.
12. Reconciliation, retention, deletion, and garbage collection.
13. Dataset snapshots, provenance, lineage, and lifecycle events.
14. Component-to-runtime handoff and Workflow/Model integration contracts.
15. Security, failure, and end-to-end acceptance validation.

## 8. Testing and validation

- **Unit:** manifest schemas, compatibility, dependency graphs, lifecycle transitions, permission changes, namespace rules, digest/version logic, retention policies.
- **Integration:** PostgreSQL catalog, filesystem and optional S3 adapters, Redis cache behavior, upload/download streaming, installation workflow, outbox events, authorization.
- **Security:** untrusted component quarantine, permission consent, revoked access, namespace isolation, scoped signed URLs, content-addressed deduplication isolation, no direct backend credential exposure.
- **Failure:** interrupted upload, failed promotion, orphan staging object, metadata/object mismatch, partial installation, failed rollback, backend unavailable.
- **Architecture:** no cross-subsystem state ownership; no component direct storage access; no implicit executable lifecycle for non-executable components.
- **Acceptance:** prove the P0 criteria in Document 01 and 02, especially registry/installation, immutable artifacts, authorized gateway access, and recovery.

## 9. Phase acceptance criteria

These criteria define required outcomes. Completion status and evidence are tracked only in [Milestones Task List](Milestones%20Task%20List.md); do not maintain duplicate progress checkboxes in this phase plan.


### Universal Component System

- Component identifiers remain stable across versions.
- Manifests validate against versioned schemas and category-specific extensions.
- Registry distinguishes available, registered, installed, and running/observed states and supports public/private registry sources.
- Publisher registration/verification, package submission, scanning/signature checks, version publication, and release management are supported.
- Dependency resolution detects conflicts, cycles, missing dependencies, and incompatibility.
- Platform API, component schema, runtime, service, and dependency compatibility are validated before install/update.
- Installation plans are inspectable before execution.
- Capability declarations do not grant permissions.
- Requested permissions are presented and authorized before activation.
- Updates introducing new permissions require renewed authorization.
- A third-party component can be packaged, discovered, validated, and installed without modifying Zentronic platform source code.
- Capabilities can be discovered and invoked only after independent authorization.
- Failed installations do not leave inconsistent partial state.
- Non-executable categories do not require a runtime process.
- Universal lifecycle remains distinct from harness/runtime lifecycle.
- Updates and rollback preserve component data and published version integrity.
- Removal does not accidentally delete unrelated resources.
- Components operate within supported self-hosted and cloud deployment contracts.

### Data Plane

- Resources and artifacts have stable identities and separately modeled metadata.
- A resource can contain multiple artifacts and immutable versions.
- Artifacts are stored through the replaceable filesystem-backed storage contract.
- Large binary payloads are not stored in PostgreSQL.
- Artifact digests are verified and published versions are immutable.
- Resource ownership and namespace isolation are enforced.
- Data Access Gateway mediates platform-managed access.
- Scoped signed upload/download references cannot grant access beyond the specified resource, version, operation, and expiry.
- Private harness/component data remains isolated.
- Shared data is available only to explicitly authorized identities.
- Staged ingestion, quarantine, validation, and explicit promotion work.
- Interrupted uploads and partial failures are recoverable or safely cleaned up.
- Retention and garbage collection respect active references and policy.
- Dataset snapshots and provenance/lineage references are persisted.
- Relevant access and lifecycle events are published.
- No component requires unrestricted storage credentials or direct backend access.

### 9.1 P1 storage adapter acceptance

- S3-compatible storage can be selected through the same storage interface without changing subsystem contracts.
- Redis cache entries are reconstructible from authoritative storage and verified before use.
- Cache eviction cannot delete authoritative artifacts or durable metadata/task/workflow state.

## 10. Risks and controls

| Risk | Control |
|---|---|
| Treating every component as executable | Category-specific behavior; universal lifecycle does not force runtime states |
| Confusing capabilities with permissions | Separate declaration/discovery from deterministic authorization |
| Untrusted package activation | Validate, verify, quarantine, and require explicit consent |
| Data Plane becomes component manager | Keep component installation and package lifecycle in Universal Component System |
| Storage path leakage | Mandatory Data Access Gateway and scoped references |
| Shared storage leaks tenant data | Enforce logical namespaces and per-operation authorization |
| Partial object/metadata writes | Staging, promotion, reconciliation, and idempotent recovery |
| Runtime ownership duplication | Component system requests runtime actions through contracts; Harness Runtime owns runtime state |

## 11. Deferred work and handoff

P1 S3-compatible storage and Redis transient caching are part of this phase after the filesystem-backed contract is validated, consistent with the dependency sequence in Document 07. P1 analytical processing and vector search are planned in Phase 5. P2 distributed caching/replication and node-aware artifact availability belong in Phase 6.

**Handoff to Phase 4:** Model registration and deployments can reference immutable Data Plane artifact versions. The Model subsystem owns model identities, provider adapters, profiles, inference, deployment state, and endpoints; it does not take over physical artifact storage or general-purpose data access.
