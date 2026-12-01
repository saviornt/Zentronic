# Data Plane Specification

**Product:** Zentronic — An AI Harness Platform  
**Document ID:** Data Plane Specification  
**Version:** 0.1.0  
**Status:** Initial technical specification draft  
**Parent Specification:** Platform Architecture Specification  
**Scope:** Artifact storage, data organization, metadata management, resource access, versioning, caching, data isolation, retention, and lifecycle management.

---

## 1. Purpose

The Data Plane Specification (ZDS) defines how Zentronic stores, organizes, retrieves, protects, versions, and distributes data and artifacts across the platform.

The Data Plane provides a common storage and access infrastructure for all Zentronic components, including:

- Harnesses
- Agents
- MCP servers
- Skills
- Workflows
- Connectors
- Models
- Evaluators
- Datasets
- Generated artifacts
- Runtime state and persistent component data

The Data Plane must support both single-node and distributed deployments without requiring components to know the underlying storage implementation.

Its primary objective is to provide a consistent, secure, and scalable data infrastructure while maintaining separation between shared platform resources and private component or harness data.

### 1.1 Design principles

1. **Storage abstraction:** Components must not depend directly on a particular storage vendor or backend.
2. **Centralized resource governance:** Access to shared resources must be mediated by platform authorization and data-access policies.
3. **Logical isolation:** Shared physical infrastructure must not imply shared permissions or visibility.
4. **Immutable artifact versions:** Published artifact versions must be immutable.
5. **Content integrity:** Stored artifacts must be verifiable through cryptographic digests.
6. **Independent persistence:** Component data must survive component restarts, upgrades, and container replacement.
7. **Distributed readiness:** The storage architecture must support multiple nodes and independently deployed harnesses.
8. **Reproducibility:** Workflows and deployments must be able to reference exact artifact versions.
9. **Backend portability:** Storage implementations must be replaceable without changing component contracts.
10. **Security by default:** Components receive only the data access explicitly authorized for their identity and purpose.

## 2. Architectural boundaries

The Data Plane is distinct from the Control Plane and Runtime Plane.

| Plane | Responsibility |
|---|---|
| Control Plane | Configuration, registration, policies, scheduling, lifecycle, metadata coordination |
| Data Plane | Artifact storage, dataset storage, metadata catalog, access mediation, caching |
| Runtime Plane | Execution of harnesses, agents, workflows, MCP servers, and model deployments |

These planes communicate through defined interfaces.

### 2.1 Data Plane responsibilities

The Data Plane MUST provide:

- Artifact storage and retrieval.
- Resource metadata management.
- Namespace management.
- Version and integrity management.
- Access authorization and enforcement.
- Storage quotas and usage accounting.
- Artifact lifecycle management.
- Distributed artifact caching.
- Persistent component and harness storage.
- Data lineage and provenance support.
- Storage backend abstraction.

### 2.2 Explicit exclusions

The Data Plane is not responsible for:

- Component discovery and installation policy, which belongs to the Universal Component subsystem.
- Model loading, inference, or deployment lifecycle, which belongs to the Model subsystem.
- Workflow execution and scheduling, which belongs to the Workflow subsystem.
- User authentication and identity lifecycle, which belongs to the Security subsystem.
- Business logic implemented by individual harnesses.

The Data Plane may expose interfaces used by these subsystems but must not assume their responsibilities.

## 3. Logical architecture

The Data Plane consists of the following logical subsystems.

| Subsystem | Responsibility |
|---|---|
| Object Storage Adapter | Abstracts physical storage backends |
| Artifact Registry | Manages artifact identities, versions, and metadata |
| Metadata Catalog | Stores searchable resource metadata and relationships |
| Data Access Gateway | Mediates resource access and authorization |
| Namespace Manager | Manages logical resource ownership and isolation |
| Version Manager | Controls immutable versions and mutable aliases |
| Cache Manager | Manages local and distributed artifact caches |
| Lifecycle Manager | Controls validation, retention, deletion, and garbage collection |
| Provenance Manager | Records artifact origin, transformation, and lineage |
| Quota Manager | Tracks and enforces storage and transfer limits |

These are logical boundaries, not mandatory standalone services. The initial implementation SHOULD use a modular architecture within the platform backend.

## 4. Resource classification

The Data Plane must support multiple resource types through a common resource and artifact abstraction.

### 4.1 Resource categories

#### 4.1.1 Component artifacts

Resources associated with the Universal Component Specification:

- Harness packages
- Agent packages
- MCP server packages
- Skill packages
- Workflow definitions
- Connector packages
- Evaluator packages
- Component dependencies
- Container images
- Configuration schemas
- Software bills of materials (SBOMs)
- Digital signatures and attestations

