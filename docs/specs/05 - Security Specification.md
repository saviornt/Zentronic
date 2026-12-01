# Security Specification

**Product:** Zentronic — An AI Harness Platform  
**Document ID:** Security Specification  
**Version:** 0.1.0  
**Status:** Initial technical specification draft  
**Parent Specification:** Platform Architecture Specification  
**Scope:** Identity, authentication, authorization, permissions, secrets management, runtime isolation, network security, data protection, artifact trust, audit logging, threat management, and platform-wide security enforcement.

---

## 1. Purpose

The Security Specification defines the security architecture, policies, enforcement mechanisms, and operational requirements for Zentronic.

Security must be implemented as a platform-wide capability shared by all subsystems. It must not depend on individual harnesses, agents, models, workflows, or third-party components correctly implementing their own security controls.

The platform must enforce security independently of AI-generated decisions, natural-language instructions, or component declarations.

The primary objectives are:

1. Protect users, organizations, systems, data, credentials, and infrastructure.
2. Enforce least-privilege access across all platform resources.
3. Provide strong isolation between harnesses, components, workflows, tenants, and execution environments.
4. Prevent unauthorized access to data, tools, models, services, and infrastructure.
5. Establish trust and provenance for installable components and model artifacts.
6. Provide auditable records of security-sensitive operations.
7. Support secure local-first deployments without mandatory external dependencies.
8. Support managed cloud deployments with additional tenant isolation and operational controls.
9. Make security policies deterministic, centrally enforceable, and independently testable.

## 2. Security Design Principles

### 2.1 Security by default

All resources, services, components, and operations must be inaccessible unless explicitly authorized.

Default behavior:

- Deny access when authorization cannot be established.
- Require explicit permission grants.
- Do not automatically trust installed components.
- Do not automatically trust publishers.
- Do not grant access based solely on declared capabilities.
- Do not expose secrets through configuration or logs.
- Do not allow unrestricted network access by default.
- Do not assume that components running on the same machine are trusted.

### 2.2 Least privilege

Every identity receives only the permissions required to perform its assigned operations.

Permissions must be scoped by:

- Principal.
- Resource.
- Operation.
- Environment.
- Namespace.
- Time or expiration, where applicable.
- Additional policy conditions.

Permissions should be revocable without requiring the complete removal of a component or harness.

### 2.3 Defense in depth

Security must be enforced at multiple independent layers:

1. Identity and authentication.
2. Authorization and policy evaluation.
3. API and service boundaries.
4. Runtime and process isolation.
5. Data access controls.
6. Network controls.
7. Artifact verification.
8. Audit and monitoring.

A failure in one layer must not automatically grant unrestricted access through another.

### 2.4 Deterministic enforcement

Security-sensitive decisions must be made by deterministic platform services.

LLMs may recommend actions or interpret user intent, but they must never be the final authority for:

- Authentication.
- Authorization.
- Permission grants.
- Secret access.
- Network access.
- Data access.
- Component installation approval.
- Workflow approval.
- Security policy modification.

### 2.5 Local-first security

The self-hosted edition must support:

- Local identity management.
- Local authentication.
- Local secrets management.
- Local encryption key management.
- Local audit storage.
- Offline operation.
- Local policy evaluation.

External identity providers, hosted security services, and vendor-operated infrastructure must remain optional.

## 3. Security Architecture

The security subsystem consists of the following logical services.

| Subsystem | Responsibility |
|---|---|
| Identity Manager | Maintains users, organizations, service accounts, and platform identities |
| Authentication Service | Verifies identities and manages authentication sessions |
| Authorization Engine | Evaluates access requests against policies |
| Policy Manager | Stores, versions, validates, and distributes security policies |
| Permission Manager | Manages requested, granted, and revoked permissions |
| Secrets Manager | Stores, retrieves, rotates, and revokes secrets |
| Credential Manager | Manages service credentials, tokens, certificates, and keys |
| Security Gateway | Enforces access policies at API and service boundaries |
| Runtime Security Manager | Enforces process, container, and execution isolation |
| Network Policy Manager | Controls ingress, egress, and service-to-service communication |
| Artifact Trust Manager | Verifies artifact provenance, signatures, and integrity |
| Audit Service | Records security-sensitive events |
| Security Monitor | Detects suspicious activity and policy violations |

These are logical responsibilities, not mandatory independent microservices.

The initial implementation should support a modular monolith with clearly separated packages and interfaces.

Individual services may be extracted later when operational scale or deployment requirements justify it.

## 4. Identity Management

### 4.1 Identity types

Zentronic must support multiple identity classes.

#### Human identities

Represent individual users.

Examples:

- Platform administrator.
- Organization administrator.
- Harness administrator.
- Developer.
- Operator.
- Read-only user.

#### Organization identities

Represent organizational ownership and administrative boundaries.

Organizations may contain:

- Users.
- Service accounts.
- Harnesses.
- Components.
- Workflows.
- Data namespaces.
- Policies.
- Deployments.

A single-user self-hosted installation may operate with one implicit local organization.

#### Service identities

Represent non-human platform services.

Examples:

- Model Gateway.
- Data Access Gateway.
- Workflow Coordinator.
- Scheduler.
- Artifact Registry.
- Component Installer.

#### Component identities

Represent installed component instances.

A component package identity and an installed component instance identity are separate.

For example:

- Package: `zentronic.research-harness`
- Instance: `research-harness-production-01`

Each installed instance must receive its own identity and permissions.

#### Harness identities

Represent individual harness instances and their operational authority.

Harness identities must not automatically inherit the permissions of their initiating user.

#### Workflow identities

Represent workflow executions and their delegated authority.

Every workflow execution must have an identifiable execution principal.

#### Worker identities

Represent task workers and execution processes.

Workers must receive only the authority required for their assigned task.

#### Node identities

Represent machines participating in a distributed deployment.

Each node must have a verifiable identity and an authorized membership relationship with its deployment.

#### External integration identities

Represent external services, providers, and connected applications.

These identities must be independently manageable and revocable.

### 4.2 Identity separation

The platform must distinguish:

- User identity.
- Organization identity.
- Component package identity.
- Component instance identity.
- Harness identity.
- Workflow execution identity.
- Worker identity.
- Node identity.
- External service identity.

Identity inheritance must never be assumed.

Any delegation of authority must be explicit, scoped, and auditable.

### 4.3 Identity lifecycle

Supported identity states:

- Pending.
- Active.
- Suspended.
- Revoked.
- Expired.
- Archived.

Revoked identities must not be able to obtain new authorization.

Existing sessions, credentials, and delegated permissions must be invalidated according to the revocation policy.

## 5. Authentication

### 5.1 Authentication methods

The authentication subsystem should support:

- Local username and password authentication.
- Passkeys and WebAuthn.
- Multi-factor authentication.
- OpenID Connect integrations.
- OAuth-based integrations where appropriate.
- API tokens.
- Service credentials.
- Mutual TLS for trusted service communication.

Not every deployment must enable every authentication method.

### 5.2 Local authentication

Self-hosted installations must be able to authenticate users without:

- Zentronic cloud accounts.
- External identity providers.
- Vendor-operated authentication services.
- Internet connectivity.

Local administrator bootstrap must be supported during installation.

