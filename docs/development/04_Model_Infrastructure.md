# Phase 4 — Model Infrastructure

**Document ID:** 04_Model_Infrastructure  
**Version:** 0.1.0  
**Status:** Initial phase development plan  
**Parent Plan:** [00 - DEVELOPMENT_PLAN.md](00%20-%20DEVELOPMENT_PLAN.md)  
**Prerequisites:** [01_Platform_Foundation.md](01_Platform_Foundation.md); [03_Universal_Components_and_Data_Plane.md](03_Universal_Components_and_Data_Plane.md)  
**Governing Specifications:** [03 - Model Specification](../specs/03%20-%20Model%20Specification.md); [06 - Architecture Baseline](../specs/06%20-%20Architecture%20Baseline.md); [07 - Technical Architecture Decision Register](../specs/07%20-%20Technical%20Architecture%20Decision%20Register.md); [05 - Security Specification](../specs/05%20-%20Security%20Specification.md); [10 - Platform Backend API Specification](../specs/10%20-%20Platform%20Backend%20API%20Specification.md)  
**Phase Scope:** Implement model registration and metadata, provider adapters, capability profiles, normalized inference through the Model Gateway, and model deployment/endpoint management.

---

## 1. Purpose

Phase 4 delivers the Model subsystem as a provider- and runtime-independent platform capability. Harnesses, agents, workflows, and other authorized components must be able to request model capabilities without binding themselves to a specific provider, inference engine, hardware configuration, or deployment topology.

The subsystem must support Bring Your Own Model (BYOM) and self-hosted operation. Model metadata, artifacts, deployments, and endpoints remain distinct entities with distinct lifecycles.

## 2. Objectives

1. Implement model identity, registry, metadata, classification, modality, and capability declarations.
2. Reference immutable model artifacts managed by the Data Plane.
3. Implement provider adapters and initial integrations.
4. Implement configurable model profiles and capability-based routing.
5. Provide a normalized Model Gateway for inference and streaming.
6. Implement model runtime management, hardware compatibility, resource allocation integration, and deployment lifecycle.
7. Manage endpoints, health, security, credentials, and access.
8. Record model usage, deployment/inference metrics, and capability verification where available.
9. Expose stable model APIs and internal contracts to harnesses and workflows.

## 3. Scope

### 3.1 In scope

- Model, model artifact reference, model deployment, model endpoint, model provider, and model profile entities; support multiple simultaneous deployments where provider/runtime capacity permits.
- Model classification, modalities, capability declarations, and capability verification status.
- Model metadata sources and BYOM registration.
- Artifact references to immutable Data Plane versions and digests.
- Provider adapter interface for registration, endpoint validation, discovery, health, inference, streaming, usage, error normalization, and close.
- Initial integration priorities: Ollama, llama.cpp server, OpenAI-compatible APIs, and generic HTTP inference endpoints. These are integration targets, not mandatory dependencies.
- Capability-based profiles and routing constraints: locality, privacy, provider, hardware, latency, cost, availability, modalities, and context length.
- Model Gateway normalized request/response, streaming, cancellation, timeouts, request governance, and normalized errors.
- Tool-call request mediation by authorized Harness, Workflow, or MCP subsystems; model capability does not grant tool permissions.
- Model Runtime Manager and runtime adapter contracts.
- Hardware discovery and resource requirements, including CPU, memory, GPU, VRAM, storage, and node capacity where available.
- Deployment desired/observed state, lifecycle, resource release, endpoint registration, health, and recovery.
- Secure provider credentials via Secrets subsystem.
- Model evaluation and validation records, evaluator integration, and capability verification evidence.
- Usage and operational metadata with privacy-aware logging.

### 3.2 Out of scope

- General-purpose artifact storage or data access authority (Data Plane).
- General-purpose authentication, authorization, and secrets ownership (Security).
- Workflow execution or task orchestration (Workflow).
- Harness instance lifecycle or general-purpose runtime supervision (Harness Runtime).
- Resource scheduling authority; Model declares requirements and consumes allocation contracts from Resource Management when available.
- Mandatory model subscription or mandatory cloud inference provider.
- Distributed node scheduling and artifact replication beyond interfaces needed for future expansion (Phase 6).

## 4. Governing decisions and boundaries

- TADR-027: provider adapter architecture.
- TADR-028: capability-based model profiles.
- TADR-029: model artifact and runtime separation.
- TADR-022 pgvector and TADR-023 analytical stack are P1 operational/data capabilities, not prerequisites for core model registry/inference.
- Document 06 assigns model registration, metadata, provider integration, profiles, inference gateway, and deployment management to Model.
- Data Plane owns artifact bytes, immutable versions, metadata catalog, and access mediation.
- Security owns identity, authorization, secrets, and audit.
- Resource Management owns allocation/scheduling decisions; Model validates requirements and reports consumption.
- Harness Runtime owns harness runtime execution; Model Runtime Manager owns model-specific deployment/runtime lifecycle and integrates with the runtime abstraction where applicable.