The Data Plane stores and distributes these resources. The Universal Component subsystem determines their compatibility, installation, and lifecycle.

#### 4.1.2 Model artifacts

Resources associated with the Model Specification:

- Model weights
- Quantized model weights
- Tokenizers
- Model configurations
- Model-specific templates
- Adapters and LoRA weights
- Embedding models
- Vision encoders
- Auxiliary model files
- Model metadata and provenance

Model artifacts are stored independently of model deployments.

A single model artifact may support multiple deployments, runtime configurations, and harnesses.

The Model subsystem defines model-specific metadata and runtime requirements.

#### 4.1.3 Dataset resources

The Data Plane must support:

- Raw datasets
- Processed datasets
- Curated datasets
- Reference datasets
- Training datasets
- Evaluation datasets
- Streaming data snapshots
- Dataset schemas and metadata

Datasets may consist of one or more physical objects grouped into a logical dataset resource.

#### 4.1.4 Generated artifacts

Examples include:

- Research reports
- Documents
- Images
- Audio and video
- Workflow outputs
- Generated code
- Build outputs
- Evaluation results
- Exported datasets
- Application-generated files

#### 4.1.5 Index and derived resources

Examples include:

- Vector indexes
- Search indexes
- Embedding collections
- Graph representations
- Analytical snapshots
- Derived feature sets
- Cached intermediate results

Derived resources should retain references to their source data where applicable.

#### 4.1.6 Persistent component data

This category contains operational data that belongs to a component or harness instance.

Examples include:

- Application databases
- Conversation or task state
- Component-specific configuration state
- Local knowledge bases
- Persistent working directories
- Application-specific files

Persistent component data is logically separate from distributable component artifacts.

### 4.2 Resource versus artifact

A resource is a logical object managed by Zentronic.

An artifact is a physical or logical payload associated with that resource.

For example:

- A dataset is a resource.
- Its Parquet files are artifacts.
- Its schema is metadata.
- Its snapshot is an immutable version.
- Its analytical index is a derived resource.

This distinction allows one logical resource to contain multiple files, versions, and associated metadata.

## 5. Resource identity and metadata

Every managed resource MUST have a stable, globally unique platform identifier.

### 5.1 Resource identity

The resource identifier must remain stable across:

- Resource metadata updates.
- Version creation.
- Storage backend migration.
- Cache replication.
- Deployment changes.

A proposed identifier format is UUIDv7.

Example:

`0196f47a-7a8c-7d9e-a4f1-3e2c8f6a91b0`

Resource identity must not be derived from a filesystem path, storage bucket, or container name.

### 5.2 Artifact identity

Every immutable artifact version MUST have an associated cryptographic digest.

SHA-256 is the proposed baseline algorithm.

The digest identifies the artifact's exact content and supports:

- Integrity verification.
- Duplicate detection.
- Cache validation.
- Transfer verification.
- Reproducible deployments.
- Artifact provenance.

A digest does not replace authorization or resource identity.

### 5.3 Common metadata envelope

The following is a proposed conceptual metadata structure. The final schema will be implemented and validated through Pydantic models.

```yaml
resource:
  id: "0196f47a-7a8c-7d9e-a4f1-3e2c8f6a91b0"
  type: "dataset"
  name: "market-history"
  owner:
    type: "organization"
    id: "organization-id"

  namespace:
    id: "namespace-id"

  classification: "private"

  metadata:
    description: "Historical market data"
    media_type: "application/vnd.apache.parquet"
    labels:
      - financial
      - historical

  version:
    current: "1.0.0"
    immutable: true

  storage:
    backend: "default"
    object_count: 12
    total_size_bytes: 104857600

  integrity:
    algorithm: "sha256"
    digest: "artifact-digest"

  provenance:
    source: "data-ingestion-harness"
    created_by: "component-instance-id"

  lifecycle:
    state: "available"
    retention_policy: "standard"

  timestamps:
    created_at: "2026-01-01T00:00:00Z"
    updated_at: "2026-01-01T00:00:00Z"
```

This example is illustrative. Resource-specific metadata schemas will extend the common envelope.

### 5.4 Metadata separation

The implementation MUST distinguish:

1. Resource metadata.
2. Artifact metadata.
3. Version metadata.
4. Storage location metadata.
5. Access-control metadata.
6. Provenance metadata.
7. Runtime and deployment references.

Storage locations must remain implementation details and must not become public component contracts.

## 6. Storage architecture

### 6.1 Storage abstraction

Zentronic MUST support interchangeable storage backends.

The initial implementation SHOULD support:

- Local filesystem storage for development and single-node deployments.
- S3-compatible object storage for production and distributed deployments.

