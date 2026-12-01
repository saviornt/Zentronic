# Workflow Specification

**Product:** Zentronic — An AI Harness Platform  
**Document ID:** Workflow Specification  
**Version:** 0.1.0  
**Status:** Ratified Phase 2 technical baseline — staged implementation  
**Parent Specification:** Platform Architecture Specification  
**Scope:** Workflow definition, orchestration, execution, scheduling, event triggers, task management, component coordination, state persistence, retries, approvals, recovery, and execution observability.

---

## 1. Purpose

The Workflow Specification (ZWS) defines the architecture and behavior of Zentronic's native workflow orchestration subsystem.

The Workflow subsystem enables users and components to define, execute, monitor, and manage sequences of operations involving Zentronic components and external services.

Workflows provide a controlled mechanism for coordinating:

- Harnesses.
- Agents.
- Model inference.
- MCP servers.
- Connectors.
- Skills.
- Data Plane resources.
- External APIs.
- Human approval steps.
- Scheduled operations.
- Event-driven operations.
- Other workflows.

The subsystem must support simple sequential automation as well as complex, long-running, distributed workflows.

The Workflow subsystem is a first-party Zentronic capability. An external workflow engine must not be a mandatory dependency for the platform to function.

### 1.1 Design principles

1. **Native orchestration:** Zentronic must provide its own workflow definition, execution, and management interfaces.
2. **Component independence:** Workflows invoke components through their defined contracts rather than controlling their internal lifecycle.
3. **Durable execution:** Workflow state must survive process restarts and recoverable infrastructure failures.
4. **Explicit execution semantics:** Retries, timeouts, concurrency, and failure behavior must be configurable and predictable.
5. **Event-driven architecture:** Workflows must support schedules, platform events, external events, and direct invocation.
6. **Human oversight:** Workflows must support approvals, decisions, and manual intervention.
7. **Inspectable execution:** Users must be able to understand what ran, why it ran, what it consumed, and where it failed.
8. **Security by default:** Workflow execution must not bypass component permissions or platform security policies.
9. **Backend independence:** Workflow definitions must not be coupled to a particular orchestration engine.
10. **Independent harness operation:** A harness must be able to perform its own supported operations without depending on the central workflow orchestrator.

## 2. Architectural boundaries

The Workflow subsystem coordinates work across Zentronic but does not replace the underlying subsystems.

| Subsystem | Workflow relationship |
|---|---|
| Universal Component | Resolves component identity, versions, dependencies, and interfaces |
| Data Plane | Stores artifact contents and governed data resources referenced by workflows |
| Model | Provides inference and model-related operations |
| Security | Authenticates principals and authorizes workflow actions |
| Harness Runtime | Executes harness-level operations |
| MCP Gateway | Provides authorized MCP tool access |
| Connector subsystem | Provides external service integrations |
| Observability | Collects execution metrics, logs, and traces |

### 2.1 Workflow responsibilities

The Workflow subsystem is responsible for:

- Workflow definition and validation.
- Workflow versioning.
- Workflow execution planning.
- Task scheduling.
- Dependency management.
- Execution state management.
- Event and schedule triggers.
- Retry and timeout policies.
- Parallel execution.
- Conditional branching.
- Human approval and intervention.
- Execution cancellation.
- Recovery and resumption.
- Execution history.
- Workflow-level observability.

### 2.2 Explicit exclusions

The Workflow subsystem does not own:

- Component installation.
- Component lifecycle management.
- Model artifact management.
- Model inference implementation.
- MCP server authorization.
- General-purpose authentication.
- Persistent application state owned by harnesses.
- External service credentials.
- Billing and payment processing.

The Workflow subsystem may coordinate operations in these areas through authorized interfaces.

### 2.3 Platform-level versus harness-level orchestration

The Workflow subsystem owns **platform-level orchestration**: coordination across independently managed harnesses and other platform capabilities. A workflow may invoke a harness, an independently installed agent, a model, an MCP tool, a connector, or another declared capability as an explicit task. The Workflow subsystem owns the workflow definition and version, trigger, scheduling, task dependencies, cross-step execution state, approvals, retry policy, recovery, and execution history.

When a workflow invokes a harness, the harness is an execution boundary with a declared invocation contract. The Workflow subsystem may provide validated inputs, scoped execution context, granted permissions, deadlines, cancellation signals, and correlation identifiers, and it may record the harness operation's result. It must not take ownership of the harness's internal agent graph, agent sessions, private task decomposition, context or memory state, agent selection, or agent-level retry strategy.

The harness owns **harness-level orchestration**. It decides how to accomplish its assigned operation, including whether and how to use internal agents or subagents, models, tools, skills, and internal workflows. Those decisions remain subject to platform authorization, resource limits, network and data policies, and the harness's declared capabilities.

An agent explicitly installed and invoked as a standalone platform component is different from an agent that exists only inside a harness. The Workflow subsystem may coordinate the former through its component contract; it does not thereby acquire ownership of the latter. A harness may also expose selected internal operations as callable capabilities without exposing its private orchestration implementation.

The Workflow subsystem and harness must preserve distinct execution records and correlation:

- The platform workflow record is authoritative for cross-harness workflow state and platform task attempts.
- The harness is authoritative for its internal operation and agent execution state.
- Runtime supervision reports the harness workload's runtime condition; it does not replace either workflow or harness domain state.
- Parent workflow cancellation, timeout, or retry is propagated through the invocation contract. It does not imply that internal side effects can always be rolled back or that every internal agent attempt is cancelled instantaneously.

Neither orchestration level may bypass the shared Security System or elevate permissions through delegation. Nested platform workflow or harness invocations must use explicit contracts, scoped identities, and correlation identifiers.

## 3. Core workflow entities

