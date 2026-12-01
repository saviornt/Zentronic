# Model Specification

**Product:** Zentronic — An AI Harness Platform  
**Document ID:** Model Specification  
**Version:** 0.1.0  
**Status:** Initial technical specification draft  
**Parent Specification:** Platform Architecture Specification  
**Scope:** Model registration, metadata, artifact management, provider integration, inference interfaces, model deployment, runtime management, model profiles, resource allocation, and model lifecycle.

---

## 1. Purpose

The Model Specification (ZMS) defines how Zentronic discovers, registers, manages, deploys, and provides access to AI models.

The Model subsystem provides a unified interface for harnesses, agents, workflows, and other platform components to consume AI capabilities without depending directly on a specific model provider, inference engine, hardware configuration, or deployment topology.

The subsystem must support:

- Locally hosted models.
- Self-hosted inference servers.
- Remote inference APIs.
- User-provided model endpoints.
- Model artifacts managed by the Zentronic Data Plane.
- Third-party model registries.
- Custom model runtimes.
- Multiple simultaneous deployments.
- Model routing and selection.
- Hardware-aware deployment.
- Model-specific configuration.
- Model evaluation and compatibility testing.

The system must accommodate models with different architectures, modalities, licensing conditions, hardware requirements, and inference interfaces.

### 1.1 Design principles

1. **BYOM first-class:** Users must be able to register and use their own models and endpoints.
2. **Provider independence:** Components must not be tightly coupled to a particular inference provider.
3. **Runtime independence:** Model management must not assume that every model runs through the same inference engine.
4. **Artifact separation:** Model metadata, model artifacts, deployments, and endpoints are distinct entities.
5. **Capability-based selection:** Models should be selectable by capabilities and requirements rather than only by model names.
6. **Hardware awareness:** Deployment decisions must account for actual hardware and resource availability.
7. **Explicit resource governance:** Model deployments must have measurable and configurable resource limits.
8. **Version reproducibility:** Deployments must reference immutable model and configuration versions.
9. **Extensibility:** New model formats, inference engines, providers, and modalities must be supported through adapters.
10. **No mandatory cloud dependency:** The subsystem must operate fully in a self-hosted environment.

## 2. Architectural boundaries

The Model subsystem is responsible for model discovery, registration, compatibility, deployment coordination, runtime management, inference routing, and model-specific observability.

It integrates with the following platform subsystems:

| Subsystem | Responsibility |
|---|---|
| Universal Component | Defines model package registration and distribution contracts |
| Data Plane | Stores model artifacts, configurations, and related files |
| Security | Controls credentials, permissions, endpoint access, and audit |
| Workflow | Requests model inference and coordinates model-dependent tasks |
| Harness Runtime | Provides model capabilities to harness instances |
| Resource Manager | Tracks hardware and compute availability |
| Observability | Collects model runtime and inference metrics |

The Model subsystem must not assume ownership of general-purpose storage, authentication, billing, or workflow execution.

## 3. Core entity model

The Model subsystem MUST distinguish the following entities.

### 3.1 Model

A model is a logical AI model identity.

Examples:

- A particular Qwen model family and release.
- A Llama-based model.
- A specialized embedding model.
- A vision-language model.
- A fine-tuned model derived from another model.

The model identity describes what the model is, independently of where it is stored or executed.

### 3.2 Model artifact

A model artifact is a stored, versioned collection of files required to use or deploy a model.

Examples:

- Model weights.
- Quantized weights.
- Tokenizers.
- Model configurations.
- Adapters.
- Auxiliary encoders.
- Runtime-specific conversion files.

Model artifacts are managed by the Data Plane.

A model may have multiple artifacts representing different formats, quantizations, architectures, or runtime compatibility targets.

### 3.3 Model deployment

A model deployment is an instantiated execution of a model using a specific artifact, runtime, configuration, and resource allocation.

A single model may have multiple deployments.

For example, the same model could be deployed:

- On a local GPU.
- On a CPU-only node.
- On a dedicated remote GPU node.
- Through a managed inference provider.

Deployments must be independently identifiable and manageable.

### 3.4 Model endpoint

A model endpoint is the interface through which authorized consumers invoke a model deployment or external provider.

A deployment may expose one or more endpoints.

An endpoint may also represent an externally hosted model that Zentronic does not manage directly.

