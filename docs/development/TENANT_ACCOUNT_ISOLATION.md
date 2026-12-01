# Tenant and account isolation for #115

**Status:** Proposed architecture and acceptance matrix for maintainer review.

This review covers accepted main `64b01235` and the Workflow integration
baseline `d19b5232`. [TADR-032](../specs/07%20-%20Technical%20Architecture%20Decision%20Register.md)
establishes the organization ownership boundary and requires resource-level
authorization. The [table ownership register](../architecture/DATABASE_TABLE_OWNERSHIP.md)
identifies the service that owns each persistence contract. [Issue #115](https://github.com/saviornt/Zentronic/issues/115)
adds explicit account privacy and database enforcement in every deployment.

## Implemented surfaces and ownership

The proposed visibility column determines how to authorize access. The
creator fields on tenant resources identify the actor for provenance.

| Owner and persisted resources | Proposed visibility | Current controls and remaining work |
| --- | --- | --- |
| Identity: `organizations`, `users`, `organization_memberships` | Platform identity directory, tenant membership | A global account may belong to several organizations. Treat membership as access to a tenant context. Restrict global account lookup to Identity and limit tenant projections to authorized membership data. |
| Identity: `authentication_sessions`, `identity_mfa_factors`, `identity_mfa_recovery_codes`, `identity_password_reset_tokens`, `identity_authentication_throttles` | Account-private or narrow pre-authentication access | Login, recovery, session resolution and rate limiting run before tenant scope exists. Preserve opaque token checks, MFA, expiry, throttling and enumeration resistance. Restrict each pre-authentication operation to the access it needs. |
| Identity: `platform_service_identities`, `platform_service_credentials` | Tenant-managed identities and credential metadata, private credential material | Issuance and revocation check scope; client credential exchange precedes tenant selection. Recheck credential and identity revocation for accepted tokens and outstanding work as defined by the delegation contract. |
| Authorization: `security_roles`, `security_permissions`, `security_role_permissions`, `security_membership_roles`, `security_subject_grants` | Read-only platform templates, tenant role assignments and grants | Persistent authorization resolves live membership and matching role/direct grants. Require same-tenant membership/role and grant relationships, with an explicit template path. Category permissions govern tenant-owned resources. Account-private sharing needs a separately authorized object grant. |
| Secrets: `platform_secrets` | Proposed account-private for new ordinary secrets; explicit tenant-managed policy for service credentials | Queries are tenant-filtered and AAD binds organization and secret ID. Namespace and encryption key selection still need policy. The global keyring also serves MFA and password reset. Keep those purposes and lifetimes distinct. |
| Artifact storage: `platform_artifacts`, `platform_artifact_versions`, filesystem blobs | Account-private with explicit same-tenant action grants | Artifact metadata records an owner, and broad permissions currently authorize object operations within the tenant. Versions inherit their parent. Bytes are addressed via opaque keys and stored under a shared root. Restrict metadata and streaming paths together; preserve immutable historical versions and retention behavior. |
| Tasks: `platform_tasks`, `platform_task_attempts` | Inherit account, service, tenant or platform scope from the authorized submission | Task lookup and cancellation filter the tenant. Queue claims and recovery support an optional tenant filter and platform-wide operation. Scope idempotency to the visibility boundary and preserve attempts, lease fencing, cancellation and internal task submissions. [PR #155](https://github.com/saviornt/Zentronic/pull/155) proposes a same-tenant service initiator foreign key. |
| Harness registry: `platform_harness_identities` | Tenant-managed identity and registration | Task dispatch resolves registered active harnesses within the tenant. Separate registry authority from execution delegation. Runtime identity and process/filesystem/network enforcement require their owning contracts and evidence. |
| Event delivery: `platform_outbox_events`, `platform_processed_events`, SMTP transport | Inherit event scope, with explicit platform jobs | The outbox records optional tenant context. Claiming, delivery and deduplication need scope carried through the transport and consumer. Password-reset delivery is an account operation before tenant selection. Preserve lease recovery and prevent unauthorized payload inspection. |
| Audit: `security_audit_events`, signed export, chain verification | Tenant projections and restricted platform evidence | Current append and export use a global chain. Keep the original chain and signing history verifiable while preventing request roles from reading its head or scanning the ledger. Exports and restore tooling require separately authorized access. |
| Workflow: `workflow_definitions`, `workflow_versions`, `workflow_executions`, `workflow_task_executions`, `workflow_task_attempts`, `workflow_execution_events` | Versions inherit definition visibility; runtime state inherits execution visibility | The accepted integration validates tenant/definition/version relationships and uses tenant-filtered service and worker queries. Verify the actor, delegated scope, queue linkage and joins throughout retries and recovery. Preserve #154 regression coverage. Future approval, signal and trigger entry points must recheck scope under their owning checkpoint. |
| Bootstrap, readiness, observability, retention and recovery | Internal and platform operations with operation-specific authority | Compose and CI currently use the PostgreSQL initialization identity. Readiness uses a bounded probe. Metrics, traces, maintenance, backup and restore need separate privileges and destinations; expose only authorized projections and redacted aggregates. |

Main has 23 application tables in the inventory. Workflow integration adds
six. Bootstrap and Alembic metadata remain operational boundaries. Inspect
installed grants, extensions, storage and telemetry sinks at deployment
acceptance. The repository's Phase 1 reference recovery evidence and target
deployment issue [#105](https://github.com/saviornt/Zentronic/issues/105)
cover different environments.

## Proposed enforcement

- Authenticate an opaque session or service credential first. Authorize the
  selected organization against current membership or a tenant-bound service
  identity. Construct tenant, subject kind, subject ID and delegated scopes
  from verified server-side state. Treat the request's tenant selector as input
  to authorization. When authority depends on an active membership, grant or
  lease, recheck it inside the transaction that commits the effect.
- Require both operation permission and resource visibility. Use a different
  policy for platform operations, tenant-managed resources, account-private
  resources and explicitly shared objects. Treat same-tenant inaccessible
  private objects like absent objects. Apply the policy to counts, lists,
  searches, nested references, duplicate detection, streams and mutations.
  Record grants, revocations and privileged operations in the audit trail.
- Give the runtime database role ordinary DML only for its component. Use
  separate identities for schema ownership/migrations, pre-authentication,
  tenant application operations, worker dispatch, audit evidence and
  maintenance, with explicit grants and no ordinary runtime membership in
  migration or platform-wide service roles. Keep superuser and
  `BYPASSRLS` outside runtime. Apply `FORCE ROW LEVEL SECURITY` where
  policies protect data and verify owner and DDL privileges independently.
- Establish context in the unit-of-work transaction after authenticating the
  principal. Use parameterized, transaction-local settings and put `USING`
  and `WITH CHECK` policies on parent and child tables. Scope selection to
  verified identity and its active membership or delegation. Handle absent
  context as denial, including after commit, rollback and connection re-use.
  Prohibit tenant switches once a transaction starts tenant-owned work.
  Transaction-local settings protect against missing filters and pool
  residue. Arbitrary SQL under a shared role can set those same settings.
  Deployments that require protection from a compromised runtime credential
  need an independently enforced boundary, such as dedicated tenant
  identities and pools or dedicated databases with separate credentials.
- Require tenant-aware constraints when referencing tenant resources. Ensure
  uniqueness checks, existence errors and cascading actions preserve the
  visibility boundary. PostgreSQL referential integrity checks can see rows
  beyond row policies. Keep global user references where historical actor
  records must survive membership revocation and use separate checks for
  contemporary authority.
- Preserve caller-owned transactions. Restrict pre-authentication lookups to
  Identity; a verified result can enter a fresh tenant unit of work. Dispatch
  runs through a narrow broker that returns only the current claim and its
  verified authority. The handler runs in that claim's tenant scope. Settle
  and recover only under the current fence. Limit multi-tenant administrative
  operations to dedicated entry points with explicit purpose, actor and target.
- Bind encryption to verified owner, resource ID, purpose and format version.
  Use separately identified tenant data keys under managed wrapping material,
  with purpose-scoped keys for pre-tenant Identity operations. Store key
  references and envelope metadata. Keep historical reads during migration,
  rotate new writes first, and verify restored backups before retiring keys.
  Avoid bringing key bytes into authorization state or audit output. Coordinate
  provider and recovery contract changes with [#114](https://github.com/saviornt/Zentronic/issues/114).
- Treat resource paths, query filters, role grants, tenant IDs, encryption key
  IDs and handler payloads as inputs until the owning service has validated them.
  Scope artifact and cache namespaces and queue/event consumer identities with
  the same verified context. Keep future connectors, MCP, model/vector caches,
  runtime mounts, egress and distributed nodes subject to this contract when
  introduced. Their owning phases must supply integration evidence.

Research references: [OWASP Multi-Tenant Security Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Multi_Tenant_Security_Cheat_Sheet.html),
[OWASP API object-level authorization](https://owasp.org/API-Security/editions/2023/en/0xa1-broken-object-level-authorization/),
[PostgreSQL 18 row security](https://www.postgresql.org/docs/18/ddl-rowsecurity.html),
and [PostgreSQL settings functions](https://www.postgresql.org/docs/18/functions-admin.html#FUNCTIONS-ADMIN-SET).

## Acceptance matrix

Use two tenants, two accounts in one tenant, a dual-member account,
independent service identities and at least two concurrent workers. Exercise
the actual API and service entry points and database connections authenticated
directly as restricted logins. Fixture setup and migration use separate
privileges.

| Boundary | Required evidence |
| --- | --- |
| Identity and authorization | Valid login, MFA, recovery and service exchange; peer cannot read sessions or credentials; rejected tenant selection, revoked membership/credential/grant, scope inflation and cross-tenant administrative assignment. |
| SQL roles and context | Two restricted concurrent connections; matching reads and writes succeed, a missing context returns no protected rows, non-matching inserts/updates are rejected, and prior context disappears after commit and rollback with a forced single-connection pool. Check roles cannot inherit privileged identities or truncate/change protected tables. |
| Resource ownership | Owner and authorized tenant operations succeed; deny peer and foreign-tenant discovery, updates, deletions, nesting, bulk operations, counts, search, streaming, key use and idempotent replay. Verify explicit object grant and its revocation. |
| Worker and Workflow | Concurrent workers claim independently, delegated scope and active identity are checked at dispatch and settlement, foreign queue/reference links are rejected, and lease loss/retries/cancellation and #154 accepted behavior are preserved. |
| Events, audit, and telemetry | Tenant consumer cannot receive another tenant's payload; retry deduplication, SMTP recovery, append integrity and historical signature verification continue. Tenant exports and metrics/log access reveal no foreign data. |
| Keys and recovery | A different tenant or purpose cannot decrypt; restart interrupted rotation; restore keys, data and artifacts from a matching backup; verify historical audit and explicit missing-key/failure behavior. |
| Migration and operations | Validate old and fresh databases, rollback failed validation without data loss, verify ownership indexes and constraints, apply schema from both accepted branch histories, and exercise combined integration CI. Verify dedicated backup, restore and audited exceptional operations. |

## Decisions needed before dependent rollout

1. Decide the disposition of historical tenant-scoped secrets, tasks and
   Workflow definitions/executions that have creator metadata but no privacy
   or sharing record. Treating the creator as owner changes access for
   existing shared automation. Treating every record as shared retains
   category-level access to objects the owner may have intended to be private.
   Proposed rollout is to preserve the records, default new ordinary content
   to private, retain explicitly established tenant-managed use, and require
   audited classification of ambiguous historical records before exposing
   them to anyone other than their verified owner.
2. Set who may authorize access to private objects and recover material from
   a departed account. Proposed normal path is owner-approved, expiring,
   revocable object sharing within one tenant. An organization administrator's
   role alone grants no private access. Cross-tenant sharing and emergency
   recovery require explicitly separate authority and evidence.
3. Approve how to preserve global audit append atomicity while restricting
   chain access. Proposed minimum is a narrow transaction-bound audit writer
   with no general chain read privilege for tenant request roles. Preserve
   existing hashes and exports. Compare tightly scoped database operations
   with an independent audit writer before selecting a mechanism.
4. Agree the initial tenant key custody and recovery model and the isolation
   promise when the tenant runtime database identity is compromised. The
   reference design proposes locally managed wrapping material and
   tenant-specific data keys. Managed deployments can use dedicated databases
   or stronger provider-backed boundaries where their threat model requires it.

Record selected decisions in the Security Specification, Architecture
Baseline and TADR before dependent rollout. Reconcile the Workflow, API and
infrastructure contracts, operations, Sphinx and the Milestones Task List
with the actual implementation. The workstreams remain open until combined
validation and merged acceptance.