## 5. Workstreams

### 5.1 Model identity, registry, and metadata

- Implement model registration independently of deployment.
- Track publisher/source, model family, architecture, modalities, supported tasks, license, provenance, context and resource characteristics as specified.
- Distinguish model identity from artifact, deployment, provider, profile, and endpoint.
- Support multiple artifact formats, quantizations, and revisions associated with a model.
- Record capability declarations separately from verified capability evidence.

### 5.2 Artifact integration and BYOM

- Reference Data Plane artifacts by stable resource/version identity and digest.
- Verify artifact integrity before deployment or conversion.
- Support BYOM registration from local artifacts, external registries, and user-provided endpoints as specified.
- Allow external endpoints to exist without a Zentronic-managed deployment.
- Ensure model registration does not imply a platform subscription or charge.
- Preserve artifacts after deployment removal where retention policy requires.

### 5.3 Provider adapters

- Define provider adapter protocol and capability discovery.
- Normalize endpoint validation, authentication, model discovery, health, inference, streaming, usage, and errors.
- Implement initial adapter priorities: Ollama, llama.cpp server, OpenAI-compatible API, generic HTTP endpoint.
- Support adapters that omit optional capabilities and report unsupported features explicitly.
- Keep provider-specific request/response details behind the adapter boundary.

### 5.4 Profiles and capability routing

- Implement configurable functional profiles (initial categories may include general, reasoning, coding, embedding, vision, audio transcription/generation, reranking, and classification).
- Express required capabilities, modalities, minimum context, streaming, provider restrictions, locality/privacy, latency, cost, hardware, and availability.
- Resolve authorized requests using profile configuration, capability compatibility, deployment availability, provider health, resource constraints, and routing policy.
- Make routing decisions observable and explainable.
- Enforce local-only/data-locality restrictions; never silently route sensitive requests to external providers.
- Ensure fallback models satisfy the same capability, authorization, locality, and cost constraints; do not silently reduce required capabilities.

### 5.5 Model Gateway and inference

- Implement normalized Pydantic v2 request/response contracts.
- Authenticate and authorize calling component/harness/workflow identity.
- Resolve explicit model or profile request.
- Apply request limits, timeouts, retries, concurrency and isolation policies.
- Normalize provider output, usage, finish reason, timing, and error metadata.
- Support streaming when provider/model capability allows, including ordering, cancellation, interruption, and completion tracking.
- Redact sensitive input/output and avoid unnecessary retention.
- Treat model-generated tool requests as proposals; execution must be mediated and independently authorized by the appropriate subsystem.

### 5.6 Runtime and deployment management

- Define model runtime adapter contracts and capability declarations.
- Support local process, container, remote service, or externally managed endpoint modes as appropriate.
- Validate supported formats, quantization, architectures, modalities, streaming, structured output, GPU/CPU acceleration, and loading behavior.
- Discover available hardware and resource capacity; distinguish total from currently available resources.
- Validate deployment requirements before allocation.
- Implement deployment lifecycle states and desired/observed state.
- Sequence artifact resolution, integrity validation, runtime compatibility, resource allocation, provisioning, model loading, health checks, endpoint registration, and availability publication.
- Release allocated resources on failed deployment where possible.
- Keep model artifact retention independent of deployment lifecycle.

### 5.7 Endpoint, security, and usage

- Register endpoint identities, protocols, authentication, health, and availability.
- Protect provider credentials through Secrets subsystem.
- Enforce endpoint and model access policies.
- Isolate requests by caller/organization and enforce limits.
- Record inference/deployment metrics and provider usage where available.
- Respect privacy requirements and avoid recording sensitive content by default.
- Expose capability verification/evaluation records without treating declared capability as verified truth.

### 5.8 Model evaluation and validation

- Define evaluation purposes and records separately from model identity and deployment state.
- Integrate authorized evaluation datasets and immutable snapshots through the Data Plane.
- Record evaluator identity/version, model/artifact/deployment references, evaluation configuration, results, and provenance.
- Support capability verification as evidence with status and provenance; a declared capability must not be treated as verified solely because it appears in metadata.
- Keep evaluation execution within authorized evaluator/workflow/runtime contracts; the Model subsystem owns model evaluation integration and records, not the evaluator component's internal lifecycle.

### 5.9 API and integration

- Implement model registration/discovery, provider management, profile management, deployment management, endpoint management, evaluation records, and inference APIs.
- Provide internal service interfaces for Workflow and Harness Runtime.
- Maintain API versioning, OpenAPI, idempotency, async operation, error, and observability conventions from Document 10.

## 6. Dependencies and sequencing