### 3.5 Model provider

A provider is an inference source or service that makes a model available.

Provider types include:

- Local inference runtime.
- Self-hosted inference server.
- Managed cloud inference API.
- User-managed external endpoint.
- Custom inference adapter.

### 3.6 Model profile

A model profile describes a functional role or capability requirement.

Examples:

- `reasoning`
- `coding`
- `general`
- `embedding`
- `vision`
- `audio-transcription`
- `audio-generation`
- `reranking`
- `classification`

Profiles allow components to request capabilities without hardcoding a specific provider or model identifier.

### 3.7 Entity relationship overview

```text
Model
  |
  +-- Model Artifacts
  |     |
  |     +-- Weight Files
  |     +-- Tokenizers
  |     +-- Configurations
  |     +-- Adapters
  |
  +-- Deployments
  |     |
  |     +-- Runtime
  |     +-- Resource Allocation
  |     +-- Configuration
  |     +-- Endpoints
  |
  +-- Profiles
  |
  +-- Evaluations
```

External providers may expose endpoints without a Zentronic-managed model artifact or deployment.

## 4. Model classification

The Model subsystem must support models across different functional categories and modalities.

### 4.1 Functional categories

Initial categories SHOULD include:

| Category | Description |
|---|---|
| Language Model | Text generation and language understanding |
| Reasoning Model | Models optimized for reasoning-oriented tasks |
| Coding Model | Models specialized for software development |
| Embedding Model | Converts inputs into vector representations |
| Reranking Model | Scores and reorders retrieval results |
| Vision Model | Image understanding and visual analysis |
| Audio Model | Speech recognition, synthesis, and audio processing |
| Multimodal Model | Supports multiple input or output modalities |
| Classification Model | Categorization and prediction |
| Specialized Model | Domain-specific model functionality |

The category system must be extensible.

### 4.2 Modality definitions

A model should declare supported input and output modalities.

Examples:

- Text.
- Image.
- Audio.
- Video.
- Structured data.
- Vector embeddings.

Input and output modalities must be represented separately.

For example, a model may accept text and images but return text only.

### 4.3 Capability declarations

Models may declare capabilities such as:

- Text generation.
- Structured output.
- Tool calling.
- Function calling.
- Vision understanding.
- Audio transcription.
- Audio generation.
- Embedding generation.
- Reranking.
- Streaming responses.
- Long-context processing.

Declared capabilities must be distinguished from verified capabilities.

The platform should allow capability metadata to indicate whether a capability is:

- Provider-declared.
- Runtime-reported.
- Platform-tested.
- Administratively verified.

A model must not be assumed to support a capability merely because its name or description suggests it does.

## 5. Model metadata

Every registered model MUST have a stable platform identity.

### 5.1 Model identity

A model record should contain:

- Stable model ID.
- Model name.
- Publisher or author.
- Model family.
- Model version.
- Description.
- Functional categories.
- Supported modalities.
- Declared capabilities.
- License information.
- Source information.
- Model lineage.
- Registration timestamp.

A proposed identity format is UUIDv7.

### 5.2 Model metadata schema

The following is an illustrative conceptual schema.

```yaml
model:
  id: "0196f47a-7a8c-7d9e-a4f1-3e2c8f6a91b0"

  identity:
    name: "Example Model"
    publisher: "Example Publisher"
    family: "example-family"
    version: "1.0.0"

  classification:
    categories:
      - language
      - reasoning

    modalities:
      input:
        - text
      output:
        - text

  capabilities:
    declared:
      - text-generation
      - structured-output
      - tool-calling

  architecture:
    type: "transformer"
    parameters: 8000000000
    context_length: 32768

  licensing:
    identifier: "Apache-2.0"
    commercial_use: true

  source:
    registry: "external"
    reference: "publisher/model-name"

  artifacts:
    - artifact_id: "artifact-id"
      format: "safetensors"
      quantization: "none"

  status: "registered"
```

The final schema must be implemented using Pydantic v2 and support category-specific extensions.

### 5.3 Metadata sources

Model metadata may originate from:

- User registration.
- Model publishers.
- External model registries.
- Model package manifests.
- Runtime inspection.
- Automated model analysis.
- Platform compatibility testing.

Metadata must preserve its source and verification status.