The Workflow subsystem owns workflow definitions, immutable versions, execution metadata, task execution state, transitions, triggers, signals, approvals, and recovery records. The Data Plane owns artifact contents and governed data resources; Workflow stores authorized immutable references to those resources. Workflow state is not delegated to the Data Plane.

### 3.1 Workflow definition

A workflow definition describes the intended sequence and structure of operations.

It includes:

- Workflow identity.
- Name and description.
- Version.
- Input schema.
- Output schema.
- Tasks or nodes.
- Dependencies.
- Control-flow rules.
- Execution policies.
- Trigger configuration.
- Permissions and required capabilities.

Workflow definitions are immutable once published.

Editing a published workflow creates a new version.

### 3.2 Workflow version

A workflow version is an immutable, validated revision of a workflow definition.

An execution must reference an exact workflow version.

Mutable aliases such as `latest`, `stable`, or `production` may point to workflow versions but must not be used as the sole reproducibility reference for an existing execution.

### 3.3 Workflow execution

A workflow execution is one invocation of a specific workflow version.

Each execution has:

- Unique execution ID.
- Workflow ID.
- Workflow version.
- Trigger source.
- Initiating principal.
- Input data reference or validated input.
- Current execution state.
- Start and completion timestamps.
- Task execution records.
- Output references.
- Error information.
- Resource usage metadata.

Multiple executions of the same workflow may run simultaneously.

### 3.4 Workflow task

A workflow task is a logical unit of work within a workflow definition.

Examples:

- Invoke a harness.
- Execute an agent.
- Call a model.
- Invoke an MCP tool.
- Retrieve a dataset.
- Run a connector operation.
- Execute custom code.
- Wait for approval.
- Evaluate a condition.
- Publish an event.

### 3.5 Task execution

A task execution is a particular attempt to execute a task within a workflow execution.

It records:

- Task identity.
- Attempt number.
- Input references.
- Output references.
- Execution state.
- Start and completion timestamps.
- Runtime or component reference.
- Error information.
- Resource usage.

Task definitions and task executions must be separate entities.

### 3.6 Workflow trigger

A trigger determines when a workflow execution should be created.

Trigger types include:

- Manual invocation.
- API invocation.
- Schedule.
- Platform event.
- External webhook.
- Component event.
- Completion of another workflow.
- Internal condition or signal.

### 3.7 Workflow signal

A signal is an event or message delivered to an existing execution.

Signals may be used for:

- Human approvals.
- External responses.
- Cancellation.
- Manual decisions.
- Long-running task continuation.
- Runtime coordination.

A signal must be associated with an authorized execution and validated against the workflow's expected signal contract.

## 4. Workflow execution model

The initial workflow architecture should use a durable task execution model.

### 4.1 Execution lifecycle

A workflow execution proceeds through defined states.

Proposed states:

- `created`
- `validating`
- `queued`
- `running`
- `waiting`
- `suspended`
- `cancelling`
- `cancelled`
- `completed`
- `failed`
- `timed_out`
- `compensating`
- `compensated`

Not every execution uses every state.

### 4.2 State semantics

| State | Meaning |
|---|---|
| Created | Execution record has been created |
| Validating | Inputs and execution requirements are being checked |
| Queued | Execution is waiting for scheduling |
| Running | One or more tasks are executing |
| Waiting | Execution is awaiting a signal, approval, event, or external operation |
| Suspended | Execution has been paused |
| Cancelling | Cancellation is being processed |
| Cancelled | Execution has been cancelled |
| Completed | Workflow finished successfully |
| Failed | Workflow terminated because of an unrecoverable failure |
| Timed out | Execution exceeded its configured time limit |
| Compensating | Compensation actions are running |
| Compensated | Configured compensation completed |

### 4.3 Desired and observed state

The system SHOULD distinguish desired execution state from observed execution state where asynchronous control operations are involved.

For example, a cancellation request may set the desired state to `cancelled` while the observed state remains `running` until active tasks have been interrupted or completed.

### 4.4 Durable execution

Workflow execution state must be persisted independently of the worker process executing the workflow.

A worker restart must not automatically erase or lose:

- Workflow execution state.
- Task completion records.
- Pending signals.
- Retry schedules.
- Approval requests.
- Workflow inputs and output references.
- Execution history.

Recovery must be based on persisted execution state and well-defined task semantics.

## 5. Workflow definition format

The platform must support a machine-readable workflow definition format.

The initial format SHOULD be YAML or JSON, with a canonical validated representation.

The format must support:

- Workflow metadata.
- Inputs and outputs.
- Task definitions.
- Task dependencies.
- Control flow.
- Conditions.
- Parallel branches.
- Retry policies.
- Timeouts.
- Error handling.
- Trigger declarations.
- Permissions and required capabilities.

### 5.1 Proposed workflow definition

The following is an illustrative proposal.

```yaml
api_version: zentronic.io/v1
kind: Workflow

metadata:
  id: example.research-workflow
  name: Research Workflow
  version: 1.0.0
  publisher: example
  description: Research, summarize, and publish a report

spec:
  inputs:
    topic:
      type: string
      required: true

  outputs:
    report:
      type: artifact
      required: true

  execution:
    timeout: 3600
    concurrency:
      maximum: 5

  tasks:
    - id: research
      type: harness.invoke
      with:
        harness: example.research-harness
        operation: research
        input:
          topic: "${inputs.topic}"

    - id: summarize
      type: model.invoke
      depends_on:
        - research
      with:
        profile: reasoning
        input: "${tasks.research.output}"

    - id: publish
      type: connector.invoke
      depends_on:
        - summarize
      with:
        connector: example.document-connector
        operation: create_document
        input:
          content: "${tasks.summarize.output}"

  triggers:
    - type: manual

  policies:
    on_failure: stop
```

The syntax and expression language are proposed and require formal schema definition.