### 5.3 Password requirements

The platform must:

- Store passwords using a modern password hashing algorithm.
- Never store plaintext passwords.
- Never log passwords.
- Support password reset and account recovery.
- Support configurable password policies.
- Apply rate limits to authentication attempts.
- Detect and restrict brute-force behavior.

Argon2id is the proposed default password hashing algorithm.

### 5.4 Multi-factor authentication

MFA should be supported for human accounts.

Administrators should be able to enforce MFA for:

- Platform administrators.
- Organization administrators.
- Users with sensitive permissions.

MFA recovery procedures must be protected against account takeover.

### 5.5 Session management

Sessions must support:

- Expiration.
- Explicit logout.
- Revocation.
- Rotation.
- Idle timeout.
- Maximum session lifetime.
- Device or client identification where appropriate.

Sensitive operations may require recent authentication or additional verification.

### 5.6 Token management

Tokens must have:

- Explicit audiences.
- Explicit scopes.
- Expiration.
- Issuer identification.
- Unique identifiers where appropriate.
- Revocation or short-lived validity.
- Restricted delegation.

Long-lived credentials should be avoided where short-lived credentials are practical.

### 5.7 API authentication

API access must use authenticated principals.

Supported mechanisms may include:

- Bearer tokens.
- Scoped API keys.
- Mutual TLS.
- Service credentials.

API keys must be:

- Hashed or otherwise protected at rest.
- Scope-limited.
- Revocable.
- Expirable where appropriate.
- Identifiable in audit records without exposing the secret itself.

## 6. Authorization

### 6.1 Authorization model

Zentronic should use a combination of:

- Role-Based Access Control (RBAC).
- Attribute-Based Access Control (ABAC).
- Resource-level permissions.
- Explicit capability requirements.

RBAC provides role-based defaults.

ABAC provides contextual restrictions.

Resource-level permissions provide precise access boundaries.

### 6.2 Authorization decision

An authorization decision must consider:

1. Principal identity.
2. Requested operation.
3. Target resource.
4. Resource ownership.
5. Resource namespace.
6. Assigned roles.
7. Granted permissions.
8. Applicable policies.
9. Execution context.
10. Relevant restrictions or expiration.

Authorization must fail closed when required information is unavailable.

### 6.3 Example roles

Proposed default roles:

| Role | General authority |
|---|---|
| Platform Administrator | Manage the platform and global security settings |
| Organization Administrator | Manage one organization |
| Developer | Create and modify permitted components and workflows |
| Operator | Operate authorized harnesses and workflows |
| Security Administrator | Manage security policies and security operations |
| Auditor | Read permitted audit and compliance records |
| Viewer | Read explicitly permitted resources |

Roles are policy presets, not unrestricted global permissions.

### 6.4 Resource-level authorization

Resources requiring authorization include:

- Components.
- Harnesses.
- Models.
- Model deployments.
- Model endpoints.
- Workflows.
- Workflow executions.
- Data namespaces.
- Artifacts.
- Datasets.
- Connectors.
- MCP servers.
- Secrets.
- Credentials.
- Runtime environments.
- Nodes.
- Security policies.

Authorization must be checked at the operation boundary.

### 6.5 Permission inheritance

Permission inheritance must be explicit.

For example, an organization administrator may manage resources owned by their organization but must not automatically gain access to unrelated organizations or isolated external environments.

A component installed inside a harness must not automatically inherit every permission held by that harness.

### 6.6 Capability and permission separation

Capabilities describe functionality.

Permissions describe authorized access.

For example:

- A component may declare that it provides web search.
- It may request permission to access an external search service.
- The platform decides whether that permission is granted.
- The runtime enforces the granted scope.

A capability declaration must never grant authorization.

### 6.7 Policy enforcement points

Authorization must be enforced at:

- API Gateway.
- Component installation manager.
- Component runtime.
- Harness runtime.
- Workflow execution engine.
- Model Gateway.
- MCP Gateway.
- Data Access Gateway.
- Secrets Manager.
- Network policy boundary.
- Administrative operations.

A successful authorization at one layer does not remove the need for enforcement at another relevant boundary.

## 7. Component Permissions and Consent

### 7.1 Permission declarations

Components must declare requested permissions in their manifests.

Examples:

- Read specific data namespaces.
- Write generated artifacts.
- Invoke specified model profiles.
- Access approved MCP tools.
- Use approved connectors.
- Access specified network destinations.
- Read specified secrets.
- Execute scheduled tasks.

Permission declarations must be structured and machine-readable.

### 7.2 Permission states

Permissions must have distinguishable states:

- Requested.
- Under review.
- Granted.
- Denied.
- Suspended.
- Revoked.
- Expired.

### 7.3 Installation consent

Before installation or activation, the platform must present requested permissions and their implications.

The installer must distinguish:

- Required permissions.
- Optional permissions.
- Elevated permissions.
- Network permissions.
- Data access permissions.
- Secret access permissions.
- Administrative permissions.

The user must be able to reject permissions that are not required for basic installation, where component functionality permits.

### 7.4 Permission changes

Updates that introduce new permissions must trigger renewed authorization.

An update must not silently expand the component's privileges.

Existing permissions must not automatically become broader when a component version changes.

### 7.5 Runtime permission enforcement

Runtime operations must be checked against the effective permission set.

A component must not be able to bypass authorization by directly accessing another component's database, filesystem, service endpoint, or credentials.

## 8. Secrets and Credential Management

### 8.1 Secrets Manager

Zentronic must provide a centralized secrets-management interface.

It must support:

- API keys.
- Database credentials.
- Model provider credentials.
- OAuth refresh tokens.
- Certificates.
- Private keys.
- Service passwords.
- Encryption keys.
- Webhook secrets.

### 8.2 Secret storage

Secrets must be encrypted at rest.

The system must separate:

- Secret metadata.
- Encrypted secret material.
- Encryption keys.
- Authorization policies.
- Secret access history.

Encryption keys must not be stored alongside encrypted secret material without an appropriate separation mechanism.

### 8.3 Secret access

Secret retrieval must require explicit authorization.

Secrets should be provided to authorized operations through controlled runtime interfaces.

The platform should prefer short-lived secret delivery over persistent environment-variable exposure.

Secrets must never be:

- Embedded in component manifests.
- Committed to source repositories.
- Included in container images.
- Written to ordinary configuration files in plaintext.
- Included in logs.
- Returned through general-purpose API responses.
- Exposed to unrelated components.

### 8.4 Secret rotation and revocation

The system must support:

- Manual rotation.
- Automated rotation where provider capabilities allow.
- Credential replacement.
- Immediate revocation.
- Expiration.
- Access audit history.

Rotating a secret must not require rebuilding an unrelated component artifact.

### 8.5 Local key management

Self-hosted installations must support locally managed encryption keys.

An external key management service must remain optional.

OpenBao is a candidate implementation for advanced secrets management, but Zentronic must define its own secrets interface so the backend can be replaced.

## 9. Runtime Isolation

### 9.1 Isolation objectives

Components and harnesses must operate within restricted execution boundaries.

The platform must prevent unauthorized:

- Filesystem access.
- Process access.
- Network access.
- Secret access.
- Resource consumption.
- Inter-component communication.
- Host system access.

