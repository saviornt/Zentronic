# Phase 1 Deployment Acceptance Checklist

This checklist covers deployment-owned verification that cannot be proven by repository CI alone. The Phase 1 implementation PR stack supplies the corresponding code and automated acceptance tests; this checklist must be completed for each production environment before production use.

[#105](https://github.com/saviornt/Zentronic/issues/105) owns this checklist, including deployment configuration, security controls, validation, recovery evidence, and operational approval. Keep it open until actual target-environment evidence is available and approval is recorded. It does not block Phase 2 or later development unless a specific technical or security dependency requires it.

[#55](https://github.com/saviornt/Zentronic/issues/55) tracks repository implementation and reproducible [reference deployment acceptance](REFERENCE_DEPLOYMENT_ACCEPTANCE.md). Record target-environment completion in the [Milestones Task List](../development/Milestones%20Task%20List.md#phase-1-deployment-acceptance--per-environment).

## 1. Database backup and recovery

- Define approved RPO and RTO.
- Set backup frequency, retention, encryption, and off-host storage policy.
- Restrict backup and restore access using least privilege.
- Perform a full-environment restore drill, not only a database-only restore.
- Record measured recovery time, restored migration revision, and application data-integrity results.
- Verify recovery of encryption keys and external storage objects required by restored records.

Runbook: `docs/development/POSTGRES_BACKUP_RESTORE_RUNBOOK.md`. For encryption-key custody, backup, restore, and rotation, see `docs/operations/SECRETS_KEY_MANAGEMENT.md`.

## 2. Audit durability and signing-key custody

- Configure scheduled signed audit exports.
- Replicate exports to independently administered off-host storage.
- Enable immutable/WORM retention where required.
- Define signing-key generation, custody, access, rotation, backup, and revocation.
- Define retention and legal-hold policy.
- Schedule offline verification and alert on missing, invalid, or stale checkpoints.
- Demonstrate recovery of the verification key and verification of a restored export.

Runbook: docs/operations/AUDIT_EXPORT_AND_CHECKPOINTS.md.

## 3. Encryption and MFA recovery

- Store encryption keys in the approved deployment secret manager or protected key store.
- Back up historical keys needed to decrypt retained data.
- Perform key rotation and historical-key recovery drills.
- Perform MFA-secret recovery tests without exposing plaintext factors or recovery codes.
- Record key recovery RTO and authorized custodians.

## 4. Email and event transport

- Configure the production SMTP/password-reset delivery adapter.
- Configure the selected outbox transport or broker.
- Verify delivery acknowledgements, retries, duplicate handling, dead-letter/terminal-failure inspection, and alerting.
- Confirm outbox retention exceeds the operational recovery window.
- Verify no plaintext reset token or sensitive payload is present in logs, broker metadata, or dead-letter records.

## 5. Artifact ingress and storage

- Set reverse-proxy and ingress request-body limits to support the intended application upload limit without exceeding the platform's configured maximum.
- Verify oversized artifact and version uploads are rejected at the ingress boundary.
- Verify rejected requests leave no orphaned files or database records.
- Confirm storage-root permissions, capacity monitoring, backup, and cleanup policy.
- Validate no-store and authorization behavior through the deployed proxy path.

## 6. Worker operations

- Configure an independent worker supervisor with bounded restart/backoff behavior.
- Set production concurrency and database pool sizing.
- Tune task lease and heartbeat intervals against expected task duration and shutdown grace periods.
- Verify process termination, replacement-worker recovery, stale-worker fencing, and duplicate execution behavior in the deployment topology.
- Alert on expired leases, repeated failures, queue age, and worker unavailability.

## 7. Observability and readiness

- Configure OTLP endpoint, authentication headers, TLS, and retry/export timeout policy.
- Verify spans and metrics reach the external collector after normal operation and graceful shutdown.
- Configure authenticated Prometheus scraping and confirm the deployed scrape target is healthy.
- Configure dashboards and alerts for API readiness, subsystem health, database pool pressure, worker queue age, outbox failures, and telemetry export failures.
- Verify telemetry and logs do not contain credentials, reset tokens, secret values, or sensitive request payloads.

## Evidence record

For each environment, retain:
- Environment identifier and deployment version.
- Drill/test date and operator.
- Configuration reference identifiers (never secret values).
- Test/incident/change reference.
- Expected and observed result.
- Measured RPO/RTO or recovery time where applicable.
- Follow-up actions, owner, and due date.

Mark a milestone item complete only after recording evidence. A successful application CI run is not evidence that an external provider, proxy, collector, broker, backup destination, or production supervisor is configured correctly.