The platform must validate workflow definitions before publication or execution.

### 5.2 Definition validation

Validation must include:

- Schema validity.
- Unique task identifiers.
- Valid task references.
- Dependency graph validity.
- Cycle detection.
- Input and output compatibility.
- Component existence.
- Version compatibility.
- Capability requirements.
- Permission requirements.
- Resource constraints.
- Trigger configuration.
- Execution policy validity.

Invalid workflows must not be published as executable versions.

## 6. Workflow task types

The workflow engine must support a defined set of built-in task types while allowing extensible task handlers.

### 6.1 Initial task types

The task registry is extensible, but a task type is executable only when a real handler is registered and its owning subsystem contract is available.

| Task type | Staging | Purpose / dependency |
|---|---|---|
| `condition` | Phase 2 core | Evaluate the restricted deterministic expression language |
| `transform` | Phase 2 core | Project bounded fields from workflow inputs or direct dependency outputs |
| `parallel` | Phase 2 core | Coordinate independent workflow branches |
| `loop` | Phase 2 core | Execute bounded iteration with explicit limits |
| `wait` | Phase 2 core | Persist waiting state and resume from an authorized signal/condition |
| `workflow.invoke` | Phase 2 core, after immutable versioning | Invoke an exact published workflow version |
| `approval` | Phase 2 staged | Request an authorized, auditable human decision |
| `event.publish` | Phase 2 staged | Publish through the existing platform event/outbox contract |
| `agent.invoke` | Deferred integration | Only for separately registered platform components; not private harness agents |
| `harness.invoke` | Deferred to Phase 5 contract availability | Invoke through Harness Management/Runtime; preserve harness-level orchestration |
| `model.invoke` | Deferred to Phase 4 contract availability | Invoke through Model Gateway |
| `mcp.invoke` | Deferred to MCP Gateway contract availability | Gateway owns tool authorization and server trust |
| `connector.invoke` | Deferred to Connector contract availability | Connector subsystem owns provider credentials and lifecycle |
| `skill.execute` | Deferred to owning component/skill contract | Must not become arbitrary code execution |
| `data.read` / `data.write` | Deferred to Phase 3 Data Plane contract | Access through Data Access Gateway and resource policy |

The initial core implementation does not need to ship every integration task type. Schema recognition alone does not mean a task type is supported: definitions using an unavailable handler must be rejected at validation/publication or explicitly marked unavailable without execution. No no-op, mock-as-production, or placeholder handler may be registered.

The task type registry must allow future additions without requiring changes to the workflow definition's core structure.

The initial `transform` handler supports deterministic field projection only. Its
`parameters` object must contain exactly one `assign` object with 1-128 output fields.
Each output field maps to one source path:

- `input.<field>[.<nested-field>...]` reads from workflow input.
- `tasks.<direct-dependency-id>.output.<field>[.<nested-field>...]` reads from a declared direct dependency's output.

Output field names and path segments must be bounded identifiers. Missing source paths,
unsupported source roots, references to non-dependencies, non-JSON values, and outputs
larger than 1 MiB fail the task. The handler does not evaluate expressions, templates,
Python, shell, or arbitrary code; it performs no external side effects. Its deterministic
recovery behavior is to re-evaluate the same projection.

This deliberately narrow first handler establishes safe execution semantics. Additional
transform operations require explicit schema and specification changes before implementation.

### 6.2 Task handler contract

Each task type must be implemented through a handler interface.

Proposed conceptual interface:

```python
from typing import Protocol


class WorkflowTaskHandler(Protocol):

    async def validate(self, task_definition, context):
        ...

    async def execute(self, task_definition, context):
        ...

    async def cancel(self, task_execution_id):
        ...

    async def recover(self, task_execution_id, task_definition, context):
        ...
```

Handlers may support additional operations.

The final contract must define input validation, output validation, cancellation behavior, timeout behavior, and recovery semantics.

### 6.3 Component invocation

When invoking a component, the workflow engine must:

1. Resolve the requested component identity and version.
2. Verify that the component is installed or otherwise accessible.
3. Verify that the requested operation exists.
4. Validate input against the operation schema.
5. Authenticate the workflow execution identity.
6. Authorize the operation.
7. Invoke through the component's supported interface.
8. Validate the result.
9. Persist output references and execution metadata.

The workflow engine must not directly inspect or manipulate a component's private database or internal runtime state.

## 7. Workflow graph and control flow

Workflows are represented as directed execution graphs.

### 7.1 Dependency graph

A task may depend on one or more earlier tasks.

A task becomes eligible for execution when all required dependencies have reached an acceptable completion state.

The graph must be validated to prevent circular dependencies unless a supported loop construct explicitly defines controlled iteration.

### 7.2 Sequential execution

Sequential execution runs tasks in dependency order.

A later task must not begin until its required predecessors have completed successfully or satisfied their configured completion conditions.

### 7.3 Parallel execution

Independent tasks may execute concurrently.

The workflow definition may specify:

- Maximum parallel branches.
- Maximum active tasks.
- Per-task concurrency.
- Resource limits.
- Failure behavior.

The scheduler must enforce both workflow-level and platform-level concurrency limits.

### 7.4 Conditional branching

A workflow may select different execution paths based on validated expression results.

Conditions should support predictable evaluation of:

- Input values.
- Previous task outputs.
- Explicit workflow variables.
- Approved metadata fields.
- Runtime state.

The initial expression engine SHOULD be deterministic and sandboxed.

The first `condition` handler accepts exactly `source` and `equals`. The
source must be a bounded `input.<path>` or
`tasks.<direct-dependency>.output.<path>` reference. Both operands must be
finite JSON scalars. Equality requires matching types and values, so a
boolean is distinct from a number. The handler persists a boolean
`matched` result. This increment evaluates the condition; graph routing
and branch skipping require coordinator support.