### 9.2 Container security

For containerized workloads, the default security profile should include:

- Non-root execution.
- Rootless containers where supported.
- Dropped Linux capabilities.
- Read-only root filesystem where practical.
- Explicit writable mounts.
- Seccomp restrictions.
- AppArmor or SELinux enforcement where available.
- Resource limits.
- Process limits.
- No privileged containers by default.
- No host PID namespace by default.
- No unrestricted host networking.
- No unrestricted host filesystem mounts.

Exceptions must be explicit, justified, and auditable.

### 9.3 Filesystem isolation

Components must receive access only to declared storage locations.

The platform must distinguish:

- Component installation files.
- Runtime temporary storage.
- Persistent component storage.
- Harness-private storage.
- Shared authorized storage.
- Data Plane artifact access.

A component must not gain unrestricted access to host directories merely because it runs on the same node.

### 9.4 Process isolation

Processes must not be able to inspect or control unrelated processes unless explicitly authorized.

Host-level administrative operations must be separated from ordinary component execution.

### 9.5 Resource isolation

Runtime limits must be configurable for:

- CPU.
- Memory.
- GPU access.
- GPU memory where enforceable.
- Storage.
- Process count.
- Open file descriptors.
- Network bandwidth where supported.
- Execution duration.

Resource limits must be enforced outside the component's own control.

### 9.6 Non-containerized components

Not every component requires a container.

Skills, definitions, configuration packages, and certain lightweight components may execute within a controlled platform runtime.

These components must still be subject to:

- Identity.
- Authorization.
- Input validation.
- Resource limits.
- Filesystem boundaries.
- Network policy.
- Audit logging.

Container isolation must not be treated as the only security mechanism.

## 10. Network Security

### 10.1 Network boundaries

Zentronic must distinguish:

- Public ingress.
- Administrative ingress.
- Internal service communication.
- Component-to-component communication.
- Harness communication.
- Model provider traffic.
- External connector traffic.
- Data Plane traffic.
- Node-to-node communication.

### 10.2 Network access policy

Outbound access must be controlled by policy.

The platform should support:

- Default-deny egress profiles.
- Destination allowlists.
- Port restrictions.
- Protocol restrictions.
- DNS controls.
- Per-component network policies.
- Per-harness network policies.
- Administrative overrides with audit records.

Components must not receive unrestricted internet access by default.

### 10.3 Service-to-service security

Internal service communication must authenticate the calling service.

Mutual TLS should be supported for distributed deployments.

Services must not assume that traffic is trusted merely because it originates from an internal network.

### 10.4 Webhook security

Inbound webhooks must support:

- Authentication.
- Signature verification.
- Replay protection.
- Timestamp validation.
- Request-size limits.
- Rate limits.
- Event-source identification.

Webhook secrets must be managed through the Secrets Manager.

### 10.5 Server-side request forgery protection

Components that retrieve external URLs must be protected against SSRF.

Controls should include:

- Blocking access to restricted internal address ranges.
- Restricting metadata service access.
- DNS resolution validation.
- Redirect validation.
- Destination allowlists where appropriate.
- Revalidation after redirects.

## 11. Data Protection

### 11.1 Data classification

The platform should support data classifications such as:

| Classification | Description |
|---|---|
| Public | Intended for unrestricted distribution |
| Internal | General platform or organization information |
| Confidential | Sensitive organizational or harness data |
| Restricted | Secrets, credentials, private keys, highly sensitive records |

The exact classification taxonomy may be configurable.

### 11.2 Namespace isolation

Data must be organized into explicit namespaces.

Examples:

- Platform namespace.
- Organization namespace.
- Harness-private namespace.
- Component-private namespace.
- Workflow execution namespace.
- Shared authorized namespace.
- User-private namespace.

Access between namespaces must be explicitly authorized.

### 11.3 Data Plane enforcement

All access to Data Plane resources must pass through the Data Access Gateway or another approved enforcement boundary.

Components must not receive unrestricted access to:

- Object storage buckets.
- Artifact directories.
- Database tables.
- Vector indexes.
- Other harness storage.
- Internal storage credentials.

The Data Plane must enforce identity, namespace, resource, and operation policies independently of the calling component.

### 11.4 Encryption in transit

Network communications containing sensitive information must use authenticated encryption.

TLS should be the standard for external API communication.

Internal distributed communication should support mTLS.

### 11.5 Encryption at rest

Sensitive persistent data must be encrypted at rest.

This includes:

- Secrets.
- Credentials.
- Sensitive configuration.
- Audit records where appropriate.
- Private artifacts.
- Backups.
- Sensitive metadata.

Encryption mechanisms must support locally managed keys.

### 11.6 Key separation

The platform should support separation between:

- Platform encryption keys.
- Organization encryption keys.
- Secret encryption keys.
- Artifact encryption keys.
- Backup encryption keys.

A single compromised key should not automatically expose every protected resource.

### 11.7 Data retention and deletion

Data retention must be policy-controlled.

The platform must distinguish:

- Active data.
- Archived data.
- Cached data.
- Backups.
- Replicated data.
- Deleted data awaiting physical cleanup.

Deleting a component must not automatically delete its persistent data.

Deleting a resource must account for replicas, caches, indexes, and backups according to the configured retention policy.

## 12. Model Security

### 12.1 Model trust boundaries

Models must be treated as untrusted computational components, regardless of publisher or reputation.

A model must not be granted direct authority over:

- Platform administration.
- User accounts.
- Secrets.
- Filesystems.
- Databases.
- Network policy.
- Workflow approvals.
- Component installation.
- Authorization decisions.

### 12.2 Model artifact verification

Model artifacts should be checked for:

- Integrity.
- Provenance.
- Publisher identity.
- Expected format.
- Compatibility.
- Known security concerns.
- Associated license information.

Artifacts must be identified by immutable versions and cryptographic digests.

### 12.3 Model runtime isolation

Model runtimes must operate within defined resource and access boundaries.

GPU access, filesystem access, network access, and model-serving interfaces must be explicitly provisioned.

### 12.4 Prompt injection and untrusted input

Prompts, retrieved documents, model outputs, tool results, and external content must be treated as potentially untrusted.

The platform must not rely on prompt instructions to enforce security.

Tool calls and data access must pass through independently enforced authorization boundaries.

### 12.5 Model provider credentials

Provider credentials must be managed by the Secrets Manager.

The Model Gateway must resolve credentials for the authorized provider operation.

Credentials must not be exposed to models or unrelated harnesses.

### 12.6 Model endpoint isolation

Model endpoints must have explicit access policies.

A model deployment being available on a node does not mean every component on that node may invoke it.

## 13. MCP and Tool Security

### 13.1 MCP Gateway enforcement

All platform-managed MCP tool invocation should pass through the MCP Gateway.

The gateway must enforce:

- Client identity.
- Tool identity.
- Tool authorization.
- Input validation.
- Resource scope.
- Rate limits.
- Execution limits.
- Audit logging.

### 13.2 Tool permissions

Permissions must be scoped to individual tools and operations where possible.

For example, permission to read documents must not automatically grant permission to delete documents.

### 13.3 Tool result handling

Tool outputs must be treated as untrusted input.

The platform must validate expected response formats and prevent tool outputs from implicitly expanding authorization.

