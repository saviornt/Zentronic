# Infrastructure Adapter Contracts

**Status:** Implemented contracts and initial adapters; CI [run #46382850961](https://github.com/saviornt/Zentronic/actions/runs/46382850961) passed on head `7a8d4e8a378bba05c038087dd7aacbbd2c65bbc4`.

Phase 1 defines provider-neutral contracts at the infrastructure boundary. Application and subsystem services depend on these contracts, while concrete providers are selected by the application composition root. This keeps local-first adapters replaceable without changing domain or API contracts.

## Adapter contracts

| Contract | Initial implementation | Consumers |
|---|---|---|
| `ArtifactStorage` | `FilesystemStorage` | Artifact service, artifact API streaming, storage lifecycle health |
| `SecretEncryption` | `LocalEncryptedSecrets` | Secret service, MFA, password-reset outbox payloads, key rotation |
| `TaskQueue` | `PostgresTaskQueue` | Task submission service and supervised platform worker |
| `EventTransport` | Deployment-provided transport | Outbox dispatcher |
| `ContainerRuntime` | No production provider in Phase 1 | Future runtime integration through the provider-neutral OCI contract |

## Ownership and injection

- `ArtifactStorage` is defined in `infrastructure/storage/interfaces.py`. The API, artifact service, container, and lifecycle subsystem use this contract. The lifecycle subsystem validates the contract rather than requiring the filesystem implementation.
- `SecretEncryption` is defined in `infrastructure/secrets/interfaces.py`. Secret, identity/MFA, and event-delivery services use this contract. `LocalEncryptedSecrets` remains the initial self-hosted provider and is constructed by the application composition root.
- `TaskQueue` is defined in `infrastructure/tasks/interfaces.py`. Task submission and worker execution consume it. The worker accepts an injected implementation; the composition root retains `PostgresTaskQueue` as the Phase 1 default.
- `EventTransport` remains the dispatcher boundary. Event persistence and dispatch lifecycle stay in platform infrastructure.
- `ContainerRuntime` defines the OCI provider-neutral lifecycle contract. Implementing container provisioning or isolated harness execution is intentionally deferred to Phase 5.

## Transaction and lifecycle rules

1. Contracts do not own database transactions. Services and adapters participate in the `AsyncSession` supplied by their caller; the caller commits or rolls back.
2. The task queue remains PostgreSQL-backed in Phase 1. The contract isolates consumers from its implementation without making task state ephemeral or moving authority to a transient broker. When a task records a service initiator, PostgreSQL requires the service identity to belong to the tenant that owns the task. A missing service initiator is valid for human-initiated and internal tasks.
3. Storage adapters own binary persistence and atomic stream behavior. Artifact metadata, authorization, versioning, and audit remain with the storage subsystem.
4. Encryption providers own authenticated encryption mechanics and key identifiers. Secret authorization, metadata, access auditing, and rotation orchestration remain with platform services.
5. Provider selection and lifecycle ownership remain in bootstrap. Domain services must not instantiate provider-specific clients or depend on provider SDK types.

## Compatibility and acceptance

- Protocols are runtime-checkable and strict type checking verifies structural compatibility.
- Unit acceptance uses a non-filesystem in-memory storage adapter, a replacement encryption provider, a task-queue test double, a runtime test double, and an event transport test double.
- Lifecycle acceptance initializes and starts the artifact-storage subsystem with a non-filesystem adapter.
- Task worker acceptance verifies that a replacement queue can be injected without changing worker behavior or handler contracts.

These contracts do not claim that a production object-store, external key-management service, broker, or OCI runtime provider has been implemented. Those adapters require their own specifications, security review, and acceptance tests when scheduled.
