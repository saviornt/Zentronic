# Local Secrets Key Management and Recovery Runbook

**Scope:** Phase 1 self-hosted encrypted secrets, MFA factors, and encrypted password-reset outbox payloads.  
**Implementation:** `LocalEncryptedSecrets`, `zentronic-generate-keys`, and `zentronic-rotate-secrets`. **Acceptance:** PostgreSQL restore/re-encryption CI [#46383720243](https://github.com/saviornt/Zentronic/actions/runs/46383720243) passed on head `aa1b92d9bd780707ae763ad4a6fd9cd9fb925f4f`.

This runbook defines the initial local key-management and recovery model. It does not claim an HSM, hosted KMS, OpenBao, or external secret-manager integration. Deployments may store the same key material in an approved external secret manager, but Zentronic retains provider-neutral encryption contracts.

## 1. Key responsibilities

| Setting | Purpose | Recovery requirement |
|---|---|---|
| `ZENTRONIC_SECRETS_MASTER_KEY` | Active AES-256-GCM key for new secret, MFA, and encrypted reset-token data | Must be recoverable independently of PostgreSQL backups |
| `ZENTRONIC_SECRETS_MASTER_KEY_ID` | Identifier embedded in versioned ciphertext | Must match the active key bundle |
| `ZENTRONIC_SECRETS_DECRYPTION_KEYS` | JSON map of historical key IDs to keys needed to decrypt retained ciphertext | Retain every key needed by live data and retained backups |
| `ZENTRONIC_SECRETS_LEGACY_KEY_ID` | Key ID for the original unversioned nonce/ciphertext envelope, when present | Must identify a key present in the decryption keyring |
| `ZENTRONIC_AUTH_THROTTLE_KEY` | HMAC key used to derive durable authentication-throttle identifiers | Keep stable across restarts and database recovery |
| `ZENTRONIC_JWT_SIGNING_KEY` and `ZENTRONIC_JWT_VERIFICATION_KEYS` | JWT signing and verification key material | Preserve active and still-valid verification keys independently |
| `ZENTRONIC_METRICS_AUTH_TOKEN`, `ZENTRONIC_SMTP_PASSWORD`, `ZENTRONIC_OTLP_HEADERS` | Separate service credentials | Recover from the deployment secret store as required |

The secrets master key is not stored in PostgreSQL or alongside ciphertext. Versioned AES-GCM envelopes include a non-secret key ID; the key material itself is supplied by process configuration. Encryption is authenticated and bound to the secret, tenant, user MFA factor, or outbox event context.

## 2. Generate initial keys

Run the key generator in a protected operator session:

```bash
uv run zentronic-generate-keys
```

The command prints candidate values for:
- A URL-safe base64 32-byte secrets master key.
- A JWT signing key.
- An authentication-throttle HMAC key.

It does not write keys to files. Capture the output directly into the approved secret manager or a protected provisioning workflow. Do not paste it into tickets, chat, shell history, CI logs, source files, container images, or an ordinary configuration artifact.

For a self-hosted deployment:
1. Assign a unique secrets key ID, such as `v1`.
2. Store the master key and ID as `ZENTRONIC_SECRETS_MASTER_KEY` and `ZENTRONIC_SECRETS_MASTER_KEY_ID`.
3. Store the throttle key separately as `ZENTRONIC_AUTH_THROTTLE_KEY`.
4. Configure JWT signing and verification material independently.
5. Set production-only credentials such as the database URL, metrics token, and SMTP credentials in the same approved secret-delivery system, not in the repository.

The application requires a secrets master key in staging and production. Production also requires an explicit non-development throttle key, JWT signing key, secure cookie configuration, trusted hosts, and production SMTP configuration.

## 3. Protect and back up key material

Maintain a recovery bundle that contains the configuration values needed by the exact application release and every key ID still referenced by retained data or backups.

Minimum controls:
- Store the bundle in an encrypted secret manager or an encrypted offline vault with access control and audit history.
- Keep a recovery copy in a separate failure domain from the PostgreSQL database and artifact storage.
- Restrict access to named custodians using least privilege and MFA.
- Record non-secret key IDs, creation dates, active/retired state, algorithm, and custodian; never record key values in the inventory.
- Protect backup decryption credentials separately from the encrypted backup.
- Test that an authorized recovery operator can retrieve the bundle without exposing values in logs or tickets.
- Retain historical keys for at least as long as any database backup, snapshot, or exported data that may contain ciphertext encrypted with those keys.

A database backup alone is insufficient. Restoring the database without its matching keyring can make secrets, MFA factors, and pending password-reset notification payloads unreadable. Never generate a replacement key and assume it can decrypt existing data.

## 4. Restore after database recovery

Follow `docs/development/POSTGRES_BACKUP_RESTORE_RUNBOOK.md` to restore PostgreSQL into an isolated recovery environment.

Then:
1. Retrieve the key bundle corresponding to the restored backup's application/configuration version.
2. Restore the active secrets key, its key ID, every required historical decryption key, and the legacy key ID if the original unversioned envelope is still present.
3. Restore JWT, throttle, SMTP, and other credentials separately according to the incident scope.
4. Start the application and run the secret/MFA recovery acceptance checks before reconnecting production traffic.
5. Verify a representative retained secret can be decrypted and that the application can read the restored MFA and pending encrypted reset-token records.
6. Record the recovered key IDs, application release, database migration revision, and measured recovery time. Do not record key values.

If a required historical key is unavailable:
- Stop the recovery/rotation operation and retrieve the key from the protected recovery copy.
- Do not overwrite ciphertext, delete affected records, reset key IDs, or create a new key under an old key ID.
- The application must fail closed with a key-unavailable error. The original ciphertext must remain unchanged so it can be recovered when the correct key is restored.

## 5. Rotate the secrets encryption key

Rotation re-encrypts secret records, TOTP factors, and queued password-reset outbox tokens. It does not rotate JWT signing keys, the authentication-throttle key, SMTP credentials, metrics credentials, or OTLP headers.

Before rotation:
1. Take and verify a PostgreSQL backup.
2. Back up the complete current key bundle, including all historical keys.
3. Generate a new 32-byte secrets key and assign a new, never-reused key ID (for example, `v2`).
4. Configure the new key as active and retain the old key in `ZENTRONIC_SECRETS_DECRYPTION_KEYS`.

Example configuration shape (use secret-manager references in production, not literal values in a committed file):

```dotenv
ZENTRONIC_SECRETS_MASTER_KEY=<new-v2-base64-key>
ZENTRONIC_SECRETS_MASTER_KEY_ID=v2
ZENTRONIC_SECRETS_DECRYPTION_KEYS={"v1":"<old-v1-base64-key>"}
```

For the original unversioned ciphertext format, also configure `ZENTRONIC_SECRETS_LEGACY_KEY_ID` to the historical key ID and include that key in the decryption map.

Run the bounded rotation command with the normal database connection and the full keyring loaded:

```bash
uv run zentronic-rotate-secrets
```

The command:
- Re-encrypts secret records, MFA factors, and encrypted password-reset outbox payloads in bounded batches.
- Uses the active key ID for all newly written ciphertext.
- Records a security audit event for each batch that rotates data.
- Fails closed if a required historical key is missing.

After rotation:
1. Confirm the command completed successfully and review its per-category totals.
2. Run it a second time; a successful zero-rotation pass confirms the current database no longer contains ciphertext that needs re-encryption by this command.
3. Restart API, worker, and outbox processes with the same active key and historical decryption keyring.
4. Verify representative secret retrieval, MFA challenge/recovery behavior, and password-reset outbox processing.
5. Keep the old key available while any retained backup or snapshot may still require it.
6. Remove an old key from the live decryption configuration only after confirming no live ciphertext or recoverable backup depends on it and the retention owner approves.

Do not reuse a retired key ID for different key material. Do not delete historical keys merely because the current database has been rotated; older backups can still contain old ciphertext.

## 6. JWT and throttle key changes

JWT signing-key rotation is separate from secrets encryption rotation. When rotating JWT keys:
- Configure the new active signing key and key ID.
- Keep old verification keys available for the maximum lifetime of tokens already issued with them.
- Validate issuer, audience, algorithm, and key ID behavior before removing old verification keys.
- For asymmetric algorithms, keep private signing keys and public verification keys separately protected.

Keep `ZENTRONIC_AUTH_THROTTLE_KEY` stable across ordinary deployments and database restores. It is used to derive the identifiers stored in the durable throttle table; replacing it makes existing throttle rows unmatchable by the new process key and can effectively reset active throttle state. Rotate it only through a separately planned operational procedure.

## 7. Recovery and rotation acceptance

The repository acceptance suite verifies:
- Versioned AES-256-GCM encryption and context authentication.
- Historical-key decryption and key rotation.
- Missing historical keys fail closed without mutating ciphertext.
- Restoring the required historical key restores decryption.
- Database-backed recovery can be validated across application lifespans and service instances.

Deployment owners must additionally retain evidence of:
- Successful recovery of the encrypted key bundle by an authorized operator.
- Full database plus keyring restore into an isolated environment.
- Measured key-recovery time and custodian approval.
- Rotation completion and the retained-backup window for historical keys.

This runbook is the Phase 1 local key-management and recovery procedure. External KMS/HSM integrations and automated provider-side rotation remain future adapter implementations.

## Tenant vault data keys

Vault writes use a random AES-256-GCM data key scoped to the owning tenant.
PostgreSQL stores the wrapped key and its non-secret identifier. A key
reference is valid only within its tenant. The authenticated encryption
context binds wrapping to the tenant and key ID, and binds secret
ciphertext to its tenant, record, key and purpose. The configured wrapping
material stays outside PostgreSQL. Identity MFA and recovery retain their
separate encryption contexts and legacy format readers.

Before rotating keys, back up the database and the external wrapping
keyring separately. Deploy newly configured wrapping material across all
writers together and retain old wrapping keys while any live or retained
backup requires them. The rotation scan migrates historical global-key
vault ciphertext to the tenant key and rewraps active tenant keys when the
configured wrapping version changes. Run additional scans if rows were
locked or a pass was interrupted. Retired wrapped keys stay available for
historical reads and backups. Do not retire wrapping material until those
keys and all required backups have been accounted for.

A privileged operator may activate a new data key for a specific tenant
with `zentronic-rotate-secrets --activate-tenant-key ORGANIZATION_ID`.
New writes use the new key. The regular batch scan moves existing active
vault values to the current key. Activation preserves the previous key and
ciphertext. Keep application, schema, wrapped keys and externally held key
material consistent when restoring. Downgrading the tenant key schema is
blocked once keys exist. Restore a matched pre-upgrade snapshot if the older
reader is required.

## Vault database roles

Vault policies require both the authenticated account and selected tenant of
the current transaction. Platform secret records use both settings and
wrapped vault keys use the selected tenant. A restricted runtime login also
needs ordinary table privileges for vault operations.

To run authorized key rotation under a dedicated non-owner login, create a
NOLOGIN group named `zentronic_vault_maintenance` and grant it only to the
authorized operator identity. Grant the operator the DML and audit writer
permissions required by the rotation command. Keep this group outside
request and worker runtime identities. The rotation privilege covers the
vault tables; configured grants for Identity key material and outbox recovery
tokens remain operation-specific.

A database owner without a matching scope is subject to the forced policies.
Use the separately controlled backup role for full logical backups. As with
the harness policy, the transaction scope protects ordinary application
operations and pooled connections. A compromised shared SQL credential
reads its granted tables and can set session parameters, so deployments
requiring that stronger boundary need independently scoped credentials
or databases.