### 13.4 External MCP servers

External MCP servers must be registered with:

- Identity.
- Endpoint.
- Trust status.
- Authentication method.
- Available tools.
- Granted permissions.
- Network policy.
- Health status.

Unregistered or unauthorized servers must not be invoked.

## 14. Workflow Security

### 14.1 Workflow execution identity

Every workflow execution must have a distinct execution identity.

The identity must record:

- Workflow identity.
- Workflow version.
- Initiating principal.
- Execution environment.
- Delegated permissions.
- Execution scope.

### 14.2 Delegated authority

Workflow tasks must receive only the permissions required for their operation.

A workflow must not automatically inherit unrestricted user permissions.

Delegated permissions must be traceable to the authority that granted them.

### 14.3 Task isolation

Workers must execute tasks with bounded authority.

Task execution must not expose unrelated workflow state, secrets, or resources.

### 14.4 Approval security

Approval operations must verify the identity and authorization of the approver.

An LLM response, workflow-generated message, or ordinary tool output must not count as human approval.

Approval records must contain:

- Approver identity.
- Requested operation.
- Target resource.
- Decision.
- Timestamp.
- Relevant execution identity.
- Policy context.

### 14.5 Workflow input security

Workflow inputs must be validated against declared schemas.

External input must not be trusted simply because it enters through an authorized workflow trigger.

### 14.6 Workflow execution logs

Execution logs must not expose:

- Secrets.
- Authentication tokens.
- Private keys.
- Sensitive personal information.
- Unnecessary confidential payloads.

Sensitive values must be redacted before ordinary log persistence.

## 15. Artifact and Component Supply Chain Security

### 15.1 Publisher identity

Publishers should have verifiable identities.

Publisher identity must be separate from component identity.

A component may be transferred or maintained by a different publisher, but ownership changes must be recorded.

### 15.2 Artifact integrity

Every published artifact should have a cryptographic digest.

Downloaded artifacts must be checked against their declared digest before installation.

SHA-256 is the proposed baseline digest algorithm.

### 15.3 Artifact signatures

The platform should support signed artifacts and signed release metadata.

Signature verification must establish:

- Signer identity.
- Signature validity.
- Artifact integrity.
- Signing key trust status.

Unsigned artifacts may be permitted in local development environments under explicit policy.

Production environments should be able to require trusted signatures.

### 15.4 Provenance

Component and model artifacts should include provenance information:

- Publisher.
- Source repository where applicable.
- Release version.
- Build process.
- Build timestamp.
- Dependencies.
- Artifact digest.
- Signature metadata.
- License information.

### 15.5 Security scanning

The artifact pipeline should support:

- Malware scanning.
- Dependency vulnerability scanning.
- Container image scanning.
- Static analysis.
- Manifest validation.
- License checks.
- Secret detection.
- Software Bill of Materials generation.

Scanning results must be associated with the immutable artifact version.

### 15.6 Quarantine

New or unverified artifacts should be eligible for quarantine.

Quarantined artifacts must not be executable until their release policy requirements are satisfied.

### 15.7 Revocation

The platform must support revoking:

- Publisher signing keys.
- Component releases.
- Model releases.
- Certificates.
- Credentials.
- Component permissions.

Revocation must be propagated to affected installations according to deployment connectivity and policy.

### 15.8 Software Bill of Materials

The platform should support SBOM generation and retention for published and installed artifacts.

CycloneDX or SPDX are candidate formats.

## 16. Audit Logging

### 16.1 Audit objectives

The Security subsystem's Audit Service is the authoritative owner of security audit records, their integrity controls, retention policy, and authorized export. The Observability Plane may consume approved audit events for correlation, alerting, and operational investigation, but must not become the authoritative security audit store.

The Audit Service must provide a reliable record of security-sensitive activity.

Audit logging must support:

- Security investigation.
- Administrative accountability.
- Permission review.
- Incident response.
- Component lifecycle traceability.
- Workflow execution traceability.

### 16.2 Audited events

Examples include:

- Authentication success and failure.
- Session creation and revocation.
- User and service identity changes.
- Permission requests and grants.
- Permission revocation.
- Policy modifications.
- Secret access.
- Credential rotation.
- Component installation and removal.
- Artifact verification.
- Model deployment changes.
- Workflow approval decisions.
- Administrative operations.
- Security configuration changes.
- Network policy changes.
- Failed authorization attempts.

### 16.3 Audit event structure

Proposed event structure:

```json
{
  "event_id": "uuid",
  "timestamp": "2026-01-01T12:00:00Z",
  "event_type": "permission.granted",
  "principal_id": "user-123",
  "resource_type": "component_instance",
  "resource_id": "research-harness-01",
  "action": "grant_permission",
  "result": "success",
  "source": "security_service",
  "correlation_id": "uuid",
  "metadata": {}
}
```

The example is illustrative.

### 16.4 Audit integrity

Audit records should be tamper-evident.

The platform should support:

- Append-oriented storage.
- Restricted modification and deletion.
- Integrity verification.
- Retention policies.
- Export.
- Backup.
- Administrative access auditing.

Cryptographic chaining or signed checkpoints may be used to detect tampering.

### 16.5 Audit privacy

Audit logs must not become an uncontrolled repository of sensitive user data.

Sensitive values should be redacted or represented through references and hashes where practical.

Audit metadata MUST be bounded, explicitly allowlisted, and non-sensitive. Raw credentials, passwords, session or recovery tokens, secret values, email addresses, and request/response bodies MUST NOT be recorded. The audit writer MUST reject free-form metadata; each additional metadata field requires an explicit schema and validation rule.

### 16.6 Audit availability

Self-hosted deployments must retain local audit functionality without depending on an external monitoring service. Operational logs, metrics, and traces are owned by Observability; security audit records remain independently retained and governed by Security.

## 17. Security Monitoring and Incident Response

### 17.1 Security monitoring

The Security Monitor should detect suspicious activity, including:

- Repeated authentication failures.
- Unusual permission requests.
- Unexpected secret access.
- Excessive API requests.
- Unusual network destinations.
- Unexpected process behavior.
- Artifact integrity failures.
- Repeated authorization failures.
- Privilege escalation attempts.
- Abnormal resource consumption.

### 17.2 Security alerts

Alerts should have severity levels:

- Informational.
- Low.
- Medium.
- High.
- Critical.

Alert generation must be configurable.

### 17.3 Incident response capabilities

The platform must support:

- Suspending identities.
- Revoking credentials.
- Revoking permissions.
- Disabling components.
- Stopping harnesses.
- Suspending workflows.
- Blocking network destinations.
- Quarantining artifacts.
- Isolating nodes.
- Exporting relevant audit records.

### 17.4 Incident records

Security incidents should be associated with:

- Detection source.
- Severity.
- Affected resources.
- Timeline.
- Actions taken.
- Resolution status.
- Relevant audit references.

### 17.5 Recovery

Recovery operations must preserve evidence where possible.

Restoring a system must not automatically reactivate revoked credentials or restore compromised permissions.

## 18. Administrative Security

### 18.1 Administrative separation

Platform administration and ordinary component operation must be separate security domains.

Administrative operations should require explicit privileges.

### 18.2 Sensitive operations

