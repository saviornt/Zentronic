"""Canonical ownership map for platform database tables.

The map identifies the subsystem responsible for each table. It is architecture
metadata, not a database authorization or tenant isolation mechanism.
"""

TABLE_OWNERSHIP: dict[str, str] = {
    "organizations": "identity",
    "users": "identity",
    "organization_memberships": "identity",
    "authentication_sessions": "identity",
    "identity_mfa_factors": "identity",
    "identity_mfa_recovery_codes": "identity",
    "identity_authentication_throttles": "identity",
    "identity_password_reset_tokens": "identity",
    "platform_service_identities": "identity",
    "platform_service_credentials": "identity",
    "security_audit_events": "audit",
    "security_roles": "authorization",
    "security_permissions": "authorization",
    "security_role_permissions": "authorization",
    "security_membership_roles": "authorization",
    "security_subject_grants": "authorization",
    "platform_secrets": "secrets",
    "platform_tenant_secret_keys": "secrets",
    "platform_artifacts": "storage",
    "platform_artifact_versions": "storage",
    "platform_artifact_shares": "storage",
    "platform_tasks": "tasks",
    "platform_task_attempts": "tasks",
    "platform_harness_identities": "harnesses",
    "platform_outbox_events": "eventing",
    "platform_processed_events": "eventing",
    "workflow_definitions": "workflows",
    "workflow_execution_shares": "workflows",
    "workflow_versions": "workflows",
    "workflow_executions": "workflows",
    "workflow_task_executions": "workflows",
    "workflow_task_attempts": "workflows",
    "workflow_execution_events": "workflows",
}
