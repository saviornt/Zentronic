# Audit Export and External Checkpoint Operations

## Purpose and trust boundary

Zentronic stores audit events in PostgreSQL as an append-only, SHA-256-linked sequence. Database triggers and chain verification protect against ordinary mutation paths and detect inconsistent history. They do not protect against a database administrator who can rewrite the entire database and recompute the chain.

This procedure creates a separately stored export whose checkpoint metadata is signed with an operator-controlled Ed25519 private key. The private key must remain outside PostgreSQL and outside the application runtime's normal writable storage. Store the export on an independently administered or off-host destination. Keep the public key in a separately controlled trust store for offline verification.

The export contains the full audit event sequence. It is intentionally non-destructive: it does not delete, truncate, or age out source audit rows. Retention of exported copies is an operator policy and must preserve the required compliance/legal hold periods.

## Key creation and custody

Create the signing key on a controlled administrative host:

```sh
openssl genpkey -algorithm Ed25519 -out audit-signing-key.pem
chmod 0600 audit-signing-key.pem
openssl pkey -in audit-signing-key.pem -pubout -out audit-signing-public.pem
```

- Keep the private key offline or in an approved secrets/key-management system.
- Do not place the private key in the repository, container image, PostgreSQL, application environment, or artifact storage.
- Back up the private key through the organization's separately controlled key-backup procedure. A lost key prevents creation of future checkpoints with that identity; it does not invalidate already signed exports.
- Distribute the public key and verify its SHA-256 fingerprint out of band before trusting exports.
- Rotate keys through an explicit trust transition: retain old public keys for historical verification and publish the new public-key fingerprint before signing with the new key.

## Create an export

Run from an environment with the Zentronic package installed and database connection configured:

```sh
uv run zentronic-audit export \
  --private-key /secure/offline/audit-signing-key.pem \
  --output /mnt/off-host-audit/audit-export-$(date -u +%Y%m%dT%H%M%SZ).json
```

The command:
1. Reads the complete audit chain in canonical chronological order.
2. Recomputes each event hash and rejects an inconsistent chain.
3. Builds checkpoint metadata containing the event count, first and last event identifiers, checkpoint time, and chain-head hash.
4. Signs the canonical checkpoint metadata using Ed25519.
5. Atomically writes a mode-0600 export file.

The destination should be a mounted off-host volume or another independently administered storage target. A successful local write alone does not prove off-host replication; operators must verify the destination's independent durability and monitoring.

## Verify an export offline

Copy the export and trusted public key to a verification host. No database connection is required:

```sh
uv run zentronic-audit verify \
  --public-key audit-signing-public.pem \
  --input audit-export-20261130T000000Z.json
```

A successful verification confirms:
- The Ed25519 signature matches the trusted public key and recorded fingerprint.
- Every exported event is linked from the genesis hash and its digest matches its contents.
- The event count, first/last identifiers, and chain-head hash match the signed checkpoint.

Verification fails on signature, event, ordering, or checkpoint metadata tampering. Preserve the exact export and public key used for verification as evidence.

## Scheduling, retention, and recovery

- Schedule exports at a frequency derived from the deployment's audit recovery-point objective. Phase 1 does not prescribe a universal interval.
- Monitor export job success, destination availability, export age, and verification results.
- Periodically verify retained exports on a separate host.
- Retain exports according to the deployment's compliance and legal-hold requirements; do not purge database audit history as a substitute for verified archival.
- Record the public-key fingerprint, export timestamp, event count, chain-head hash, destination, and verification outcome in deployment operations records.
- Define and test recovery of the signing key and off-host export destination as part of the deployment's backup/restore exercises.

## Limitations

- This is a complete-chain JSON export, not an incremental streaming archive. Export and verification cost grow with audit-history size.
- The signature authenticates the checkpoint metadata and the event chain head. The exported event list is independently rehashed during verification.
- A checkpoint proves the exported chain state as of its signed time. It cannot prove that an attacker did not remove events before the first independently stored checkpoint.
- External storage durability, immutability/WORM controls, key custody, scheduling, alerting, and retention enforcement remain deployment responsibilities.

## Version 2 ML-DSA-65 checkpoints

The default signing and verification policy remains Ed25519 version 1. For
version 2, generate a separate ML-DSA-65 key with a provider that supports
[FIPS 204](https://csrc.nist.gov/pubs/fips/204/final). OpenSSL 3.5 and later can
generate a seed-only PKCS#8 PEM key using the same custody procedure above.

```sh
umask 077
openssl genpkey -algorithm ML-DSA-65 -provparam ml-dsa.output_formats=seed-only \
  -out audit-mldsa65-private.pem
openssl pkey -in audit-mldsa65-private.pem -pubout -out audit-mldsa65-public.pem
```

The pinned Python provider rejected the combined seed-and-expanded key emitted
by the tested OpenSSL version's default format. Verify serialization and provider
support before switching an operational export job.

Run both `zentronic-audit export` and `zentronic-audit verify` with
`--algorithm ml-dsa-65` and the appropriate independently held key. The
invoking job selects the verification policy. A version 1 document fails
under the ML-DSA-65 policy. Historical Ed25519 files remain verifiable with
their original trust records and the version 1 policy. Retain the new reader
for version 2 exports even if new signing reverts to version 1.

Version 2 signs the format, algorithm, ledger scope, SHA-384 fingerprint of
the DER SubjectPublicKeyInfo, original checkpoint fields, and SHA-512 digest
of the entire canonical event array. Both canonical encodings use compact
UTF-8 JSON with sorted keys, no ASCII escaping, and no trailing newline.
Verification checks the original SHA-256 event links and the signed SHA-512
manifest. The original event hashes and existing exports are preserved.

Record key algorithm, purpose, fingerprint, activation and retirement
alongside offline trust evidence before rotating a signing key. Withhold a
compromised key from verification policy and preserve its revocation date and
the independently timestamped evidence used for any historical adjudication.
Keep version 1 and version 2 trust records separately and test both readers
after restoring the audit database or evidence archive.

This command covers platform audit exports. Ingress TLS, application service
credentials, provider interoperability and performance remain separate
PQC-[beta] acceptance criteria.

## Database role separation

Grant the application database role only the ledger operations that it needs
to append an event. The chain head reader returns the last hash and timestamp.
The function owner must be the trusted migration or audit schema owner and
must keep access to the ledger. The function uses a fixed search path and
qualified references. Public execution is revoked.

```sql
GRANT INSERT ON public.security_audit_events TO zentronic_runtime;
GRANT EXECUTE ON FUNCTION public.zentronic_audit_chain_head() TO zentronic_runtime;
GRANT SELECT ON public.security_audit_events TO zentronic_audit_reader;
```

Create these roles independently using the site's PostgreSQL provisioning
procedure. Ensure the runtime does not inherit the reader or owner role and
has no general ledger SELECT or owner privileges. Schedule full verification
and export with the dedicated reader credential in the operator process's
`ZENTRONIC_DATABASE_URL`. Keep its credential outside the API and workers.
A direct connection as a database superuser bypasses these role boundaries.