The architecture SHOULD allow additional adapters in the future, including:

- Other object storage systems.
- Network-attached storage.
- Distributed filesystem implementations.
- Specialized high-performance storage.

The platform must not require application components to implement separate storage logic for each backend.

### 6.2 Storage adapter contract

A proposed abstract storage interface:

```python
class ObjectStorageBackend:
    async def put_object(self, key, stream, metadata):
        ...

    async def get_object(self, key, version=None):
        ...

    async def head_object(self, key, version=None):
        ...

    async def delete_object(self, key, version=None):
        ...

    async def list_objects(self, prefix, continuation_token=None):
        ...

    async def create_multipart_upload(self, key, metadata):
        ...

    async def complete_multipart_upload(self, upload_id, parts):
        ...

    async def abort_multipart_upload(self, upload_id):
        ...
```

This is a conceptual contract, not an existing API.

Concrete adapters must provide consistent error semantics, integrity checks, and lifecycle behavior.

### 6.3 Object storage responsibilities

The object storage backend is responsible for:

- Persisting artifact payloads.
- Supporting large files.
- Supporting multipart uploads.
- Supporting resumable transfers where available.
- Supporting range reads.
- Providing storage-level integrity metadata.
- Supporting deletion and retention operations.
- Providing backend-specific durability guarantees.

The backend is not the authoritative source of resource ownership, permissions, or version relationships. Those belong to the platform catalog.

### 6.4 Metadata database

PostgreSQL is the proposed authoritative metadata database.

It will store:

- Resource records.
- Artifact records.
- Version relationships.
- Namespace relationships.
- Storage references.
- Ownership metadata.
- Access-control references.
- Provenance and lineage.
- Retention metadata.
- Quotas and usage records.
- Lifecycle state.

Large binary artifacts MUST NOT be stored directly in PostgreSQL.

Redis MAY be used for transient caching, locks, coordination, and short-lived metadata acceleration. It MUST NOT be the authoritative storage for resource metadata or durable artifact state.

## 7. Namespace and ownership model

The Data Plane must support isolated resource namespaces without requiring separate physical storage infrastructure for every tenant.

### 7.1 Logical namespace categories

The initial namespace model SHOULD support:

| Namespace | Purpose |
|---|---|
| Platform | Platform-managed resources |
| Organization | Organization-owned resources |
| User | User-owned resources |
| Project | Project-specific resources |
| Harness | Harness-level shared resources |
| Component Instance | Private component instance data |
| Public | Explicitly published public resources |
| Private Registry | Resources belonging to private registries |

These categories describe ownership and scope. They do not mandate a rigid parent-child hierarchy.

### 7.2 Ownership

Every resource MUST have an explicit owner.

Ownership determines administrative responsibility and default access policy, but does not automatically grant every component access.

Access decisions must consider:

- Authenticated principal.
- Component instance identity.
- Resource ownership.
- Namespace membership.
- Requested operation.
- Applicable policies.
- Explicit grants.
- Resource classification.

### 7.3 Shared and private resources

The platform must support:

**Shared resources**
- Explicitly shared between authorized harnesses or components.
- Available across nodes when permissions allow.
- Versioned and centrally managed.

**Private resources**
- Accessible only to their owner and explicitly authorized identities.
- Isolated from unrelated harnesses and components.
- Not discoverable by unauthorized principals.

A shared resource must never become publicly readable merely because it resides in shared infrastructure.

### 7.4 Harness isolation

Each harness instance SHOULD have a private namespace for its operational data.

The namespace must persist independently of its runtime container.

Harness instances may receive explicit access to shared resources, but must not receive unrestricted access to another harness's private data.

## 8. Data Access Gateway

The Data Access Gateway is the mandatory access boundary for platform-managed data.

Components MUST NOT directly access arbitrary storage backend locations.

### 8.1 Responsibilities

The gateway must:

1. Authenticate the calling identity.
2. Identify the component or harness instance.
3. Validate the requested operation.
4. Resolve the resource and version.
5. Evaluate authorization policies.
6. Enforce namespace isolation.
7. Enforce quotas and applicable limits.
8. Provide the authorized data.
9. Record relevant audit events.
10. Return consistent errors.

### 8.2 Supported operations

The initial gateway contract SHOULD support:

| Operation | Description |
|---|---|
| `list` | List authorized resources |
| `metadata.read` | Retrieve resource metadata |
| `artifact.read` | Read artifact content |
| `artifact.upload` | Upload artifact content |
| `resource.create` | Create a resource |
| `version.create` | Create a new immutable version |
| `resource.share` | Grant authorized access |
| `resource.delete` | Request resource deletion |
| `resource.restore` | Restore a recoverable resource |
| `resource.promote` | Change publication or availability state |