Arbitrary Python evaluation, unrestricted shell execution, or arbitrary code execution must not be implicit features of the expression language.

### 7.5 Loops

The platform may support iteration over collections and bounded repeated operations.

Loops must define:

- Maximum iterations.
- Termination conditions.
- Per-iteration state.
- Error behavior.
- Timeout behavior.

Unbounded loops must not be permitted in ordinary workflow definitions.

### 7.6 Subworkflows

A workflow may invoke another published workflow.

Subworkflow invocations must:

- Reference an exact workflow version.
- Have validated input and output schemas.
- Maintain execution relationships.
- Enforce authorization independently.
- Support cancellation and timeout propagation according to policy.

## 8. Workflow inputs, outputs, and state

### 8.1 Input definitions

Workflow inputs must have explicit schemas.

Supported input types SHOULD include:

- String.
- Integer.
- Number.
- Boolean.
- Object.
- Array.
- File reference.
- Data Plane resource reference.
- Secret reference.

Secret values must not be copied into ordinary workflow state or execution logs.

### 8.2 Output definitions

Workflow outputs must also have explicit schemas.

Outputs may include:

- Primitive values.
- Structured objects.
- Artifact references.
- Dataset references.
- Model evaluation references.
- Other authorized resource references.

Large outputs should be stored in the Data Plane rather than embedded directly in execution records.

### 8.3 Execution context

Each workflow execution has a scoped execution context containing:

- Execution identity.
- Workflow version.
- Initiating principal.
- Validated inputs.
- Authorized resource references.
- Task execution references.
- Explicit workflow variables.
- Deadline and cancellation information.

The context must not contain unrestricted credentials or arbitrary access tokens.

### 8.4 State persistence

Durable workflow state should be stored in the workflow persistence layer.

Large artifacts should be stored in the Data Plane with references retained in workflow state.

The workflow engine must distinguish:

- Durable workflow state.
- Temporary task data.
- External component state.
- Artifact content.
- Execution history.

These data categories have different retention and recovery requirements.

## 9. Retry, timeout, and failure handling

Workflow execution must provide explicit failure semantics.

### 9.1 Retry policies

Task definitions may specify:

- Maximum attempts.
- Retryable error categories.
- Initial retry delay.
- Backoff strategy.
- Maximum delay.
- Jitter.
- Retry deadline.

Retries must be bounded.

The default retry policy should be conservative and must not assume that every operation is safe to repeat.

### 9.2 Idempotency

Task handlers SHOULD support idempotency keys.

A task execution should have a stable logical operation identity across retries.

Where external systems support idempotency, the workflow engine should pass an appropriate key through the connector or provider adapter.

The platform must distinguish:

- A repeated attempt of the same logical task.
- A new intentional task execution.
- A duplicate event or trigger.

### 9.3 At-least-once execution

The initial architecture SHOULD assume that task execution may be delivered more than once under certain recovery conditions.

Exactly-once execution across arbitrary external services cannot be guaranteed by the workflow engine alone.

The platform must use idempotency, durable execution records, and explicit side-effect handling to prevent unintended duplicate operations.

### 9.4 Timeout policies

Timeouts may be defined at:

- Individual task level.
- Workflow execution level.
- External operation level.
- Approval level.
- Signal waiting level.

Timeout behavior must be configurable.

A timeout must not be treated as proof that an external operation did not occur.

### 9.5 Failure policies

Proposed workflow-level failure policies:

- `stop`: Stop scheduling new tasks and fail the execution.
- `continue`: Continue where dependencies permit.
- `retry`: Apply the configured retry policy.
- `compensate`: Execute configured compensation operations.
- `manual_intervention`: Pause for an authorized operator.

The final state must accurately reflect whether the workflow failed, partially completed, or was successfully compensated.

## 10. Compensation and long-running transactions

Some workflows involve operations that cannot be rolled back through a database transaction.

The platform SHOULD support explicit compensation tasks.

### 10.1 Compensation model

A compensation action attempts to reverse or mitigate a previously completed operation.

Examples:

- Revoke a created access grant.
- Cancel a scheduled operation.
- Remove a published resource.
- Issue a corrective external operation.
- Restore a previous configuration.

Compensation is not equivalent to guaranteed rollback.

The workflow engine must record both the original operation and its compensation result.

### 10.2 Saga-style workflows

The platform SHOULD support saga-style orchestration for long-running operations.

A saga consists of multiple independently committed operations with corresponding compensation actions where available.

The workflow definition must declare compensation behavior explicitly.

## 11. Human approvals and intervention

Human interaction is a first-class workflow capability.

### 11.1 Approval tasks

Approval tasks may be used for:

- External publication.
- Financial operations.
- Access grants.
- Data deletion.
- Deployment changes.
- High-cost model operations.
- Sensitive workflow branches.

An approval task should define:

- Approval identity or role.
- Approval requirements.
- Request description.
- Relevant context.
- Expiration.
- Allowed decisions.
- Rejection behavior.

### 11.2 Approval states

Proposed states:

- `pending`
- `approved`
- `rejected`
- `expired`
- `cancelled`

### 11.3 Approval enforcement

The workflow engine must verify the authority of the person or service providing an approval.

An approval recorded as ordinary workflow input must not be accepted as proof of authorization.

Approval decisions must be auditable.

### 11.4 Manual intervention

Authorized operators should be able to:

- Inspect an execution.
- Review task inputs and outputs subject to access policy.
- Approve or reject pending operations.
- Resume suspended workflows.
- Cancel executions.
- Provide validated signals.
- Retry eligible failed tasks.
- Apply permitted recovery actions.

Manual intervention must not allow operators to bypass security policies.

## 12. Triggers and scheduling

Workflows may execute through multiple trigger mechanisms.

### 12.1 Manual triggers