Sensitive operations may require:

- Recent authentication.
- MFA.
- Explicit confirmation.
- Additional approval.
- Dual control for selected environments.

### 18.3 Security policy modification

Policy modifications must be:

- Authorized.
- Validated.
- Versioned.
- Audited.
- Reversible where practical.

A policy update must not silently remove the last administrative recovery path.

### 18.4 Break-glass access

Self-hosted installations must support a documented emergency recovery procedure.

Break-glass access must:

- Be disabled or tightly restricted during ordinary operation.
- Require explicit local administrative action.
- Be recorded in audit logs.
- Trigger an alert where monitoring is available.
- Be revocable or reset after use.

## 19. Deployment Security Profiles

Deployment hardening profiles are independent of Standard/PQC-[beta] cryptographic policy. Neither permits disabling mandatory isolation. See TADR-038 and section 30.
Standard is default; beta is bounded to validated hybrid reference ingress and
versioned offline ML-DSA-65 audit evidence. Certificate authentication and
existing service JWTs retain classical or symmetric policy. Backups and
operator rollback MUST preserve historical data, keys and readers needed for
verification and decryption. Apply the [tenant isolation design](../development/TENANT_ACCOUNT_ISOLATION.md) to both profiles.

Zentronic must support security profiles appropriate to deployment size and risk.

### 19.1 Development profile

Intended for local development and testing.

May permit:

- Unsigned local artifacts.
- Relaxed network restrictions.
- Development credentials.
- Debug logging.

It must still enforce basic identity and access boundaries.

### 19.2 Self-hosted profile

Intended for normal single-node and private deployments.

Expected controls:

- Local authentication.
- Local key management.
- Component permission enforcement.
- Runtime isolation.
- Data namespace isolation.
- Secrets protection.
- Audit logging.
- Configurable network policies.
- Artifact integrity verification.

### 19.3 Production profile

Intended for production workloads.

Expected controls:

- Strong authentication.
- MFA support.
- Strict authorization.
- Trusted artifact verification.
- Restricted network egress.
- Hardened runtimes.
- Encrypted storage and backups.
- Security monitoring.
- Credential rotation.
- Auditable administrative operations.

### 19.4 Managed cloud profile

Managed deployments require additional controls:

- Tenant isolation.
- Strong service identity.
- Cross-tenant authorization boundaries.
- Centralized monitoring.
- Secure infrastructure provisioning.
- Backup isolation.
- Key management separation.
- Controlled administrative access.
- Tenant-specific retention and deletion policies.

Managed cloud must not weaken the security guarantees of the self-hosted edition.

## 20. Threat Model

The security architecture must account for the following threat classes.

| Threat | Required protection |
|---|---|
| Malicious component | Permission enforcement, runtime isolation, artifact verification |
| Compromised publisher | Signature revocation, provenance, release controls |
| Prompt injection | External authorization enforcement and tool isolation |
| Credential theft | Secret protection, short-lived credentials, rotation |
| Unauthorized data access | Namespace isolation and Data Access Gateway |
| Privilege escalation | Least privilege and independent policy enforcement |
| Malicious MCP server | Server identity, scoped permissions, network restrictions |
| Compromised model | Restricted tools, isolated runtime, controlled data access |
| Workflow replay | Idempotency, trigger authentication, replay protection |
| SSRF | Destination restrictions and DNS validation |
| Container escape | Hardened runtime, host isolation, least privilege |
| Supply chain compromise | Artifact signatures, scanning, provenance |
| Denial of service | Rate limits, quotas, resource controls |
| Insider misuse | Separation of duties and audit records |
| Node compromise | Node identity, isolation, revocation, recovery procedures |

This threat model is a starting point and must be expanded through implementation-specific security reviews.

## 21. Security Interfaces and APIs

External REST paths for identity, authorization administration, credentials, and audit access are catalogued authoritatively in the Platform Backend API Specification (Document 10). This specification owns security semantics and enforcement requirements; Document 10 owns the route and schema contract.

The following route examples describe security operations, not competing external route contracts. The canonical external routes are defined in Document 10; the Security subsystem owns the policy semantics and enforcement.

### 21.1 Identity

```text
/api/v1/users
/api/v1/users/{user_id}
/api/v1/organizations/{organization_id}
/api/v1/api-credentials
```

### 21.2 Authentication

```text
/api/v1/auth/login
/api/v1/auth/logout
/api/v1/auth/refresh
/api/v1/auth/sessions
/api/v1/auth/sessions/{session_id}/revoke
```

### 21.3 Authorization

```text
/api/v1/roles
/api/v1/policies

```

### 21.4 Secrets

```text
/api/v1/secrets
/api/v1/secrets/{secret_id}
/api/v1/secrets/{secret_id}/rotate
/api/v1/secrets/{secret_id}/revoke
```

Secret retrieval endpoints must use stricter authorization and response-handling rules than ordinary metadata endpoints.

### 21.5 Security events

```text
/api/v1/security/events
/api/v1/security/alerts
/api/v1/security/incidents
/api/v1/security/incidents/{incident_id}

These security monitoring and incident-response routes are separate from operational observability routes. Their detailed external schemas remain subject to the API catalog and security API design.
```

### 21.6 Audit

```text
/api/v1/audit/events
/api/v1/audit/events/{event_id}
/api/v1/audit/export
```

These APIs must not expose sensitive internal data to unauthorized callers.

## 22. Proposed Technology Baseline

The security subsystem should expose stable internal interfaces so implementations can be replaced without changing component contracts.

| Capability | Candidate implementation |
|---|---|
| Authentication | Native Zentronic service; optional OIDC integration |
| Password hashing | Argon2id |
| Authorization | Native RBAC/ABAC policy engine |
| Policy evaluation | Native engine or evaluated OPA integration |
| Secrets | Native interface; optional OpenBao |
| Encryption | Established cryptographic libraries |
| TLS | Standard TLS infrastructure |
| Service identity | Certificates and mTLS |
| Artifact signing | Sigstore or equivalent signing infrastructure |
| SBOM | SPDX or CycloneDX |
| Container hardening | Docker/OCI controls, seccomp, AppArmor/SELinux |
| Audit | Native append-oriented audit service |
| Monitoring | OpenTelemetry with optional Prometheus/Grafana |

These are implementation candidates, not mandatory dependencies. The accepted initial implementation direction and optional integrations are recorded in the Technical Architecture Decision Register (Document 07): native deterministic RBAC/ABAC authorization, native local identity, and a native encrypted secrets interface/backend are the initial directions; OPA, OIDC, and OpenBao remain optional or deferred according to their TADR status.

The platform must avoid tightly coupling its security model to one third-party product.

## 23. Proposed Package Structure