Not every principal or component will receive every operation.

### 8.3 Access delivery

The gateway may deliver authorized content through:

- Proxied streaming.
- Short-lived signed download references.
- Short-lived scoped upload references.
- Controlled runtime mounts.

Signed references MUST be narrowly scoped by resource, version, operation, and expiration.

They MUST NOT provide unrestricted access to a bucket, namespace, or storage backend.

### 8.4 Runtime mounts

Direct filesystem mounts are not the default access mechanism.

Where a workload requires filesystem access, the platform MAY provision a controlled mount with:

- Explicit resource authorization.
- Read-only access by default.
- Scoped write permissions when required.
- Resource-specific isolation.
- Lifecycle management.
- Auditable provisioning and revocation.

A mount must not bypass the platform's ownership and authorization rules.

### 8.5 Model artifact access

Harnesses normally invoke models through the Model subsystem rather than directly accessing model weights.

Direct model artifact access is reserved for authorized operations such as:

- Model deployment.
- Model conversion.
- Model evaluation.
- Model inspection.
- Explicit model customization.

This preserves the distinction between consuming a model endpoint and managing the underlying model artifact.

## 9. Versioning and immutability

### 9.1 Immutable artifact versions

Published artifact versions MUST be immutable.

A change to artifact content creates a new version.

A version may include:

- One artifact.
- Multiple related artifacts.
- A manifest describing the complete version.
- Integrity digests for each object.
- Provenance metadata.

### 9.2 Version references

Resources may have human-readable versions such as:

- `1.0.0`
- `1.1.0`
- `2.0.0`

Deployments and reproducible workflows SHOULD pin exact versions and digests.

Mutable aliases MAY be supported:

- `latest`
- `stable`
- `production`
- `development`

Aliases are references to immutable versions. They are not immutable versions themselves.

A deployment MUST NOT silently replace a pinned version because an alias has changed.

### 9.3 Version retention

The platform must distinguish between:

- Current versions.
- Historical versions.
- Deprecated versions.
- Revoked versions.
- Pinned versions.
- Unreferenced versions.

Retention policy must account for active deployments, workflows, dependencies, legal obligations, and user-configured retention settings.

## 10. Content-addressed storage and deduplication

The Data Plane SHOULD use content-addressed storage where supported.

### 10.1 Content addressing

An artifact may be physically stored under a key derived from its cryptographic digest.

This supports:

- Duplicate detection.
- Efficient caching.
- Integrity verification.
- Reduced storage consumption.
- Transfer optimization.

### 10.2 Logical isolation

Physical deduplication MUST NOT bypass logical access controls.

If two tenants upload identical content, the platform may store one physical copy while maintaining separate logical resource records and authorization relationships.

The platform MUST NOT expose another tenant's resource existence, metadata, ownership, or usage through deduplication behavior.

### 10.3 Integrity verification

The platform must verify artifact integrity:

- During upload.
- After transfer.
- When populating a node cache.
- When promoting staged artifacts to available status.
- When integrity verification is requested.

A digest mismatch must result in quarantine or rejection.

## 11. Distributed caching

The Data Plane must support local artifact caches across distributed nodes.

### 11.1 Cache architecture

Each execution node MAY maintain a local cache for frequently accessed artifacts.

The cache is an optimization, not an authoritative data store.

Cache entries must be reconstructible from authoritative storage.

### 11.2 Cache identity

Immutable artifact versions SHOULD be cached using their content digest.

This prevents different versions from accidentally sharing a cache entry.

### 11.3 Cache behavior

The Cache Manager must support:

- Cache lookup.
- Cache population.
- Integrity verification.
- Cache eviction.
- Storage quotas.
- Cache pinning.
- Cache statistics.
- Cache invalidation where required.

Eviction policies may include LRU or other workload-aware strategies.

The implementation should allow future replacement of the eviction algorithm.

### 11.4 Model caching

Model artifacts can be large and expensive to transfer.

The cache manager should support:

- Model artifact caching by digest.
- Partial download where supported.
- Local storage capacity checks.
- Cache pinning for active deployments.
- Coordinated downloads where practical.
- Safe eviction after deployments release their references.

Multiple harnesses may use the same cached model artifact on a node, subject to authorization and runtime compatibility.

The Model Runtime Manager remains responsible for loading and unloading model deployments.

### 11.5 Offline behavior

The platform SHOULD support configurable offline behavior.

For example:

- Allow already cached and authorized artifacts.
- Prevent new artifact downloads when offline.
- Preserve existing deployments where possible.
- Queue permitted uploads for later synchronization.
- Avoid silently substituting another artifact version.

Offline behavior must be explicit and policy-controlled.

