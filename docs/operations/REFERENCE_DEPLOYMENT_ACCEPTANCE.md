# Phase 1 reference deployment evidence

The [Phase 1 implementation status](../development/PHASE_1_IMPLEMENTATION_STATUS.md)
records repository acceptance. Reference drills exercise a reproducible local
topology. Target environments have their own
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
The temporary container and its backup are removed on exit.

## Recorded evidence

| Scope | Environment and revision | Observed result |
| --- | --- | --- |
| PostgreSQL logical recovery | Codex Cloud, Docker PostgreSQL 18, November 30, 2026. Application baseline `7947902c07cbbd89a21ab1cc9106c8257b5355b8`. | Archive checksum, structure, and manifest verified. The restored marker and Alembic revision `0020_audit_integrity` matched. Restore and readback took less than one second at the script's measurement resolution. |
| Repository integration tests | Fresh cloud PostgreSQL database, same application baseline with the local documentation and test isolation changes. | Relevant tests for historical secret-key recovery, artifact storage, outbox retry, and hard-killed worker replacement ran in the 141-test passing application suite. |

## Evidence still required

- A reference full-environment restore must cover database, artifact storage,
  encryption keys, and audit signing or verification material together.
- Each deployment needs an approved RPO/RTO, measured full recovery, tested
  off-host backups and audit retention, and evidence of key custody and recovery.
- Record real SMTP and event transport delivery, proxy and ingress limits,
  worker supervisor recovery and alerting, and authenticated external
  telemetry for the target deployment.
