\set ON_ERROR_STOP on

-- Run after migrations as the schema owner. The login must already exist.
GRANT USAGE ON SCHEMA public TO :"runtime_role";
GRANT SELECT ON organizations, users, organization_memberships, security_permissions TO :"runtime_role";
GRANT UPDATE (password_hash) ON users TO :"runtime_role";

-- PostgreSQL requires a column UPDATE grant to take a membership key-share lock.
GRANT UPDATE (id) ON organization_memberships TO :"runtime_role";

GRANT SELECT, INSERT, UPDATE ON authentication_sessions, identity_mfa_factors,
    identity_mfa_recovery_codes, identity_password_reset_tokens,
    platform_service_identities, platform_service_credentials TO :"runtime_role";
GRANT SELECT, INSERT, UPDATE, DELETE ON identity_authentication_throttles TO :"runtime_role";

GRANT SELECT, INSERT, UPDATE ON security_roles, security_subject_grants TO :"runtime_role";
GRANT SELECT, INSERT, DELETE ON security_role_permissions, security_membership_roles TO :"runtime_role";

GRANT SELECT, INSERT, UPDATE ON platform_secrets, platform_tenant_secret_keys,
    platform_artifacts, platform_harness_identities, platform_tasks TO :"runtime_role";
GRANT SELECT, INSERT ON platform_artifact_versions TO :"runtime_role";
GRANT SELECT, INSERT, DELETE ON platform_artifact_shares TO :"runtime_role";
GRANT UPDATE (id) ON platform_artifact_shares TO :"runtime_role";

GRANT SELECT, INSERT ON platform_outbox_events TO :"runtime_role";
GRANT INSERT ON security_audit_events TO :"runtime_role";
GRANT EXECUTE ON FUNCTION public.zentronic_audit_chain_head() TO :"runtime_role";