## 12. Dataset management

Datasets require additional metadata and lifecycle handling beyond ordinary files.

### 12.1 Dataset structure

A dataset resource may contain:

- Dataset manifest.
- Schema definitions.
- Data partitions.
- Source references.
- Transformation definitions.
- Quality reports.
- Provenance records.
- Snapshot metadata.

### 12.2 Dataset classifications

The platform SHOULD distinguish:

| Classification | Meaning |
|---|---|
| Raw | Original ingested data |
| Processed | Data transformed from source material |
| Curated | Validated and prepared for a defined purpose |
| Derived | Data generated from other datasets |
| Reference | Data used for comparison or lookup |

These are logical classifications and may be extended by specialized components.

### 12.3 Dataset snapshots

Dataset snapshots SHOULD be immutable.

A snapshot must identify the exact set of objects, partitions, and metadata that comprise it.

Workflows and model training or evaluation runs SHOULD reference snapshots rather than mutable dataset aliases.

### 12.4 Analytical access

The platform SHOULD allow analytical tools to consume datasets without requiring full duplication into a separate database.

Potential integrations include:

- Apache Parquet.
- DuckDB.
- Polars.
- Arrow-compatible data interfaces.

These are proposed integration targets, not mandatory dependencies for the initial release.

## 13. Persistent component and harness storage

Persistent state must be separated from container lifecycle.

### 13.1 Persistence requirements

The platform MUST preserve authorized persistent data across:

- Container restarts.
- Container replacement.
- Component upgrades.
- Runtime migrations.
- Node restarts, subject to the configured storage topology.

### 13.2 Storage allocation

The platform SHOULD support named storage allocations.

Examples:

- `harness-state`
- `working-data`
- `artifacts`
- `cache`
- `database`

Each allocation must have an explicit owner, quota, access policy, and persistence classification.

### 13.3 Storage lifecycle

Removing a component or harness instance must not automatically delete persistent data.

The platform must distinguish:

1. Removing a runtime instance.
2. Removing component configuration.
3. Revoking credentials.
4. Releasing temporary storage.
5. Deleting persistent data.
6. Deleting shared artifacts.

Persistent data deletion requires an explicit authorized operation.

### 13.4 Data export

Users SHOULD be able to export their persistent component data in documented formats where technically feasible.

The platform should avoid proprietary storage formats that prevent users from retrieving their own data.

## 14. Artifact ingestion and lifecycle

Artifacts must pass through a controlled ingestion process before becoming available to other components.

### 14.1 Artifact lifecycle states

Proposed states:

- `created`
- `uploading`
- `staged`
- `quarantined`
- `scanning`
- `validating`
- `available`
- `deprecated`
- `revoked`
- `deleting`
- `deleted`
- `failed`

Not every resource type needs every state.

### 14.2 Ingestion sequence

A typical ingestion process:

1. Authenticate the submitting principal.
2. Validate resource creation permissions.
3. Allocate a resource identity.
4. Allocate a staging location.
5. Receive the artifact payload.
6. Calculate and verify the content digest.
7. Validate file structure and declared media type.
8. Scan the artifact according to applicable security policy.
9. Validate signatures and provenance where applicable.
10. Validate licensing and publisher metadata where required.
11. Register the artifact metadata.
12. Promote the artifact to the appropriate availability state.
13. Emit the relevant lifecycle event.

Untrusted artifacts MUST NOT become available for automatic execution merely because their upload completed.

### 14.3 Quarantine

Quarantined artifacts must be isolated from normal runtime consumption.

Authorized administrative or validation processes may inspect them.

A quarantined artifact must not be silently promoted.

### 14.4 Revocation

An artifact may be revoked because of:

- Security vulnerabilities.
- Compromised publisher credentials.
- Invalid signatures.
- Licensing issues.
- Malicious content.
- Administrative action.

Revocation must affect future access and deployment decisions according to policy.

The platform must record the reason, actor, timestamp, and scope of revocation.

## 15. Storage consistency and failure handling

Object storage and PostgreSQL do not share a single atomic transaction.

The Data Plane must explicitly handle partial failures.

### 15.1 Staged writes

The proposed upload process is:

1. Create a pending resource or version record.
2. Allocate an isolated staging object.
3. Upload the content.
4. Verify size and digest.
5. Validate the content.
6. Promote the object to its authoritative storage location.
7. Commit the final metadata state.
8. Publish the artifact as available.

The implementation may use backend-specific atomic operations or metadata indirection to achieve safe promotion.

### 15.2 Failure recovery

The platform must handle:

- Interrupted uploads.
- Incomplete multipart uploads.
- Orphaned staging objects.
- Metadata records without corresponding objects.
- Objects without corresponding metadata records.
- Failed promotions.
- Failed deletion operations.
- Cache corruption.
- Temporary backend unavailability.