A user or authorized component may invoke a workflow directly.

Manual invocation must validate inputs and permissions.

### 12.2 API triggers

The platform should expose an authenticated API for workflow invocation.

The API must support request correlation and idempotency where appropriate.

### 12.3 Schedule triggers

The scheduler should support:

- One-time execution.
- Recurring schedules.
- Cron-style schedules.
- Configurable time zones.
- Start and end dates.
- Schedule suspension.
- Missed execution policies.

The scheduler must define what happens when the platform is unavailable at a scheduled execution time.

It should support explicit policies such as:

- Skip missed execution.
- Run once after recovery.
- Run all missed executions where appropriate.

The platform must prevent unintended execution bursts after downtime.

### 12.4 Event triggers

Workflows may subscribe to authorized platform events.

Examples:

- Component installed.
- Harness started.
- Model deployment failed.
- Artifact published.
- Dataset snapshot created.
- Workflow completed.
- External connector event received.

Event subscriptions must be scoped and validated.

### 12.5 Webhook triggers

External systems may invoke workflows through webhook endpoints.

Webhook endpoints must support:

- Authentication.
- Signature verification where available.
- Replay protection.
- Request size limits.
- Rate limiting.
- Input validation.
- Event deduplication.

Anonymous webhook access must be an explicit security configuration, not a default.

## 13. Scheduling and worker architecture

The Workflow subsystem must separate workflow coordination from task execution.

### 13.1 Logical architecture

The subsystem SHOULD contain:

| Component | Responsibility |
|---|---|
| Workflow API | Definition and execution management |
| Workflow Registry | Published workflow definitions and versions |
| Workflow Validator | Schema, dependency, and permission validation |
| Execution Coordinator | Maintains execution progression |
| Task Scheduler | Selects eligible tasks |
| Task Queue | Delivers work to eligible workers |
| Task Workers | Execute task handlers |
| Trigger Manager | Processes manual, scheduled, and event triggers |
| Signal Manager | Delivers signals and approval decisions |
| State Manager | Persists execution state |
| Recovery Manager | Detects and recovers interrupted execution |
| Event Publisher | Publishes workflow lifecycle events |

These are logical components and may be implemented within a single deployable backend initially.

### 13.2 Worker responsibilities

Workers execute task handlers.

They must:

- Claim eligible work.
- Validate task execution context.
- Enforce task timeouts.
- Execute the appropriate handler.
- Persist execution outcomes.
- Report resource usage.
- Handle cancellation.
- Release execution resources.
- Support recovery according to task semantics.

Workers must not independently alter workflow definitions or bypass the coordinator.

### 13.3 Queue semantics

The Tasks subsystem owns generic queue persistence and exposes a verified worker-claim
projection through its application service. The Workflow coordinator consumes that
contract and never imports or queries the Tasks subsystem's ORM models directly.


Task delivery must be durable enough to support recovery.

The queue is not the authoritative record of execution state.

Persisted workflow state determines whether a task is eligible, running, completed, or recoverable.

The implementation must handle duplicate delivery and stale worker claims.

### 13.4 Worker leases

The system SHOULD use leases or equivalent ownership mechanisms for active task execution.

A lease must have:

- Worker identity.
- Task execution identity.
- Expiration.
- Renewal mechanism.
- Recovery behavior.

A stale worker must not be able to overwrite a newer task result after losing its lease.

### 13.5 Initial execution topology

The initial implementation may run the API, coordinator, scheduler, and workers within one application deployment with independently configurable processes.

The architecture must allow these responsibilities to be separated later without changing workflow definitions.

## 14. Workflow durability and recovery

Durability is a core requirement.

### 14.1 Recovery scenarios

The system must recover from:

- API process restart.
- Coordinator restart.
- Worker crash.
- Queue interruption.
- Database interruption.
- Node restart.
- Temporary external provider failure.
- Network partition.
- Interrupted approval.
- Interrupted long-running task.

### 14.2 Recovery procedure

The Recovery Manager should:

1. Identify stale task executions.
2. Inspect persisted task and workflow state.
3. Determine whether the task completed, failed, or requires reconciliation.
4. Evaluate idempotency and retry policies.
5. Reclaim eligible work.
6. Restore execution progression.
7. Record recovery activity.

The platform must not blindly repeat external side effects after an ambiguous failure.

### 14.3 Long-running workflows

Long-running workflows must not require a worker process to remain continuously active.

A workflow waiting for an approval or external event should persist its state and release unnecessary worker resources.

It should resume when the appropriate signal or event is received.

## 15. Cancellation and suspension

### 15.1 Cancellation

Workflow cancellation must:

- Prevent new tasks from being scheduled.
- Request cancellation of active tasks.
- Apply configured cleanup or compensation.
- Record cancellation activity.
- Preserve execution history.

Cancellation may not be instantaneous if an external provider or component cannot be interrupted.

The Workflow coordinator owns the operator's cancellation transaction. It records
the request and signals linked deliveries through Tasks. A live worker may
acknowledge a cancellation only after the Workflow request and its queue signal
are durable and its lease is current. Terminal cancellation history follows
the settled task events. A repeated operator request may reconcile a queue
delivery that settled after the first request.

### 15.2 Suspension

An authorized operator or policy may suspend an execution.

A suspended execution must not schedule new tasks until resumed.

The platform must define how active tasks are handled during suspension.

### 15.3 Task cancellation limitations

Task handlers must declare their cancellation behavior.

For example:

- Immediately cancellable.
- Graceful cancellation.
- Cancellation only between operations.
- Not cancellable after external submission.

The workflow interface must expose these limitations.

## 16. Workflow security

The Workflow subsystem must integrate with the Security Specification.

### 16.1 Execution identity

Every workflow execution must have a distinct execution identity.

The system must record:

- Initiating principal.
- Workflow owner.
- Workflow version.
- Execution ID.
- Component identities involved.
- Effective authorization context.

### 16.2 Least privilege

A workflow must receive only the permissions required for its declared operations.

A workflow must not inherit unrestricted administrator privileges from the user who created it.

### 16.3 Delegated authorization

The platform must define how permissions are delegated from a user, organization, or system principal to a workflow execution.

The execution identity must have a bounded lifetime and explicit scope.

### 16.4 Component authorization

Every component invocation must enforce the target component's own authorization requirements.

A workflow being authorized to invoke a component does not automatically authorize that component to access every resource available to the workflow.

### 16.5 Secret handling

Secrets must be referenced through the Security subsystem.

Workflow definitions and ordinary execution state must not contain plaintext credentials.

Secret access should occur as close as practical to the operation requiring the secret.

### 16.6 Execution isolation

Custom task handlers and executable components must run under the applicable runtime isolation and resource restrictions.

The workflow coordinator must not execute arbitrary workflow-provided code inside its own privileged process.

## 17. Workflow observability

The Workflow subsystem must provide comprehensive execution visibility.

### 17.1 Execution history

Execution history should include:

- Workflow identity and version.
- Execution identity.
- Trigger source.
- Initiating principal.
- Task sequence.
- Task attempts.
- Task states.
- Start and completion times.
- Retry activity.
- Approval decisions.
- Signals received.
- Errors.
- Output references.
- Resource usage.

### 17.2 Task-level observability

Users should be able to inspect:

- Task execution state.
- Current attempt.
- Duration.
- Handler identity.
- Input and output references, subject to authorization.
- Error details.
- Retry history.
- Relevant logs.

Sensitive values must be redacted.

### 17.3 Workflow metrics

Potential metrics include:

- Workflow execution count.
- Success rate.
- Failure rate.
- Average duration.
- Queue waiting time.
- Active execution count.
- Task execution count.
- Retry count.
- Timeout count.
- Cancellation count.
- Approval waiting time.
- Resource usage.

### 17.4 Distributed tracing

A workflow execution should have a correlation or trace identity.

The identity should propagate through task handlers and downstream platform services where supported.

This enables a user to trace a workflow execution across harnesses, model calls, MCP operations, and connectors.

## 18. Data and artifact handling

Workflow execution records must not become an unrestricted file storage mechanism.

### 18.1 Artifact references

Large inputs and outputs should be stored in the Data Plane.

Workflow state should retain:

- Resource ID.
- Artifact ID.
- Version.
- Digest.
- Relevant access reference.

### 18.2 Intermediate data

Intermediate task outputs may be retained according to workflow policy.

The platform should support:

- Temporary intermediate artifacts.
- Durable outputs.
- Explicitly retained execution artifacts.
- Automatically expired artifacts.

### 18.3 Execution reproducibility

A reproducible workflow execution should record:

- Workflow version.
- Component versions.
- Model versions or deployment references.
- Input resource versions.
- Relevant configuration versions.
- Execution policies.
- Runtime environment information.

Reproducibility may be limited by nondeterministic models and external systems.

The platform must record these limitations rather than claim deterministic results where they cannot be guaranteed.

## 19. Workflow versioning and deployment

### 19.1 Immutable versions

Published workflow versions must be immutable.

Editing a published workflow creates a new version.

### 19.2 Deployment environments

The platform SHOULD support logical workflow environments such as:

- Development.
- Testing.
- Staging.
- Production.

These environments may use different component versions, profiles, permissions, and trigger configurations.

### 19.3 Deployment promotion

A workflow version may be promoted between environments after validation.

Promotion must preserve its version identity.

Environment-specific configuration should be stored separately from the immutable workflow definition.

### 19.4 Rollback

Rollback means selecting a previously published workflow version for future executions.

Existing executions must continue to reference the version with which they started unless an explicitly supported migration mechanism is used.

The platform must not silently replace the definition of an active execution.

## 20. API specification

The external REST route catalog is owned by the Platform Backend API Specification (Document 10). The routes below describe Workflow domain operations and must be reconciled to that catalog rather than treated as competing public paths.

The Workflow subsystem should expose a versioned API.

The following are domain operation examples. The canonical external REST route catalog, including workflow versions, triggers, approvals, signals, and execution resources, is maintained in the Platform Backend API Specification (Document 10).

### 20.1 Workflow management

```text
/api/v1/workflows
/api/v1/workflows/{workflow_id}
/api/v1/workflows/{workflow_id}/versions
/api/v1/workflows/{workflow_id}/versions/{version}
/api/v1/workflows/{workflow_id}/validate
/api/v1/workflows/{workflow_id}/publish
```

### 20.2 Execution management

```text
/api/v1/workflow-executions
/api/v1/workflow-executions/{execution_id}
/api/v1/workflow-executions/{execution_id}/cancel
/api/v1/workflow-executions/{execution_id}/suspend
/api/v1/workflow-executions/{execution_id}/resume
/api/v1/workflow-executions/{execution_id}/retry
```

### 20.3 Task inspection

```text
/api/v1/workflow-executions/{execution_id}/tasks
/api/v1/workflow-executions/{execution_id}/tasks/{task_id}
/api/v1/workflow-executions/{execution_id}/tasks/{task_id}/attempts
```

### 20.4 Trigger management

```text
/api/v1/workflows/{workflow_id}/triggers
/api/v1/workflows/{workflow_id}/triggers/{trigger_id}
```

### 20.5 Approval and signal management

```text
/api/v1/workflow-executions/{execution_id}/approvals
/api/v1/workflow-executions/{execution_id}/signals
```

### 20.6 API requirements

All operations must:

- Authenticate and authorize callers.
- Validate request schemas.
- Enforce workflow version references.
- Support pagination.
- Use consistent error responses.
- Support request correlation IDs.
- Enforce idempotency where appropriate.
- Record relevant audit events.
- Avoid exposing secrets or unauthorized execution data.

## 21. Visual workflow editor

**Phase staging:** The visual workflow editor is not a Phase 2 backend deliverable. It is a later frontend/UI workstream and must consume the canonical workflow definition schema and Document 10 APIs. It must not create a parallel execution engine.

Zentronic SHOULD provide a visual workflow editor as a first-party user interface.

The visual editor is an interface to the workflow definition and execution system, not a separate execution engine.

### 21.1 Editor capabilities

The editor should support:

- Creating workflows.
- Adding task nodes.
- Connecting dependencies.
- Configuring task parameters.
- Defining conditions.
- Creating parallel branches.
- Defining loops.
- Configuring retries and timeouts.
- Adding approvals.
- Configuring triggers.
- Validating definitions.
- Publishing versions.
- Inspecting execution history.

### 21.2 Definition consistency

Workflows created through the visual editor must use the same canonical definition format and validation system as workflows created through the API or files.

The editor must not introduce a separate proprietary workflow representation.

### 21.3 Advanced editing

The platform SHOULD allow users to inspect and edit the underlying workflow definition directly.

Changes made in either representation must be validated and synchronized.

### 21.4 Editor limitations

The visual editor must clearly identify unsupported or custom task types.

It must not silently discard task configuration it cannot render.

## 22. External orchestration engines

The native Zentronic workflow contract must remain independent of any particular execution backend.

### 22.1 Native execution

The initial implementation SHOULD use Zentronic-owned workflow definitions, execution state, APIs, and task handlers.

### 22.2 Optional backend integration

An external durable orchestration engine MAY be evaluated as an optional execution backend.

Any integration must preserve:

- Zentronic workflow identity.
- Workflow versioning.
- Execution identity.
- Security policies.
- Task contracts.
- Observability.
- Recovery semantics.
- Portability of workflow definitions.

Temporal may be evaluated as a candidate for durable execution infrastructure.

This is not a commitment to adopt Temporal.

The platform must not make n8n or another external automation product a mandatory runtime dependency.

### 22.3 Backend adapter boundary

If multiple execution backends are supported, they must be integrated through a defined backend adapter.

The workflow API and canonical definition must not expose backend-specific concepts unless explicitly represented as optional extensions.

## 23. Initial implementation architecture

The initial implementation SHOULD be a modular subsystem within the Zentronic backend.

### 23.1 Proposed technology baseline

| Concern | Proposed technology |
|---|---|
| Backend API | FastAPI |
| Data validation | Pydantic v2 |
| Workflow metadata | PostgreSQL |
| Database access | SQLAlchemy 2 async |
| Schema migrations | Alembic |
| Task coordination | Native Zentronic coordinator |
| Task execution | Worker processes |
| Durable state | PostgreSQL-backed execution records |
| Task delivery | Replaceable queue adapter |
| Transient coordination | Redis |
| Artifact storage | Zentronic Data Plane |
| Scheduling | Native schedule manager |
| Observability | OpenTelemetry |

The initial implementation should avoid unnecessary infrastructure dependencies.

Redis may support coordination and transient queueing, but durable workflow state must remain recoverable independently of Redis.

The selected queue implementation must be evaluated for delivery guarantees, recovery, operational complexity, and resource usage.

### 23.2 Proposed package structure

```text
src/
└── zentronic/
    └── workflow/
        ├── __init__.py
        ├── api/
        │   ├── definitions.py
        │   ├── executions.py
        │   ├── tasks.py
        │   ├── triggers.py
        │   ├── approvals.py
        │   └── signals.py
        ├── definitions/
        │   ├── models.py
        │   ├── schemas.py
        │   ├── validator.py
        │   └── versioning.py
        ├── execution/
        │   ├── coordinator.py
        │   ├── state.py
        │   ├── context.py
        │   ├── scheduler.py
        │   └── recovery.py
        ├── tasks/
        │   ├── interfaces.py
        │   ├── registry.py
        │   ├── harness.py
        │   ├── agent.py
        │   ├── model.py
        │   ├── mcp.py
        │   ├── connector.py
        │   ├── data.py
        │   ├── condition.py
        │   ├── transform.py
        │   ├── approval.py
        │   └── subworkflow.py
        ├── workers/
        │   ├── manager.py
        │   ├── worker.py
        │   └── leases.py
        ├── triggers/
        │   ├── manager.py
        │   ├── manual.py
        │   ├── schedule.py
        │   ├── event.py
        │   └── webhook.py
        ├── approvals/
        │   ├── service.py
        │   └── models.py
        ├── signals/
        │   ├── service.py
        │   └── models.py
        ├── queue/
        │   ├── interfaces.py
        │   └── adapter.py
        ├── policies/
        │   ├── retry.py
        │   ├── timeout.py
        │   ├── concurrency.py
        │   └── failure.py
        ├── observability/
        │   ├── metrics.py
        │   └── tracing.py
        └── events/
            ├── publisher.py
            └── schemas.py
```

This is a proposed structure. The final implementation should follow the repository's established package conventions.

## 24. Required subsystem contracts

The Workflow subsystem must provide stable contracts for:

1. Workflow registration.
2. Workflow definition validation.
3. Workflow version publication.
4. Workflow invocation.
5. Workflow execution state.
6. Task registration.
7. Task handler execution.
8. Component invocation.
9. Dependency and control-flow evaluation.
10. Parallel execution.
11. Retry and timeout policies.
12. Cancellation and suspension.
13. Approval management.
14. Signal delivery.
15. Schedule management.
16. Event-trigger management.
17. Durable execution persistence.
18. Worker coordination.
19. Recovery and reconciliation.
20. Execution history.
21. Execution observability.
22. Artifact and data references.
23. Security and authorization integration.
24. Usage metering.