The platform should not silently overwrite user-provided metadata with externally retrieved values.

## 6. Model artifact management

Model artifacts are stored through the Data Plane.

### 6.1 Artifact requirements

The Model subsystem must support:

- Multiple artifact formats.
- Multiple quantizations.
- Multiple model revisions.
- Auxiliary model files.
- Tokenizers and configuration files.
- Model adapters.
- Runtime-specific artifacts.
- Immutable artifact references.
- Artifact integrity verification.

### 6.2 Supported formats

The initial architecture SHOULD accommodate:

| Format | Typical use |
|---|---|
| Safetensors | Model weight storage |
| GGUF | Quantized model deployment, particularly with llama.cpp |
| ONNX | Runtime-independent model representation |
| PyTorch | Model development and execution |
| Hugging Face-style repositories | Model and tokenizer packaging |
| Runtime-specific formats | Specialized inference engines |

Format support depends on the selected runtime adapter.

The platform must not claim universal compatibility merely because an artifact can be stored.

### 6.3 Artifact relationships

A model may have multiple artifacts associated with it.

For example:

```text
Example Model
  |
  +-- Full precision weights
  |
  +-- FP16 weights
  |
  +-- Q8 quantization
  |
  +-- Q5 quantization
  |
  +-- Q4 quantization
  |
  +-- Tokenizer
  |
  +-- Configuration
```

Each artifact must have its own immutable identity and digest.

The Model subsystem must retain relationships between artifacts belonging to the same model revision.

### 6.4 Artifact sharing

Multiple harnesses may consume the same authorized model artifact.

The Data Plane may store the artifact once and distribute it through shared storage and node-level caches.

Model deployments may independently load the same artifact using different configurations or resource allocations.

## 7. Model providers and inference adapters

Zentronic must abstract model inference providers through a consistent adapter interface.

### 7.1 Provider categories

The platform must support:

1. Local inference engines.
2. Self-hosted inference servers.
3. External managed inference APIs.
4. User-provided OpenAI-compatible endpoints.
5. Custom provider implementations.

Providers may be registered independently of model artifacts.

### 7.2 Initial provider integrations

The initial implementation SHOULD prioritize:

- Ollama.
- llama.cpp server.
- OpenAI-compatible APIs.
- Generic HTTP inference endpoints.

Additional integrations may include:

- vLLM.
- Hugging Face TGI.
- ONNX Runtime.
- Other specialized inference engines.

These are integration targets, not mandatory dependencies.

### 7.3 Provider adapter responsibilities

A provider adapter should implement:

- Provider registration.
- Endpoint validation.
- Authentication configuration.
- Model discovery where supported.
- Capability discovery where supported.
- Health checks.
- Inference requests.
- Streaming inference.
- Usage reporting where available.
- Error normalization.
- Provider-specific configuration.

Adapters must not expose provider-specific implementation details to ordinary harness consumers.

### 7.4 Adapter interface

The following is a proposed conceptual interface.

```python
from typing import Protocol


class ModelProviderAdapter(Protocol):

    async def discover_models(self):
        ...

    async def validate_connection(self):
        ...

    async def health_check(self):
        ...

    async def generate(self, request):
        ...

    async def stream_generate(self, request):
        ...

    async def get_usage(self, request_id: str):
        ...

    async def close(self):
        ...
```

Actual provider adapters may implement additional capabilities.

The platform must support adapters that do not implement every optional operation.

## 8. Bring Your Own Model (BYOM)

BYOM is a foundational Zentronic capability.

Users must be able to register models they already own, operate, or have access to without purchasing a Zentronic model subscription.

### 8.1 BYOM sources

Users may register:

- Locally installed Ollama models.
- llama.cpp model files and endpoints.
- Self-hosted inference servers.
- OpenAI-compatible APIs.
- Other external inference endpoints.
- Custom model artifacts.
- Private model registries.
- Fine-tuned models.

### 8.2 BYOM registration

A BYOM registration process SHOULD support:

1. Selecting a provider type.
2. Supplying an endpoint or local runtime reference.
3. Providing credentials through the Security subsystem.
4. Testing connectivity.
5. Discovering available models where supported.
6. Selecting or registering a model.
7. Retrieving available metadata.
8. Validating declared capabilities.
9. Assigning model profiles.
10. Making the model available to authorized consumers.