Recovery processes must be idempotent wherever practical.

### 15.3 Reconciliation

A background reconciliation process SHOULD periodically compare catalog records with storage state.

It should identify:

- Missing objects.
- Orphaned objects.
- Incomplete uploads.
- Invalid digests.
- Stale references.
- Failed lifecycle transitions.

Reconciliation must not delete ambiguous data without satisfying retention and recovery rules.

## 16. Retention, deletion, and garbage collection

### 16.1 Retention policies

Resources may have configurable retention policies.

Examples:

- Temporary.
- Standard.
- Long-term.
- User-defined.
- Legal hold.

Retention must be independent of cache eviction.

### 16.2 Garbage collection

Garbage collection may remove physically stored objects only when no valid logical references remain and no retention, legal hold, or recovery requirement prevents deletion.

The platform must account for:

- Active deployments.
- Pinned versions.
- Workflow references.
- Dataset snapshots.
- Shared logical resources.
- Pending transactions.
- Retention requirements.

Content-addressed deduplication requires reference tracking so that removing one logical resource cannot delete content still referenced elsewhere.

### 16.3 Deletion semantics

Deletion should distinguish:

- Logical deletion.
- Revocation.
- Physical deletion.
- Cache eviction.
- Recovery expiration.

The platform SHOULD support a recoverable deletion window where appropriate.

Permanent deletion must be explicit and auditable.

## 17. Provenance and lineage

The Data Plane must retain information about the origin and transformation of resources.

### 17.1 Provenance metadata

Where applicable, provenance records should include:

- Source resource.
- Source version or digest.
- Creating component.
- Component instance.
- Workflow execution.
- Transformation operation.
- Creation timestamp.
- Relevant configuration version.
- Parent artifacts.
- External source references.

### 17.2 Lineage relationships

The platform SHOULD support relationships such as:

- Derived from.
- Generated by.
- Consumed by.
- Evaluated against.
- Transformed from.
- Published by.
- Supersedes.

Lineage must not automatically grant access to referenced resources.

A resource may reveal the existence of an upstream dependency only to principals authorized to view that relationship.

## 18. API specification

The external REST route catalog is owned by the Platform Backend API Specification (Document 10). The routes below describe Data Plane domain operations and must be reconciled to that catalog rather than treated as competing public paths.

The Data Plane should expose a versioned API.

The following are domain-level route proposals. The canonical external REST route catalog, including final namespace selection and route consolidation, is maintained in the Platform Backend API Specification (Document 10). These examples must not be interpreted as competing public contracts.

### 18.1 Resource operations

```text
/api/v1/data/resources
/api/v1/data/resources/{resource_id}
/api/v1/data/resources/{resource_id}/versions
/api/v1/data/resources/{resource_id}/versions/{version}
/api/v1/data/resources/{resource_id}/metadata
```

### 18.2 Artifact operations

```text
/api/v1/artifacts
/api/v1/artifacts/{artifact_id}
/api/v1/artifacts/{artifact_id}/versions
/api/v1/artifacts/{artifact_id}/uploads
/api/v1/artifacts/{artifact_id}/download
```

### 18.3 Namespace operations

```text
/api/v1/data/namespaces
/api/v1/data/namespaces/{namespace_id}
/api/v1/data/namespaces/{namespace_id}/resources
```

### 18.4 Dataset operations

```text
/api/v1/data/datasets
/api/v1/data/datasets/{dataset_id}
/api/v1/data/datasets/{dataset_id}/snapshots
/api/v1/data/datasets/{dataset_id}/snapshots/{snapshot_id}
```

### 18.5 Access operations

```text
/api/v1/data/access/check
/api/v1/data/access/grants
/api/v1/data/access/grants/{grant_id}
```

### 18.6 API requirements

All API operations must:

- Enforce authentication and authorization.
- Validate request and response schemas.
- Support pagination for collection endpoints.
- Provide consistent error responses.
- Support request correlation IDs.
- Enforce upload and download limits.
- Record relevant security and audit events.
- Avoid exposing physical storage locations.

The API must not permit a caller to bypass the Data Access Gateway by supplying arbitrary backend paths.

## 19. Event architecture

The Data Plane SHOULD publish lifecycle and access events through the platform event infrastructure.

Proposed event names:

```text
data.resource.created
data.resource.updated
data.resource.deleted

data.artifact.uploaded
data.artifact.validated
data.artifact.available
data.artifact.revoked

data.version.created
data.version.deprecated

data.dataset.published
data.dataset.snapshot.created

data.access.granted
data.access.revoked
data.access.denied

data.retention.expired
data.storage.quota.exceeded
data.integrity.failure
```