```text
src/zentronic/security/
├── __init__.py
├── identity/
│   ├── models.py
│   ├── service.py
│   ├── repository.py
│   └── lifecycle.py
├── authentication/
│   ├── service.py
│   ├── passwords.py
│   ├── sessions.py
│   ├── tokens.py
│   └── providers/
├── authorization/
│   ├── engine.py
│   ├── policies.py
│   ├── roles.py
│   ├── permissions.py
│   └── evaluators/
├── secrets/
│   ├── manager.py
│   ├── providers/
│   ├── encryption.py
│   └── rotation.py
├── credentials/
│   ├── manager.py
│   ├── certificates.py
│   └── tokens.py
├── enforcement/
│   ├── gateway.py
│   ├── middleware.py
│   └── decision.py
├── runtime/
│   ├── isolation.py
│   ├── policies.py
│   └── profiles.py
├── network/
│   ├── policies.py
│   ├── egress.py
│   └── validation.py
├── artifacts/
│   ├── verification.py
│   ├── signatures.py
│   ├── provenance.py
│   └── scanning.py
├── audit/
│   ├── events.py
│   ├── service.py
│   ├── repository.py
│   └── integrity.py
├── monitoring/
│   ├── detection.py
│   ├── alerts.py
│   └── incidents.py
├── schemas/
├── exceptions.py
└── config.py
```

This structure is illustrative. Package boundaries should follow actual implementation responsibilities.

## 24. Security Configuration

Security configuration must be validated and versioned.

Illustrative configuration:

```yaml
security:
  authentication:
    local_enabled: true
    oidc_enabled: false
    mfa:
      enabled: true
      administrators_required: true

  authorization:
    default_policy: deny
    model: rbac_abac

  runtime:
    non_root: true
    read_only_root_filesystem: true
    privileged_containers: false
    default_network_policy: restricted

  artifacts:
    verify_integrity: true
    require_signatures: false
    quarantine_unverified: true

  secrets:
    encryption_at_rest: true
    redact_logs: true

  audit:
    enabled: true
    tamper_evident: true
```

The configuration is a proposed example, not a final schema.

Security-sensitive defaults must not be weakened through ordinary component configuration.

## 25. Operational Requirements

The security subsystem must:

1. Operate in offline self-hosted deployments.
2. Support single-node and distributed deployments.
3. Support local identity and key management.
4. Provide consistent authorization decisions across platform subsystems.
5. Support credential and permission revocation.
6. Maintain audit records independently of external observability services.
7. Avoid storing secrets in ordinary application logs.
8. Support secure backup and restoration.
9. Provide documented emergency recovery.
10. Expose health and readiness information without disclosing sensitive security state.
11. Support policy versioning and rollback.
12. Avoid requiring an LLM for any security enforcement decision.

## 26. Acceptance Criteria

The Security Specification is considered implemented when:

- [ ] Human, service, component, harness, workflow, worker, and node identities are distinguishable.
- [ ] Local authentication works without external services.
- [ ] API access requires authenticated identities.
- [ ] Authorization uses explicit policy evaluation.
- [ ] Access is denied by default.
- [ ] Capabilities and permissions are separate.
- [ ] Component permissions can be reviewed and revoked.
- [ ] Permission changes during updates require appropriate review.
- [ ] Secrets are encrypted and retrieved through controlled interfaces.
- [ ] Secret values are excluded from ordinary logs.
- [ ] Runtime isolation is enforced independently of component behavior.
- [ ] Filesystem access is restricted.
- [ ] Resource limits are enforced.
- [ ] Network egress can be restricted by policy.
- [ ] Data Plane access is mediated by an authorization boundary.
- [ ] Model endpoints enforce their own access policies.
- [ ] MCP tool invocation is authorized.
- [ ] Workflow execution uses scoped delegated authority.
- [ ] Human approvals require authenticated authorized principals.
- [ ] Artifact integrity can be verified.
- [ ] Trusted signatures can be required by policy.
- [ ] Unverified artifacts can be quarantined.
- [ ] Security-sensitive events are audited.
- [ ] Audit records are protected against unauthorized modification.
- [ ] Credentials and permissions can be revoked.
- [ ] Security incidents can trigger isolation and containment actions.
- [ ] Self-hosted operation does not require Zentronic cloud connectivity.
- [ ] Every deployment enforces tenant and account isolation; managed cloud additionally validates its infrastructure boundaries.

## 27. Cross-Specification Contracts

The Security Specification establishes the following contracts for the other foundational specifications.

| Specification | Security contract |
|---|---|
| Universal Component Specification | Component declarations request permissions but do not grant them |
| Data Plane Specification | All protected data access is mediated and namespace-authorized |
| Model Specification | Model availability does not imply model invocation authority |
| Workflow Specification | Workflow executions receive explicit delegated permissions |
| Platform Architecture Specification | Security enforcement is a shared platform responsibility |

The following distinctions are mandatory:

1. Identity is not authorization.
2. Authentication is not permission.
3. Capability is not permission.
4. Component installation is not trust.
5. Artifact integrity is not artifact safety.
6. Container isolation is not complete system isolation.
7. Workflow identity is not user identity.
8. Model output is not an authorization decision.
9. Network location is not proof of trust.
10. Secret possession is not permission to access unrelated secrets.

## 28. Future Extensions

Potential future capabilities include:

- Hardware-backed key storage.
- TPM-backed node identity.
- Hardware security module integration.
- Confidential computing.
- Advanced anomaly detection.
- Automated vulnerability response.
- Automated policy recommendations.
- Multi-party approval for high-risk operations.
- Advanced tenant-specific encryption keys.
- Formal policy verification.
- Runtime behavioral analysis.
- Signed execution attestations.

These capabilities should be introduced according to demonstrated security requirements rather than as mandatory dependencies for the initial platform.

## 29. Specification Status

This document establishes the initial security architecture and subsystem contracts for Zentronic.

Implementation details, cryptographic choices, policy schemas, API schemas, and deployment-specific security profiles require further technical design and validation.

The security subsystem must be implemented as a foundational platform capability and integrated into every subsystem before production deployment.


---

## 16. Phase 1 Authentication and Authorization Baseline (Normative)

This section resolves the initial implementation choices for the platform foundation. It does not narrow the platform-wide security requirements in earlier sections.

### 16.1 Password authentication

- Local passwords MUST be hashed with Argon2id through `pwdlib[argon2]`; plaintext passwords MUST never be persisted or logged.
- Password verification MUST use generic failure responses and must not disclose whether an account exists.
- Password changes and resets MUST revoke existing sessions unless a narrowly scoped recovery policy explicitly preserves a verified session.
- Authentication attempts MUST be rate-limited using shared, durable state. Per-process in-memory counters are not sufficient for a multi-worker deployment.
- Authentication endpoints MUST have bounded request sizes, explicit timeouts, and generic 401 responses.

### 16.2 Browser sessions and API tokens

- First-party browser authentication MUST use opaque, cryptographically random, server-managed session credentials. Only a one-way digest of the credential may be stored.
- Browser session cookies MUST be Secure in HTTPS deployments, HttpOnly, and use an explicitly selected SameSite policy. Cookie-authenticated state-changing requests MUST have CSRF protection.
- Sessions MUST support absolute expiration, idle expiration, revocation, rotation, and session inventory/revocation.
- JWTs MUST NOT replace opaque browser sessions by default. JWTs are appropriate for explicitly defined API/service-token use cases where independently verifiable short-lived credentials are useful.
- JWT implementation MUST use PyJWT with the `crypto` extra when asymmetric algorithms are configured. Verification MUST pin an algorithm allowlist and validate issuer, audience, expiration, not-before where used, token type, and key identifier. Tokens MUST have short lifetimes and explicit scopes. Untrusted token headers MUST NOT select arbitrary algorithms or key sources.
- A JWT's embedded roles or permissions MUST NOT be treated as authoritative beyond its explicitly documented lifetime and revocation model. High-risk operations MUST resolve current authorization state.
- API credentials MUST be stored as digests, scoped, revocable, and auditable.

