# Phase 1 reference deployment evidence

The [Phase 1 implementation status](../development/PHASE_1_IMPLEMENTATION_STATUS.md)
records repository acceptance. Reference drills exercise a reproducible local
topology. [#55](https://github.com/saviornt/Zentronic/issues/55) tracks
repository implementation and reference deployment acceptance until it is
implemented, merged, and validated. Target environments have their own
[deployment acceptance procedures](PHASE_1_DEPLOYMENT_ACCEPTANCE.md).

## Reproduce the PostgreSQL recovery drill

Use Docker, Python 3.14, OpenSSL, and the locked project dependencies. Run
from the repository root.

```bash
uv sync --locked --extra dev
bash scripts/reference_postgres_recovery.sh
```

The drill starts a disposable PostgreSQL 18 container on a dynamically
allocated loopback port, applies Alembic migrations, and writes a synthetic
organization marker. It uses the repository's backup, verification, and
restore scripts, restores into an empty database, and compares the restored
Alembic revision and marker. It reports elapsed restore and verification time.
The drill also seeds synthetic artifact and secret records. It restores the
artifact archive and key backup to separate paths, loads metadata and
ciphertext from the recovered database, and verifies the artifact bytes,
SHA-256 digest, and secret decryption. The drill recovers Ed25519 signing
and public verification keys, exports the restored audit chain, and verifies
both signed exports with the database URL unset. It compares the complete
nonempty event histories, confirms the recovered MFA factor, rotates the secret
and MFA ciphertext to a new key, and verifies a second rotation changes zero
records. The temporary container, archive, and key files are removed on exit.
The main CI workflow runs the same command on a disposable database.

## Recorded evidence

| Scope | Environment and revision | Observed result |
| --- | --- | --- |
| PostgreSQL logical recovery | Codex Cloud, Docker PostgreSQL 18, November 30, 2026. Application baseline `7947902c07cbbd89a21ab1cc9106c8257b5355b8`. | Archive checksum, structure, and manifest verified. The restored marker and Alembic revision `0020_audit_integrity` matched. Restore and readback took less than one second at the script's measurement resolution. |
| Repository integration tests | Fresh cloud PostgreSQL database, same application baseline with the local documentation and test isolation changes. | Relevant tests for historical secret-key recovery, artifact storage, outbox retry, and hard-killed worker replacement ran in the 141-test passing application suite. |
| Combined database, artifact and key recovery | Codex Cloud, Docker PostgreSQL 18, November 30, 2026. Application baseline `07b8d65777fb28a8f3442a7616d8fd6f26a08ee2`. | Restored revision `0020_audit_integrity`, matched the restored artifact to its database digest and size, and decrypted the restored secret using the separately restored key. |
| Combined audit and historical-key recovery | Codex Cloud disposable Docker PostgreSQL 18, November 30, 2026. Application base `59d16d2`. Command: `bash scripts/reference_postgres_recovery.sh`. | Backup, restore, restored MFA proof, and offline audit verification took 2,168 ms together. Both exports verified against the restored public key and contained identical nonempty histories. Rotation changed one secret and one MFA factor. The second pass changed zero, and verification with only the new key succeeded. |

## Evidence still required

- Extend reference evidence to the controlled SMTP and event adapters, ingress
  limits, worker supervision, and external telemetry and alerts.
- [Target-environment operational acceptance](https://github.com/saviornt/Zentronic/issues/105) carries the full deployment checklist forward. Record actual deployment evidence and approval there.
- Each deployment needs an approved RPO/RTO, measured full recovery, tested
  off-host backups and audit retention, and evidence of key custody and recovery.
- Record real SMTP and event transport delivery, proxy and ingress limits,
  worker supervisor recovery and alerting, and authenticated external
  telemetry for the target deployment.