Events should contain identifiers and relevant metadata, not raw artifact content or secrets.

Event delivery should use a reliable publishing pattern, such as a transactional outbox, where the event's publication must remain consistent with the database transaction.

Consumers must be able to handle duplicate event delivery.

## 20. Quotas and resource accounting

The Data Plane must support configurable resource limits.

### 20.1 Quota categories

- Total storage capacity.
- Per-resource maximum size.
- Per-namespace storage capacity.
- Upload bandwidth.
- Download bandwidth.
- API request rates.
- Multipart upload capacity.
- Cache allocation.
- Retained historical versions.

### 20.2 Usage accounting

Usage should be attributable to:

- User.
- Organization.
- Project.
- Harness.
- Component instance.
- Resource.
- Storage backend.

The platform should distinguish logical storage consumption from physical storage consumption.

This is important because content deduplication may reduce physical storage without reducing a tenant's logical resource ownership.

### 20.3 Billing integration

The Data Plane should emit metering records that can be consumed by the billing subsystem.

Potential metered dimensions include:

- Stored bytes over time.
- Data transfer.
- Artifact operations.
- Retained versions.
- Dedicated storage allocations.
- Managed backup storage.

The Data Plane itself should not implement subscription or payment processing.

## 21. Backup and recovery

The Data Plane must support recovery of both metadata and artifact content.

### 21.1 Backup requirements

The backup design must cover:

- PostgreSQL metadata.
- Object storage contents.
- Namespace and ownership relationships.
- Artifact version references.
- Provenance and lineage.
- Access-control references.
- Relevant configuration.

Redis cache contents do not require authoritative backup if they can be reconstructed.

### 21.2 Recovery requirements

Recovery must preserve consistency between metadata and object storage.

The platform SHOULD support:

- Full restoration.
- Point-in-time metadata recovery.
- Selective resource restoration where feasible.
- Artifact integrity verification after recovery.
- Recovery testing.
- Documented recovery objectives.

Backup and restore procedures must be defined for both single-node and distributed deployments.

## 22. Security requirements

Detailed security requirements are defined by the Zentronic Security Specification (ZSS).

The Data Plane MUST nevertheless enforce the following baseline requirements:

1. All data transfers must use authenticated and encrypted channels.
2. Stored data must be encrypted at rest according to deployment policy.
3. Access must be scoped to an authenticated identity and authorized operation.
4. Storage credentials must not be embedded in component manifests or images.
5. Components must not receive unrestricted storage backend credentials.
6. Signed access references must expire and be narrowly scoped.
7. Resource ownership and namespace boundaries must be enforced server-side.
8. Integrity verification must be supported.
9. Sensitive access operations must be auditable.
10. Deletion and revocation must be enforceable.
11. Untrusted artifacts must be isolated before approval.
12. Cross-tenant metadata and existence leakage must be prevented.

## 23. Initial implementation architecture

The initial implementation SHOULD favor a modular monolith with replaceable storage adapters.

### 23.1 Proposed technology baseline

| Concern | Proposed technology |
|---|---|
| Backend API | FastAPI |
| Data validation | Pydantic v2 |
| Metadata database | PostgreSQL |
| Database access | SQLAlchemy 2 async |
| Schema migrations | Alembic |
| Initial artifact storage | Filesystem adapter through the storage abstraction (P0) |
| Object storage | S3-compatible adapter (P1) |
| Transient caching | Redis (P1) |
| Analytical datasets | Parquet |
| Analytical processing | DuckDB / Polars |
| Event delivery | Platform event infrastructure |
| Observability | OpenTelemetry |

These are proposed implementation choices, not mandatory third-party dependencies for every deployment.

### 23.2 Proposed package structure

```text
src/
└── zentronic/
    └── data_plane/
        ├── __init__.py
        ├── api/
        │   ├── resources.py
        │   ├── artifacts.py
        │   ├── namespaces.py
        │   ├── datasets.py
        │   └── access.py
        ├── catalog/
        │   ├── models.py
        │   ├── repositories.py
        │   └── schemas.py
        ├── storage/
        │   ├── interfaces.py
        │   ├── filesystem.py
        │   ├── s3.py
        │   └── registry.py
        ├── gateway/
        │   ├── service.py
        │   ├── policies.py
        │   └── references.py
        ├── namespaces/
        │   ├── service.py
        │   └── models.py
        ├── versioning/
        │   ├── service.py
        │   └── models.py
        ├── cache/
        │   ├── manager.py
        │   └── policies.py
        ├── lifecycle/
        │   ├── ingestion.py
        │   ├── retention.py
        │   └── garbage_collection.py
        ├── provenance/
        │   ├── service.py
        │   └── models.py
        ├── quotas/
        │   ├── service.py
        │   └── accounting.py
        └── events/
            ├── publisher.py
            └── schemas.py
```