The platform must allow manual registration when automatic discovery is unavailable.

### 8.3 BYOM pricing boundary

The platform must not impose a Zentronic model license fee merely because a user registers their own model.

Any costs charged by external providers remain the responsibility of the user unless a separately defined managed service arrangement applies.

BYOM must not be artificially restricted to a premium subscription tier.

### 8.4 BYOM security

Credentials must be managed through the Security subsystem.

The platform must not:

- Store credentials in model metadata.
- Expose provider credentials to harnesses by default.
- Log API keys.
- Place credentials in container images.
- Return credentials through model discovery APIs.

## 9. Model profiles and capability routing

Model profiles provide an abstraction between model consumers and specific model deployments.

### 9.1 Profile purpose

A harness should be able to request a model for a functional role without knowing the underlying provider.

For example:

```yaml
model_requirements:
  profile: "coding"
  required_capabilities:
    - text-generation
    - structured-output

  preferences:
    streaming: true
    minimum_context_length: 32768

  constraints:
    allowed_providers:
      - local
    maximum_latency_ms: 30000
```

The model gateway resolves this request to an authorized and compatible deployment.

### 9.2 Initial profile categories

The platform SHOULD support:

- `general`
- `reasoning`
- `coding`
- `embedding`
- `vision`
- `audio-transcription`
- `audio-generation`
- `reranking`
- `classification`

Profiles must be user-configurable and extensible.

### 9.3 Profile configuration

A profile may define:

- Preferred model.
- Fallback models.
- Required capabilities.
- Input and output modalities.
- Minimum context length.
- Maximum latency.
- Cost preferences.
- Provider restrictions.
- Data locality requirements.
- Hardware restrictions.
- Privacy requirements.
- Availability requirements.

### 9.4 Routing behavior

The Model Gateway should resolve a request using:

1. Caller authorization.
2. Profile configuration.
3. Required capabilities.
4. Model compatibility.
5. Deployment availability.
6. Provider health.
7. Resource constraints.
8. User-defined routing preferences.
9. Applicable cost policies.

Routing decisions must be observable and explainable.

The platform must not silently route sensitive workloads to an external provider when local-only execution has been required.

### 9.5 Fallback behavior

Fallback models may be configured.

Fallback selection must respect the same security, capability, data locality, and cost restrictions as the primary selection.

A fallback must not silently reduce required capabilities.

For example, a request requiring image input must not fall back to a text-only model.

## 10. Model Gateway

The Model Gateway provides a unified inference interface for platform components.

### 10.1 Responsibilities

The gateway must:

- Accept normalized inference requests.
- Authenticate the requesting component.
- Authorize model access.
- Resolve model profiles.
- Select an appropriate endpoint.
- Apply request policies.
- Normalize provider responses.
- Support streaming.
- Record request metadata.
- Collect usage information where available.
- Apply configured timeouts and limits.
- Normalize errors.

### 10.2 Inference request

A conceptual request structure:

```python
class ModelRequest:
    profile: str | None
    model_id: str | None

    input: object

    parameters: dict

    streaming: bool = False

    timeout_seconds: int | None = None

    metadata: dict = {}
```

The final request schema must use Pydantic v2.

The gateway must support structured request types for different model modalities rather than forcing every model into a text-only interface.

### 10.3 Inference response

The normalized response should support:

- Request ID.
- Resolved model identity.
- Deployment identity.
- Provider identity.
- Output content.
- Structured output.
- Finish reason.
- Usage information.
- Timing information.
- Error information.

Provider-specific fields may be preserved in an explicitly namespaced extension field.

### 10.4 Streaming

The gateway must support streaming responses when the provider and model support them.

Streaming must:

- Preserve response ordering.
- Support cancellation.
- Handle interrupted connections.
- Enforce request timeouts.
- Record completion or failure.
- Avoid retaining sensitive output unnecessarily.

### 10.5 Tool calling

The Model Gateway may expose tool-calling capabilities.

However, model-generated tool requests must not execute directly.

Tool execution must be mediated by the appropriate harness, workflow, or MCP subsystem, with authorization enforced independently.

A model declaring tool-calling support does not receive tool permissions.

## 11. Model runtime management

The Model Runtime Manager controls Zentronic-managed model deployments.