These contracts must remain independent of the selected queue and orchestration backend.

## 25. Acceptance criteria

The initial Workflow subsystem will be considered functionally acceptable when:

- [ ] A workflow can be defined using the canonical definition format.
- [ ] Definitions are schema-validated.
- [ ] Invalid dependency graphs are rejected.
- [ ] Published workflow versions are immutable.
- [ ] Executions reference exact workflow versions.
- [ ] Workflows can be invoked manually through an authorized API.
- [ ] Sequential tasks execute in dependency order.
- [ ] Independent tasks can execute in parallel.
- [ ] Conditional branches work as defined.
- [ ] Workflows can invoke harnesses through their supported interfaces.
- [ ] Workflows can invoke models through the Model Gateway.
- [ ] Workflows can invoke authorized MCP operations.
- [ ] Workflows can access Data Plane resources through approved interfaces.
- [ ] Task inputs and outputs are validated.
- [ ] Task execution state is persisted.
- [ ] Worker restarts do not erase workflow state.
- [ ] Failed tasks follow configured retry policies.
- [ ] Idempotency is supported where appropriate.
- [ ] Task and workflow timeouts are enforced.
- [ ] Workflow cancellation is supported.
- [ ] Long-running workflows can wait for signals without holding a worker.
- [ ] Human approvals are supported and auditable.
- [ ] Scheduled triggers are supported.
- [ ] Event triggers are supported.
- [ ] Webhook triggers can be secured.
- [ ] Interrupted executions can be recovered.
- [ ] Duplicate task delivery does not silently create duplicate logical operations.
- [ ] Execution history is inspectable.
- [ ] Sensitive information is redacted from ordinary logs.
- [ ] Workflow execution metrics and traces are available.
- [ ] The native workflow system operates without n8n or another mandatory external automation platform.
- [ ] Workflow definitions remain independent of the underlying execution backend.

## 26. Dependencies and related specifications

| Specification | Relationship |
|---|---|
| Platform Architecture Specification | Defines overall platform architecture and subsystem boundaries |
| Universal Component Specification | Defines component identity, installation, and invocation contracts |
| Data Plane Specification | Stores artifact contents and governed data resources referenced by workflows |
| Model Specification | Defines model invocation and model profile contracts |
| Security Specification | Defines identity, authorization, secret handling, and audit requirements |

The Workflow subsystem is a coordination layer across Zentronic. It must not become a hidden dependency for the independent operation of every harness or component.

Its execution engine must remain replaceable, its workflow definitions portable, and its execution state durable.

## 27. Phase 2 implementation staging and dependency gates

The Workflow System owns workflow definitions, versions, execution state, task coordination, scheduling, recovery, triggers, approvals, and execution history. PostgreSQL is authoritative for workflow metadata and state. Phase 1 task queue and outbox services provide delivery/event transport only.

Phase 2 implements the native core engine: canonical definition validation, immutable publication, durable execution state, sequential/parallel/conditional/bounded-loop control flow, registered task handlers, queue scheduling, retries, idempotency, leases, recovery, manual/API/schedule/event triggers, signals, approvals, suspension, cancellation, and observability.

Cross-subsystem task handlers are staged behind their owning subsystem contracts:

- Component lifecycle and invocation management belong to Phase 3 Universal Component.
- Data catalog, data access, and artifact contents belong to Phase 3 Data Plane.
- Model registry, provider adapters, routing, and inference belong to Phase 4 Model.
- Harness provisioning, isolation, and runtime execution belong to Phase 5 Harness Management/Runtime; Workflow invokes a harness operation but never owns internal agent orchestration.
- MCP authorization/server trust and Connector credentials/provider operations belong to their owning gateway/subsystems and are not reimplemented by Workflow.
- Visual editor implementation belongs to a separate frontend/UI plan.

Until an owning contract exists, the corresponding task type may be described in the extensible schema but cannot be published/executed as supported. Phase 2 may use explicit test doubles in contract-level tests; it must not claim production integration or introduce no-op adapters.

Document 10 remains the canonical external REST route catalog. This specification defines domain behavior and does not create a competing public route catalog.

## Contract boundaries to carry forward

These are the important decisions to preserve as we move into the security specification:

1. Workflow definition ≠ workflow execution. Published definitions are immutable; each execution has its own durable state.
2. Task definition ≠ task execution. Retries create execution attempts without changing the original task definition.
3. Orchestration ≠ component lifecycle. A workflow invokes components but does not install, upgrade, or own them.
4. Task delivery ≠ task completion. Queue delivery may be duplicated; durable state and idempotency govern actual execution.
5. Cancellation ≠ rollback. External side effects may require explicit compensation.
6. Workflow identity ≠ initiating user identity. Executions need scoped identities and delegated permissions.
7. Workflow state ≠ artifact storage. Durable execution metadata belongs in workflow persistence; large outputs belong in the Data Plane.
8. Native workflow contracts ≠ execution backend. Zentronic retains control of its workflow definitions and public interfaces regardless of the underlying worker or orchestration implementation.

## Account-private Workflow ownership

Workflow definitions default to their recorded creator within the tenant.
Only the owner can create or publish versions. The owner may grant a current
tenant member an expiring share for a specific Workflow. Invocation requires
both the share and the recipient's applicable execute permission. The share
does not carry update, publish, worker impersonation or execution management
authority. Revocation or membership removal ends the share.

Each invocation and its replay key belong to its initiating account within
the tenant. Scheduling and worker claims preserve that identity. A share
never permits acting as the initiator of someone else's execution. Workers
recheck current access before running newly claimed or recovered work and
can settle an already admitted attempt through its existing lease. Historical
definitions and executions retain their IDs and creator metadata.