This is a proposed organizational structure. The final package layout should be reconciled with the platform repository and its existing conventions.

## 24. Required subsystem contracts

The Data Plane must expose stable contracts for:

1. Resource creation and retrieval.
2. Artifact upload and download.
3. Resource metadata management.
4. Namespace creation and management.
5. Resource ownership and sharing.
6. Version creation and retrieval.
7. Content integrity verification.
8. Storage backend abstraction.
9. Authorized data access.
10. Cache population and eviction.
11. Dataset registration and snapshots.
12. Persistent component storage.
13. Artifact lifecycle management.
14. Provenance and lineage.
15. Retention and deletion.
16. Quota enforcement.
17. Usage metering.
18. Backup and recovery.
19. Lifecycle event publication.

These contracts must be usable by the Universal Component, Model, Workflow, and Security subsystems without exposing internal storage implementation details.

## 25. Acceptance criteria

The Data Plane acceptance criteria are staged to align with the technical priorities in the Technical Architecture Decision Register (Document 07). Staging changes the delivery milestone, not the intended capability or requirement.

### Initial foundation (P0)

- [ ] A resource can be created with a stable identity.
- [ ] Artifacts can be uploaded and retrieved through the storage abstraction.
- [ ] The filesystem backend can be used through the storage contract.
- [ ] Artifact content integrity is verified.
- [ ] Resources can have multiple immutable versions.
- [ ] Deployments can reference exact artifact versions.
- [ ] Resource ownership and namespaces are enforced.
- [ ] Components cannot access unauthorized resources.
- [ ] Shared resources can be accessed by multiple authorized harnesses.
- [ ] Private harness data remains isolated.
- [ ] Persistent data survives container replacement.
- [ ] Dataset snapshots can be created and retrieved.
- [ ] Artifact ingestion supports quarantine and validation.
- [ ] Failed uploads can be recovered or cleaned up.
- [ ] Garbage collection respects active references and retention.
- [ ] Provenance metadata can be recorded and queried.
- [ ] Relevant lifecycle and access events are published.
- [ ] No component requires direct access to unrestricted storage credentials.

### Production readiness and optional infrastructure (P1)

- [ ] An S3-compatible backend can be used through the same storage contract.
- [ ] Cache integrity is verified before use.
- [ ] Cache eviction does not delete authoritative artifacts.
- [ ] Resource usage can be attributed to the relevant owner.
- [ ] Backup and restore procedures can recover a consistent state.

### Distributed deployment (P2)

- [ ] Artifacts can be cached on distributed execution nodes.

## 26. Dependencies and related specifications

The Data Plane is closely coupled to the following Zentronic specifications:

| Specification | Relationship |
|---|---|
| Platform Architecture Specification | Defines overall platform boundaries and deployment architecture |
| Universal Component Specification | Defines component packages and their storage requirements |
| Model Specification | Defines model artifacts, model metadata, and deployment references |
| Workflow Specification | Defines workflow input, output, and execution artifact handling |
| Security Specification | Defines authentication, authorization, encryption, isolation, and audit requirements |

The Data Plane is a foundational platform subsystem. Its resource identity, versioning, storage, and access contracts must remain stable enough for other subsystems to depend on without depending on the physical storage implementation.

## Important architectural contracts

1. Resource identity is not storage identity. A resource remains the same logical resource even if its physical storage location changes.
2. Artifact identity is not resource identity. A resource can contain multiple immutable artifacts and versions.
3. A cache is not authoritative storage. Cached artifacts can be evicted and reconstructed.
4. Shared storage is not shared authorization. Physical deduplication must never weaken tenant isolation.
5. Model artifacts are not model deployments. The Data Plane stores and distributes the weights; the Model subsystem manages their execution.

## 27. Foundational isolation obligations

Apply SEC-P01–P19 and Security section 30 upon ratification. Enforce ownership
and explicit grants on metadata, bytes, versions, signed URLs, exports, cache
keys, vector retrieval, deduplication and deletion. Tenant-aware relationships
MUST prevent cross-tenant references; account-private children inherit parent
visibility. Deduplication MUST NOT reveal another owner's content existence.
Bind encryption context to ownership and resource identity; test substitution,
revocation, namespace escape and tenant-scoped recovery. Future adapters
must pass these gates before acceptance.

Apply Security section 30.5 to any oversight access: require explicit scoped
policy authorization, preserve ownership and tenant boundaries, audit privileged
access and deny implicit delegation. Unsupported oversight paths fail closed.