### 11.1 Responsibilities

The Runtime Manager must support:

- Runtime registration.
- Runtime discovery.
- Runtime compatibility checks.
- Model artifact loading.
- Model unloading.
- Deployment creation.
- Deployment termination.
- Resource allocation.
- Runtime configuration.
- Health monitoring.
- Runtime recovery.
- Deployment status reporting.

### 11.2 Runtime abstraction

Runtime adapters should isolate model management from the underlying inference engine.

The initial architecture should support runtime adapters for:

- Ollama.
- llama.cpp.
- OpenAI-compatible self-hosted servers.
- Other supported inference engines.

A runtime adapter may manage a local process, container, remote service, or externally managed deployment.

Not all providers support platform-managed deployment lifecycle operations.

### 11.3 Runtime capabilities

Each runtime should declare supported features:

- Supported model formats.
- Supported quantization methods.
- Supported architectures.
- Supported modalities.
- Streaming support.
- Tool calling.
- Structured output.
- GPU acceleration.
- CPU execution.
- Multi-GPU support.
- Parallel requests.
- Dynamic model loading.
- Dynamic model unloading.

Compatibility must be verified rather than assumed.

## 12. Hardware discovery and resource allocation

Model deployments must account for available hardware and resource constraints.

### 12.1 Hardware discovery

The platform should collect:

- CPU architecture.
- CPU core count.
- Available memory.
- GPU devices.
- GPU vendor.
- GPU architecture.
- GPU memory.
- Available GPU memory where measurable.
- Supported acceleration APIs.
- Storage capacity.
- Node availability.

Hardware discovery must support heterogeneous nodes.

### 12.2 Resource requirements

A deployment may declare:

- Minimum CPU requirements.
- Recommended CPU requirements.
- Minimum system memory.
- Recommended system memory.
- Minimum GPU memory.
- Recommended GPU memory.
- GPU compute requirements.
- Storage requirements.
- Network requirements.

The platform should distinguish minimum viable requirements from recommended requirements.

### 12.3 Resource allocation

The Runtime Manager must allocate resources according to:

- Available node capacity.
- User configuration.
- Deployment priority.
- Resource quotas.
- Runtime requirements.
- Existing workloads.
- Scheduling policies.

The platform must not assume that advertised hardware capacity equals currently available capacity.

### 12.4 GPU management

GPU allocation should account for:

- Device identity.
- Device memory.
- Concurrent workloads.
- Runtime compatibility.
- GPU sharing restrictions.
- Explicit allocation policies.

The platform should support exclusive allocation and controlled shared allocation where the runtime and hardware support it.

### 12.5 Model loading

Model loading must be an explicit lifecycle operation.

The platform should support configurable policies:

- Load on demand.
- Keep loaded.
- Unload after inactivity.
- Preload during startup.
- Load according to scheduled workload requirements.

Model loading and unloading must not occur unpredictably without respecting deployment policies.

## 13. Deployment lifecycle

Model deployments require an explicit lifecycle state machine.

### 13.1 Proposed states

- `registered`
- `validating`
- `validated`
- `queued`
- `provisioning`
- `loading`
- `starting`
- `running`
- `degraded`
- `unloading`
- `stopping`
- `stopped`
- `failed`
- `suspended`
- `updating`
- `removing`
- `removed`

Not every provider supports every lifecycle state.

Externally managed endpoints may have a simpler lifecycle because Zentronic does not control their underlying runtime.

### 13.2 Deployment creation

A typical deployment sequence:

1. Validate model identity.
2. Resolve the exact model artifact version.
3. Verify artifact integrity.
4. Validate runtime compatibility.
5. Discover eligible execution nodes.
6. Validate hardware and resource requirements.
7. Resolve runtime configuration.
8. Allocate resources.
9. Provision runtime resources.
10. Load the model.
11. Start the deployment.
12. Perform health checks.
13. Register the endpoint.
14. Publish deployment availability.

A failed deployment must release allocated resources where possible.

### 13.3 Desired and observed state

The platform should distinguish:

- Desired deployment state.
- Observed runtime state.

This allows the platform to detect and reconcile situations where a deployment is expected to run but its runtime has failed.

### 13.4 Deployment configuration

Configuration may include:

- Context length.
- Batch size.
- Parallel request limits.
- Sampling parameters.
- GPU allocation.
- CPU thread count.
- Memory limits.
- Model-specific settings.
- Runtime-specific settings.
- Quantization selection.

Configuration must be validated against model and runtime capabilities.

## 14. Model endpoint management

A deployment endpoint provides the inference interface.

### 14.1 Endpoint identity

Every platform-managed endpoint must have a stable identifier.

The endpoint record should reference:

- Model identity.
- Model artifact version.
- Deployment identity.
- Provider identity.
- Runtime identity.
- Supported capabilities.
- Availability state.
- Access policy.

### 14.2 Endpoint protocols

The platform should provide a normalized internal inference interface.

Adapters may expose or consume:

- OpenAI-compatible chat completion interfaces.
- OpenAI-compatible embedding interfaces.
- Provider-native HTTP interfaces.
- Streaming protocols.
- Specialized modality-specific interfaces.

The platform must not claim full protocol compatibility where only a subset is implemented.

### 14.3 Endpoint security

Endpoints must require authenticated access unless explicitly configured otherwise.

Public exposure must be an explicit administrative decision.

Credentials and access tokens must be managed by the Security subsystem.

### 14.4 Endpoint health

The Model subsystem must monitor:

- Endpoint availability.
- Runtime health.
- Response latency.
- Error rate.
- Queue depth where available.
- Active request count.
- Deployment state.

Health checks must not require expensive inference operations unless explicitly configured.

## 15. Inference policies and request governance

Inference requests must be subject to configurable platform policies.

### 15.1 Request limits

The platform SHOULD support:

- Request timeouts.
- Maximum input size.
- Maximum output tokens.
- Concurrent request limits.
- Per-component rate limits.
- Per-model rate limits.
- Queue limits.
- Cancellation.
- Retry policies.

### 15.2 Retry behavior

Retries must be controlled and observable.

The platform must avoid automatically retrying requests where doing so could create duplicate side effects through external providers or custom endpoints.

### 15.3 Request isolation

The gateway must ensure that request metadata, credentials, and response data are scoped to the requesting principal.

One component must not be able to inspect another component's inference requests unless explicitly authorized.

### 15.4 Context management

The Model subsystem may expose context-length information and token accounting.

However, persistent conversation state and application memory belong to the relevant harness or application subsystem.

The Model subsystem must not automatically retain all inference prompts and responses.

## 16. Model evaluation and validation

The platform SHOULD provide a standardized model evaluation interface.

### 16.1 Evaluation purposes

Evaluation may be used to assess:

- Capability support.
- Runtime compatibility.
- Inference correctness.
- Performance.
- Latency.
- Throughput.
- Resource consumption.
- Structured output reliability.
- Tool-calling behavior.
- Model quality against a defined dataset.

### 16.2 Evaluation records

An evaluation record should include:

- Model identity.
- Artifact version.
- Runtime identity and version.
- Deployment configuration.
- Hardware configuration.
- Evaluation dataset snapshot.
- Evaluation procedure.
- Results.
- Timestamp.
- Evaluator identity.

Results must be associated with the exact model and runtime configuration used.

### 16.3 Capability verification

The platform should distinguish advertised capability from tested capability.

A model may be registered before evaluation, but the user interface and routing system should indicate whether relevant capabilities have been verified.

### 16.4 Evaluator integration

Evaluators are separate Zentronic components.

The Model subsystem provides the model and deployment interfaces; evaluators perform their own evaluation logic and store results through the Data Plane.

## 17. Observability and usage accounting

The Model subsystem must expose operational metrics.

### 17.1 Deployment metrics

Where available:

- Deployment uptime.
- Load duration.
- Unload duration.
- Memory consumption.
- GPU memory consumption.
- CPU utilization.
- GPU utilization.
- Runtime health.
- Restart count.
- Queue depth.

### 17.2 Inference metrics

Where available:

- Request count.
- Successful requests.
- Failed requests.
- Input tokens.
- Output tokens.
- Time to first token.
- Total response latency.
- Tokens per second.
- Queue waiting time.
- Concurrent requests.
- Cancellation count.

Provider-specific usage reporting may be incomplete or approximate.

The platform must identify the source and reliability of reported usage.

### 17.3 Privacy

The platform must not require permanent prompt and response logging for basic observability.