| Workstream | Depends on | Enables |
|---|---|---|
| Registry/metadata | Phase 1 persistence/security/API | Model discovery |
| Artifact/BYOM | Phase 3 Data Plane and Security | Reproducible model management |
| Provider adapters | Secrets, typed contracts | Normalized provider connectivity |
| Profiles/routing | Registry, capabilities, provider health | Provider-independent model selection |
| Gateway | Authorization, profiles, adapters | Model invocation |
| Runtime/deployments | Data Plane, runtime interface, resource contracts | Managed local deployment |
| Endpoints/usage | Gateway and deployment | Operational model services |
| API integration | API foundation | Harness/workflow consumers |

Provider adapters and registry can progress in parallel after the model entities and interfaces are stable. Runtime management must not be required for externally managed endpoints.

## 7. Proposed pull-request sequence

1. Model entities, identifiers, metadata, and registry.
2. Model artifact references and Data Plane integration.
3. BYOM registration and external endpoint representation.
4. Provider adapter contracts and health/error normalization.
5. Initial provider integrations.
6. Capability declarations and verification status.
7. Model profiles and routing policy.
8. Model Gateway normalized request/response.
9. Streaming, cancellation, timeouts, and request governance.
10. Runtime manager and capability contracts.
11. Hardware discovery and resource requirement validation.
12. Deployment lifecycle, provisioning, and endpoint management.
13. Model evaluation records, evaluator integration, and capability verification evidence.
14. Secrets, authorization, usage metrics, and audit integration.
15. Workflow/harness API integration and end-to-end acceptance.

## 8. Testing and validation

- **Unit:** entity/schema validation, adapter capability mapping, profile matching, routing/fallback, request normalization, lifecycle transitions, resource validation.
- **Contract:** provider adapters, Model Gateway, Data Plane artifact references, Secrets interface, Workflow/Harness integration.
- **Integration:** initial provider connections, local runtime/deployment, external endpoint registration, streaming, secrets, endpoint health.
- **Security:** authorization, local-only routing, credential redaction, tool-call mediation, cross-organization isolation.
- **Failure:** provider outage, malformed response, stream interruption, runtime crash, artifact corruption, insufficient resources, failed deployment cleanup.
- **Performance:** request limits, concurrency, timeout, streaming behavior, model loading/unloading.
- **Architecture:** model artifacts not stored outside Data Plane; model execution not performed by workflow; model tool calls do not grant tool authority.

## 9. Phase acceptance criteria

These criteria define required outcomes. Completion status and evidence are tracked only in [Milestones Task List](Milestones%20Task%20List.md); do not maintain duplicate progress checkboxes in this phase plan.


- Models can be registered independently of deployments.
- Model artifacts are referenced through Data Plane immutable versions and digests.
- BYOM registration works without a Zentronic model subscription.
- Initial provider adapters can register and validate supported endpoint types.
- Provider credentials are stored and retrieved through Security.
- Model capabilities and modalities can be declared and verification evidence/status recorded.
- Model evaluation records can reference immutable model artifacts, evaluation datasets/snapshots, evaluator versions, and results.
- Profiles can be configured and resolved by authorized consumers.
- Routing respects capabilities, authorization, provider health, locality, privacy, and configured constraints.
- Fallback does not silently reduce required capability or violate policy.
- Model Gateway returns normalized inference responses.
- Streaming is supported where provider/model capabilities permit.
- Timeouts, cancellation, request limits, and normalized errors work.
- Tool calls are mediated by authorized subsystems.
- Deployments can be independently created, observed, stopped, and removed.
- Hardware/resource compatibility is checked before managed deployment.
- Resource limits and allocations are respected through the appropriate platform contract.
- Endpoints expose health and access controls.
- Model usage and operational metrics are recorded where available.
- Removing a deployment does not implicitly delete its model artifact.
- External provider failures are reported consistently.
- No model receives automatic access to platform tools, data, or secrets.

## 10. Risks and controls

| Risk | Control |
|---|---|
| Provider lock-in | Normalized adapter contract and Model Gateway |
| Artifact/deployment confusion | Separate model, artifact, deployment, endpoint entities and lifecycles |
| Capability treated as permission | Enforce Security authorization independently |
| Unsafe fallback | Preserve required capabilities, locality, privacy, and cost constraints |
| Unbounded hardware allocation | Validate and enforce resource requirements through Resource Management |
| Secret leakage | Secrets subsystem, scoped access, redaction, no credentials in manifests/logs |
| Model-generated tool execution | Require Harness/Workflow/MCP mediation and authorization |
| Runtime implementation coupling | Model-specific runtime adapter contract; no vendor objects in domain services |

## 11. Completion and handoff

Phase 4 is complete when the acceptance criteria demonstrate that authorized platform workloads can discover and invoke models through normalized interfaces and that managed deployments have explicit, observable lifecycles.

**Handoff to Phase 5:** Model deployments and harness execution must use the agreed runtime/resource interfaces. Phase 5 provides robust harness runtime isolation, supervision, operational telemetry, backup/recovery, and maturity; it does not transfer model registry or inference ownership to Harness Runtime.