- A newly generated long-lived service client secret MAY be disclosed exactly once in the authorized creation or rotation response. Only its one-way digest MUST be persisted; the secret MUST NOT be retrievable through later API reads or logs.
- Service client credentials MUST be exchanged only through a dedicated authentication endpoint for short-lived, explicitly scoped access tokens. Token responses MUST be non-cacheable, issuance MUST be throttled, and the service identity's current active/revocation state MUST be checked when the token is used.
- Credential rotation MUST revoke the replaced client credential. Service identity revocation MUST immediately prevent further use of tokens associated with that identity.

### 16.3 OAuth and delegated access

- The platform MUST NOT implement the OAuth 2.0 Resource Owner Password Credentials grant.
- First-party login is a platform authentication/session flow, not an OAuth password grant.
- Delegated third-party user authorization MUST use OAuth 2.0 Authorization Code with PKCE when introduced. Client registration, redirect URI validation, consent, scopes, refresh-token rotation, replay detection, and revocation are required before that capability is considered complete.
- Service-to-service authentication MUST use service identities and appropriately scoped credentials; it MUST NOT impersonate a human user or inherit user permissions implicitly.
- OIDC provider integration remains optional and is not required for local-first Phase 1 operation.

### 16.4 Multi-factor authentication

- Phase 1 MUST provide TOTP enrollment, verification, challenge, disablement, and recovery-code flows for human identities.
- TOTP secrets MUST be encrypted at rest using the platform secrets/key-management interface; they MUST never be stored in plaintext or logged.
- Enrollment MUST remain pending until the user successfully verifies a generated code.
- TOTP verification MUST enforce a narrow time window, rate limits, and replay prevention for an already accepted time-step.
- Recovery codes MUST be generated with cryptographically secure randomness, displayed only once, stored only as one-way digests, and invalidated atomically when used.
- Platform administrators and security administrators MUST have MFA enabled before privileged operations are permitted. Organization administrators MUST be subject to organization policy; the secure default is required MFA.
- WebAuthn/passkeys are the preferred phishing-resistant factor and MUST be represented in the architecture. A production WebAuthn relying-party implementation, origin validation, challenge lifecycle, credential storage, attestation policy, and recovery behavior MUST be separately validated before being advertised as supported. TOTP is the initial interoperable Phase 1 factor; WebAuthn implementation is a Phase 1 acceptance item only if those tests are delivered.
- MFA recovery MUST be at least as strongly protected and audited as normal authentication. Support staff or administrators MUST NOT be able to silently bypass MFA.

### 16.5 Authorization persistence and enforcement

- Roles, permissions, role-permission assignments, and subject/resource grants MUST be persisted and organization-scoped where applicable.
- RBAC supplies named permission bundles; ABAC evaluates explicit contextual attributes such as organization, resource ownership, environment, and execution identity.
- Authorization MUST be deny-by-default and evaluated at application-service boundaries. FastAPI dependencies are an additional perimeter control, not the sole enforcement point.
- A membership or role name alone MUST NOT imply cross-organization access. Platform-global permissions MUST be explicit and separately governed.
- Human, service, worker, component, harness, and workflow principals MUST remain distinct. Delegation MUST be scoped, time-bounded where appropriate, and auditable.

### 16.6 Phase 1 acceptance evidence

The Phase 1 implementation is not considered to have delivered authentication merely because password hashing or session primitives exist. Acceptance requires tested end-to-end flows for login, MFA challenge/enrollment/recovery, logout/revocation, rate limiting, protected API access, organization isolation, authorization denial, and audit persistence. Unsupported protocols or factors must be documented as not implemented.

## 30. Foundational security contracts (ratification candidate)

The four pillars and SEC-P01–P19 in the Architecture Baseline govern all
deployment sizes and cryptographic profiles. The following requirements become
normative upon approval and merge of this architecture amendment; they are not
claims of implemented capability.

### 30.1 Ownership and authorization

A tenant is the organization security boundary. A global human account may
hold independently revocable memberships in multiple tenants. A personal
installation provisions one tenant and account without bypassing authorization.
Resources MUST be classified as platform-owned, tenant-managed, account-private
(default for ordinary user content), or explicitly shared. Workspace/project
sharing is an explicit collaboration scope, not implicit tenant membership.
Organization administration alone does not grant private-content access.
Explicit oversight authority under section 30.5 may authorize such access. Sharing
requires owner-approved, scoped, expiring, revocable object grants for ordinary sharing; separately authorized oversight is governed by section 30.5. Cross-tenant sharing is denied
unless a separately ratified governed mechanism exists. Ambiguous legacy
ownership MUST be resolved without exposing or destroying data.

Security owns policy decisions; owning services and gateways enforce them.
Authenticate principals and resolve live membership, ownership, grants and
delegation from trusted state. Treat client tenant selectors as untrusted.
Deny missing, ambiguous, expired or revoked authority. Evaluate action,
resource, subject, tenant, execution, policy and relevant environmental
constraints; explicit denial wins. Enforce on reads, writes, lists, counts,
search, streams, nested references, bulk operations and background effects.
Prevent existence disclosure through errors and metadata.

### 30.2 Execution authority and containment

Human, service, worker, harness and execution principals MUST remain distinct.
Effective delegated authority is the intersection of tenant policy, initiating
principal authority, harness capabilities, task scope and execution constraints.
Delegation MUST NOT amplify authority; bind it to audience, tenant, resource,
purpose, expiry and execution identity. Enforce budgets and delegation depth
server-side. Recheck revocation and lease fencing before committing effects,
including retries, recovery and queued work. Use standard credential formats
and validated issuers; do not invent a token protocol.

Treat model outputs, tool results, agent messages and retrieved content as
untrusted data, never authority. Enforce tool access, secret brokerage, network
egress, filesystem access, resource limits and approvals outside the protected
workload. Deny lateral discovery and invocation absent explicit grants.
Support quarantine and revocation at platform, tenant, account, harness,
workflow and execution scope; terminate managed runtimes where applicable.
Cancellation cannot undo completed external effects. Unmanaged harnesses
receive only bounded platform access; do not claim containment of their hosts
or internal agents. Individual agent identity is required only where that
boundary is exposed and enforceable; otherwise enforce at harness/execution
scope and disclose the limitation.

### 30.3 Persistence and cryptographic boundaries

Use tenant-aware referential constraints and forced RLS where applicable,
with separate non-owner, non-superuser, non-BYPASSRLS runtime identities.
Deny unneeded table-level privileges, including TRUNCATE and REFERENCES,
which are outside ordinary row policy enforcement.
Separate migration, pre-authentication, API, worker, consumer, vault, audit
and maintenance privileges by function. Bind verified context transaction-locally
and test pool reuse, rollback and missing context. Custom SQL session settings
are not authenticated identities against arbitrary SQL execution; agents never
receive application database credentials. Privileged platform operations require
principal-bound grants, not a mutable scope flag alone.