By default, observability should record operational metadata rather than full inference content.

Content logging, if supported, must be explicitly configured and governed by Security policies.

### 17.4 Billing and metering

The Model subsystem should provide usage records for the billing subsystem.

Potential metered dimensions include:

- Input tokens.
- Output tokens.
- Inference requests.
- GPU time.
- CPU time.
- Dedicated deployment time.
- Model storage.
- Managed provider usage.

BYOM usage must be distinguishable from Zentronic-provided managed inference.

The platform must not invent usage measurements when a provider does not expose them.

## 18. Model security and trust

Detailed security requirements belong to the Zentronic Security Specification.

The Model subsystem must nevertheless enforce:

1. Model artifact integrity verification.
2. Provider identity validation.
3. Credential isolation.
4. Authenticated endpoint access.
5. Model-specific permissions.
6. Deployment resource restrictions.
7. Runtime isolation.
8. Auditability of administrative operations.
9. Explicit external-provider routing policies.
10. Controlled model artifact ingestion.
11. No automatic execution of untrusted model artifacts.
12. No implicit access to platform tools or secrets.

Model-generated content must always be treated as untrusted input by downstream components.

A model's capabilities do not grant it permissions.

## 19. API specification

The Model subsystem should expose a versioned API.

The following are domain operation examples. Document 10 is authoritative for canonical external REST routes. In particular, the backend API catalog uses `/api/v1/model-invocations` for invocation resources; generation, streaming, embeddings, and reranking are operation modes, not competing top-level route families.

### 19.1 Model registration and discovery

```text
/api/v1/models
/api/v1/models/{model_id}
/api/v1/models/{model_id}/metadata
/api/v1/models/{model_id}/artifacts
/api/v1/models/{model_id}/evaluations
```

### 19.2 Provider management

```text
/api/v1/model-providers
/api/v1/model-providers/{provider_id}
/api/v1/model-providers/{provider_id}/health
/api/v1/model-providers/{provider_id}/models
```

### 19.3 Deployment management

```text
/api/v1/model-deployments
/api/v1/model-deployments/{deployment_id}
/api/v1/model-deployments/{deployment_id}/start
/api/v1/model-deployments/{deployment_id}/stop
/api/v1/model-deployments/{deployment_id}/restart
/api/v1/model-deployments/{deployment_id}/health
```

### 19.4 Endpoint management

```text
/api/v1/model-endpoints
/api/v1/model-endpoints/{endpoint_id}
/api/v1/model-endpoints/{endpoint_id}/health
```

### 19.5 Profile management

```text
/api/v1/model-profiles
/api/v1/model-profiles/{profile_id}
```

### 19.6 Inference

```text
/api/v1/model-invocations
```

The invocation request schema identifies the operation mode (for example, generation, streaming, embeddings, or reranking). Additional public route families require an explicit update to the canonical catalog in Document 10.

### 19.7 API requirements

All operations must:

- Authenticate and authorize callers.
- Validate request and response schemas.
- Support request correlation IDs.
- Enforce applicable timeouts and limits.
- Return normalized error responses.
- Record relevant operational metadata.
- Avoid exposing provider credentials.
- Avoid exposing internal runtime management details to unauthorized consumers.

## 20. Initial implementation architecture

The initial implementation SHOULD use a modular architecture with independent provider and runtime adapters.

### 20.1 Proposed technology baseline

| Concern | Proposed technology |
|---|---|
| Backend API | FastAPI |
| Data validation | Pydantic v2 |
| Metadata database | PostgreSQL |
| Database access | SQLAlchemy 2 async |
| Schema migrations | Alembic |
| Local model runtime | Ollama |
| Lightweight inference runtime | llama.cpp |
| External inference interface | OpenAI-compatible adapter |
| Artifact storage | Zentronic Data Plane |
| Resource discovery | Platform Resource Manager |
| Transient coordination | Redis (P1 cache/coordination capability; not required for the P0 foundation) |
| Observability | OpenTelemetry |

These are proposed initial integration choices, not permanent architectural restrictions.

### 20.2 Proposed package structure

```text
src/
└── zentronic/
    └── model/
        ├── __init__.py
        ├── api/
        │   ├── models.py
        │   ├── providers.py
        │   ├── deployments.py
        │   ├── endpoints.py
        │   ├── profiles.py
        │   └── inference.py
        ├── catalog/
        │   ├── models.py
        │   ├── repositories.py
        │   └── schemas.py
        ├── providers/
        │   ├── interfaces.py
        │   ├── ollama.py
        │   ├── llamacpp.py
        │   ├── openai_compatible.py
        │   └── registry.py
        ├── runtimes/
        │   ├── interfaces.py
        │   ├── manager.py
        │   └── registry.py
        ├── deployments/
        │   ├── service.py
        │   ├── lifecycle.py
        │   └── configuration.py
        ├── gateway/
        │   ├── service.py
        │   ├── routing.py
        │   └── normalization.py
        ├── profiles/
        │   ├── service.py
        │   └── schemas.py
        ├── hardware/
        │   ├── discovery.py
        │   ├── inventory.py
        │   └── allocation.py
        ├── evaluation/
        │   ├── service.py
        │   └── results.py
        ├── metrics/
        │   ├── inference.py
        │   └── deployment.py
        └── events/
            ├── publisher.py
            └── schemas.py
```

This is a proposed structure and may be refined during implementation.

## 21. Acceptance criteria

The initial Model subsystem implementation will be considered functionally acceptable when:

- [ ] Models can be registered independently of their deployment.
- [ ] Model artifacts are stored through the Data Plane.
- [ ] Multiple artifact formats and quantizations can be associated with one model.
- [ ] Model artifacts are referenced by immutable versions and digests.
- [ ] BYOM registration works without a Zentronic model subscription.
- [ ] Ollama can be registered as a provider.
- [ ] llama.cpp can be registered as a provider or managed runtime.
- [ ] OpenAI-compatible external endpoints can be registered.
- [ ] Provider credentials are stored securely.
- [ ] Model capabilities and modalities can be declared.
- [ ] Capability verification status is recorded.
- [ ] Model profiles can be created and configured.
- [ ] Harnesses can request models through profiles.
- [ ] Model routing respects authorization and data locality restrictions.
- [ ] Deployments can be created and independently managed.
- [ ] Deployment state is tracked.
- [ ] Hardware compatibility is checked before deployment.
- [ ] Resource requirements and limits are enforced.
- [ ] Model endpoints can be health-checked.
- [ ] Inference requests support normalized responses.
- [ ] Streaming is supported where available.
- [ ] Tool-calling requests are mediated by authorized subsystems.
- [ ] Model usage can be measured where provider information is available.
- [ ] Model and deployment metrics are exposed.
- [ ] Model artifacts can be shared between authorized harnesses.
- [ ] A deployment can be stopped without deleting its underlying artifact.
- [ ] An artifact can be retained after its deployment is removed.
- [ ] External provider failures are reported consistently.
- [ ] No model is automatically granted access to platform tools or secrets.

### 22. Dependencies and related specifications

| Specification | Relationship |
|---|---|
| Platform Architecture Specification | Defines overall platform architecture and subsystem boundaries |
| Universal Component Specification | Defines model component packaging and registration |
| Data Plane Specification | Stores model artifacts, metadata, and evaluation datasets |
| Workflow Specification | Defines model invocation and orchestration within workflows |
| Security Specification | Defines provider credentials, authorization, endpoint security, and runtime isolation |

The Model subsystem must remain independent of any one inference provider or model format.

Its interfaces must allow future providers, runtimes, model architectures, and hardware configurations to be integrated without requiring changes to ordinary harness consumers.

## Important architectural contracts

The following distinctions should remain fixed as we develop the remaining specifications:
1. Model ≠ artifact: A model can have multiple formats, revisions, and quantizations.
2. Artifact ≠ deployment: Storing a model does not mean it is loaded or running.
3. Deployment ≠ endpoint: A deployment can expose multiple endpoints, and an external endpoint can exist without a Zentronic-managed deployment.
4. Profile ≠ model: A profile expresses a functional requirement; routing resolves it to a compatible model.
5. Capability ≠ permission: A model capable of tool calling is not authorized to execute tools.
6. BYOM ≠ managed inference: Registering an existing model should not create an artificial platform model charge.


## Security ratification alignment

Inference and provider fallback preserve tenant/account scope, disclosure policy and delegated authority. Model outputs and anomaly scores are untrusted evidence, not authorization. See Security §30.