Use independent tenant key custody and account/resource-scoped data keys or
an explicitly reviewed equivalent. Authenticated encryption MUST bind tenant,
resource, applicable account, purpose and version. Preserve historical readers,
rotation, recovery and backup isolation; broker secret use where practical.
Standard and PQC-[beta] are independent of tenancy and infrastructure isolation.
Standard is secure and compatible by default; remote transport requires
authenticated TLS with approved protocol versions; reject TLS 1.0 and 1.1.
Validate provider behavior against RFC 9846, including key-share freshness and
key-update limits. Beta is explicit opt-in and fails closed on designated
PQC-required paths. Hybrid key establishment is not PQ authentication.
The initial candidate scope is hybrid reference ingress and versioned ML-DSA-65
offline audit evidence; validate provider, format, interoperability, downgrade,
historical verification and recovery before acceptance. Do not claim blanket
PQC protection or FIPS validation. Inventory all transport hops and residual
classical dependencies.

### 30.4 Verification

Apply the [security engineering and verification register](../development/SECURITY_VERIFICATION.md).
Current implementation gaps remain tracked by #114 and #115; future subsystem
controls are mandatory gates in their owning phases, not implemented features.

### 30.5 Canonical identity, tenancy, ownership and governance

Ownership, ordinary visibility, custody, administrative authority and oversight
are independent attributes. Account-private means protected against unauthorized
access, not immunity from legitimate governance. Authorized oversight does not
transfer ownership or create an ordinary sharing grant. Tenant membership,
tenant ownership, infrastructure administration and supervisory status alone
MUST NOT authorize private-content access.

Use RBAC for role permissions, ABAC for resource, purpose and environmental
constraints, and ReBAC for verified membership, ownership and supervisory
relationships. Security owns the combined decision; explicit denial wins.
Relationships MUST be tenant-scoped, verified, revocable and lifecycle-managed.
Global account identity MUST NOT expose resources in another membership.

#### Role templates and authority

Role templates are configurable within mandatory platform constraints, not
a privilege inheritance hierarchy. Separate role assignment, policy editing,
content inspection, evidence export, containment, retention and key custody.

| Template | Default authority boundary |
| --- | --- |
| Platform administrator | Infrastructure and availability; no implicit content access |
| Platform security administrator | Explicit platform security operations; no blanket tenant content access |
| Tenant owner / administrator | Tenant governance or membership management; separately granted oversight |
| Tenant security administrator | Scoped security monitoring and containment; content inspection requires explicit policy |
| Investigator / compliance officer | Authorized case or standing scope, evidence access and retention as granted |
| Auditor | Read-only authorized evidence; export is separate |
| Workspace administrator | Explicit workspace membership and shared-resource management |
| Parent / guardian | Verified dependent-account relationship and permitted supervision |
| Standard / restricted user | Own and explicitly shared resources subject to policy |
| Service / harness / execution | Distinct non-human identities with bounded operational authority |

#### Oversight modes

Standing oversight permits explicitly granted monitoring or content access
without per-request human approval when policy allows. Investigation-scoped
access binds authority to a case, purpose, target, actions and expiry.
Relationship-based oversight binds authority to verified supervisory targets.
Emergency break-glass requires explicit invocation, enhanced authentication,
narrow scope, expiry and independent review. No mode bypasses tenant boundaries;
any platform-level cross-tenant operation requires separate explicit authority.

Classify oversight access independently: L0 operational metadata; L1 activity
metadata; L2 security evidence; L3 ordinary content; L4 sensitive content;
L5 credential material. These are access categories, not inherited clearance
levels or replacements for existing data classification. Map existing resource
classifications to applicable oversight permissions. Raw passwords, private
keys and vault secrets are not ordinary oversight evidence; use metadata,
revocation, rotation and brokered operations instead.

Require purpose limitation, least privilege, applicable disclosure and privacy
policy, step-up authentication for sensitive operations, and separation of
duties for high-risk grants. Prevent self-approval and unauthorized self-grants.
Record actor, target, purpose, policy version, case where applicable, scope,
decision, accesses, exports and revocation in protected audit evidence without
copying sensitive payloads into logs. Review standing grants and expire
temporary grants; recheck authority before each protected effect. Preserve
legal holds only under explicit authorized policy.

Personal, family, team and enterprise governance templates configure the same
policy engine; none disables isolation or auditing. Guardian access requires
a verified relationship, applicable age and legal constraints, appropriate
notice, and a defined transition/revocation lifecycle. Do not infer authority
over other adults, unrelated dependents or other tenants. Do not enable
unrestricted content monitoring by default. Organizational oversight applies
only to authorized organizational resources, not independent personal tenants.

Oversight permissions are non-delegable to autonomous executions by default.
A separately authorized evidence-analysis execution may receive only bounded
case-specific evidence access, never the investigator's general authority.
Enforce redaction, egress and export constraints independently of model behavior.

#### Governance-compatible custody

Platform-managed envelope encryption is the initial custody model. Tenant-managed
KMS is an optional future provider capability. Account-exclusive custody is a
future option only where declared policy permits loss of administrative
decryption and defines recovery limitations. Never silently escrow or weaken
account-exclusive keys. Tenant policy may require recoverable custody for
tenant-governed business records. Key unwrap and decryption require the same
explicit resource and purpose authorization as content access; audit them.
Infrastructure owners with root, database and key control remain a documented
trust boundary; stronger protection requires independent custody or infrastructure.

#### Implementation staging

The current #115 increment MUST preserve private-by-default access and prevent
implicit administrative bypass. Any implemented oversight path MUST satisfy
SV-09; unsupported oversight is denied. Full case management, guardian lifecycle,
governance templates and optional custody providers are staged capabilities,
not prerequisites to claim basic isolation if absent and explicitly documented.
Their owning implementation milestones require separate approval and verification.

### 30.6 Optional security integrations and automated containment

Native Security owns mandatory authorization, isolation, audit and emergency
controls. Optional security plugins may integrate SIEM, SOAR, DLP, anomaly
detection or incident response. Personal and family deployments need no plugin.
Plugins are untrusted components with explicit tenant scope, minimal telemetry
access, authenticated identities, signed/versioned packages and revocable grants.
No plugin receives raw vault keys, arbitrary database access or host control.
Installation and updates require capability review; telemetry export requires
explicit policy, redaction, retention and destination restrictions.

A detector emits evidence and a scoped response request; Security independently
evaluates policy and authorizes action. Native Runtime and Workflow enforce
containment, revoke execution authority and fence pending effects. A deny-all
quarantine blocks workload ingress, egress, tools, secrets and new work;
a separately isolated control channel may report status and terminate the
workload, never carry ordinary workload traffic. Verify observed enforcement,
not just desired state. Unmanaged harnesses can lose platform access but host
shutdown cannot be guaranteed. No automatic release based solely on detector
silence; authorized recovery requires fresh credentials and explicit review.
Preserve evidence, avoid cross-tenant blast radius, and reconcile in-flight
external effects. Detector failure cannot disable mandatory native controls.

Research automatic anomaly-triggered quarantine and termination before
selecting a detector or adapter. See [research plan](../development/SECURITY_PLUGIN_RESEARCH.md).
This is staged runtime/integration scope, not an implemented capability.
