# Phase 1 Post-Merge Acceptance Audit

**Baseline branch:** `main`  
**Baseline commit:** `d0b3d21520e914836d4a17ba6865150f512d0914`  
**Audit date:** 2026-11-29  
**Current-main CI:** [Run #46344163879](https://github.com/saviornt/Zentronic/actions/runs/46344163879) — passed  
**Remediation-head CI:** [Run #46351671047](https://github.com/saviornt/Zentronic/actions/runs/46351429024) — passed (55 tests)  
**PR #19 lifecycle-health CI:** [Run #46372719374](https://github.com/saviornt/Zentronic/actions/runs/46372719374) — passed on current PR #19 head  
**PR #20 service-principal boundary CI:** [Run #46373335590](https://github.com/saviornt/Zentronic/actions/runs/46373335590) — passed on current PR #20 head  
**PR #21 signed audit export CI:** [Run #46374386885](https://github.com/saviornt/Zentronic/actions/runs/46374386885) — passed on head `3916ee1596c6a3c9583a6e284fe91483e541f42b`  
**PR #22 worker process recovery:** [Run #46374898514](https://github.com/saviornt/Zentronic/actions/runs/46374898514) — passed on head `e267d511e3880c9ae9da81cbc7ee1e25294f63ad`  
**PR #23 API service boundaries:** [Run #46375368819](https://github.com/saviornt/Zentronic/actions/runs/46375368819) — passed on head `d79a451622178c1dd347dd12e239f901820b2287`  
**PR #24 authorization API boundaries:** [Run #46377020766](https://github.com/saviornt/Zentronic/actions/runs/46377020766) — passed on head `fb688ca35d080f1fd5d4e4e50fd5c1e53923d645`  
**PR #25 authentication and secrets API boundaries:** [Run #46377905200](https://github.com/saviornt/Zentronic/actions/runs/46377905200) — passed on head `28ae832f5caa6c4ee6a4e55215aa0b6f51395b4d`  
**PR #26 database ownership boundaries:** current-head CI pending
**Disposition:** Phase 1 remains **not accepted**. This audit records the gaps found after PRs #6 and #7 were merged. It is a working audit register, not a replacement for the governing specifications.

## 1. Audit method

The audit compared the current `main` tree—not the former PR branches—with:

- `docs/development/01_Platform_Foundation.md`
- `docs/specs/08 - Platform Foundation Implementation Specification.md`
- `docs/specs/05 - Security Specification.md`
- `docs/specs/10 - Platform Backend API Specification.md`
- `docs/development/PHASE_1_IMPLEMENTATION_STATUS.md`
- Current source, integration/unit tests, CI workflows, and operational scripts.

A green CI run is evidence that the configured jobs passed. It does not establish that every acceptance criterion is implemented or tested.

## 2. Findings

The following findings are evidence gaps unless the follow-up tests demonstrate an implementation defect. A missing test must not be represented as proof that the underlying feature is absent.

| ID | Area | Evidence found on main | Gap requiring closure | Classification |
|---|---|---|---|---|
| P1-A01 | Reproducible install and quality | `uv.lock`; locked install; Ruff format/lint; mypy; pytest; Bandit; pip-audit all configured in CI | Retain exact current-main run as evidence; no further implementation gap identified in this area by this audit | Evidence captured |
| P1-A02 | Backup/restore | CI performs PostgreSQL custom-format backup, restores into a separate database, and checks a restored marker; `POSTGRES_BACKUP_RESTORE_RUNBOOK.md` now documents operator steps, key recovery, and validation | Runbook is added; deployment owners must still define RPO/RTO, retention, access controls, and prove periodic full-environment restore drills | Partially addressed / operational ownership |
| P1-A03 | Application lifecycle | Lifespan acceptance covers readiness transitions, mandatory database startup failure, telemetry/engine cleanup, and registry rollback; the registry now isolates per-subsystem health-check exceptions, logs shutdown failures with subsystem name and exception type without logging exception messages, and the application registers the real filesystem artifact-storage adapter with a non-destructive writable-root probe; unit and PostgreSQL-backed HTTP acceptance assert actual subsystem readiness (PR #19 CI #46372719374 passed) | Add further real managed subsystems only with clear lifecycle ownership; exercise deployment-level shutdown diagnostics and verify optional-vs-required subsystem readiness policy | Remediation implemented and CI passed; deployment-level operational verification remains |
| P1-A04 | Migrations and persistence | CI upgrades from `0001_platform_foundation` after inserting representative identity, audit, task, and outbox records and verifies their preservation; new isolated PostgreSQL CI scenario deliberately fails `0002_outbox_leases`, verifies Alembic remains at revision 0001 and the injected pre-existing column remains intact, then removes the conflict and successfully retries to head; PR #18 CI #46368787474 and #46368807184 passed | Additional failure points and any separately supported historical deployment snapshots remain to be enumerated; operational recovery still depends on backups | Partially addressed / CI passed |
| P1-A05 | Human authentication/session | HTTP acceptance covers login, cookie flags, CSRF, privileged MFA, logout, recovery codes, encrypted password-reset delivery, one-time reset, session revocation, password replacement, replay rejection, generic unknown-account response, idle-session expiry, reset-token expiry, request/completion throttle boundaries and window expiry, revoke-others, session rotation, and absolute-expiry enforcement; CI #46359721823 passed (77 tests) | Production SMTP delivery and deployment-specific session/throttle policy tuning remain operational verification items | Acceptance coverage passed / operational verification open |
| P1-A06 | MFA and abuse controls | TOTP replay rejection, encrypted factor persistence, single-use recovery codes, shared throttle state, and HTTP-level lockout plus throttle-window recovery; CI #46356163548 passed (70 tests) | Cross-worker MFA abuse scenarios and operator alerting/response remain operational verification items | Acceptance coverage passed |
| P1-A07 | Service identity | HTTP acceptance covers digest storage, token exchange, scoped task submission, rotation, immediate identity revocation, insufficient-scope rejection, denial when a service token reads another organization's task, caller-supplied organization-header isolation, persisted task organization ownership, and cross-organization credential-rotation denial; PR #20 CI #46373335590 passed | Extend to other resource types and explicit delegation/revocation only where supported by the Phase 1 API | Core tenant-bound service-principal acceptance passed; broader resource matrix remains scoped to exposed operations |
| P1-A08 | Authorization | PostgreSQL integration covers organization-scoped role membership, role removal, direct-grant resource-ID matching, expiry, revocation, and tenant isolation; HTTP acceptance verifies audited non-admin denials, cross-tenant role assignment/grant create/revoke rejection without foreign-record mutation, and service-principal tenant-bound task submission/credential rotation; PR #13 CI #46366875407 and PR #20 CI #46372841111 passed | Extend resource-specific authorization only for additional resource operations required by the Phase 1 API; verify delegated authority if such APIs are present | Core role/grant and service-principal tenant-boundary acceptance passed; remaining resource-specific coverage under audit |
| P1-A09 | Audit | PostgreSQL acceptance verifies committed persistence, rollback atomicity, fail-closed behavior, SHA-256 hash-chain verification, and rejection of UPDATE/DELETE mutations; migration backfills existing records and database triggers reject UPDATE/DELETE/TRUNCATE; the writer serializes concurrent appends with a transaction-scoped advisory lock; PR #11 CI #46364788832 passed. PR #21 adds Ed25519-signed full-chain exports, offline signature and chain verification, tamper detection tests, and `docs/operations/AUDIT_EXPORT_AND_CHECKPOINTS.md`; PR #21 CI #46374386885 passed on head `3916ee1596c6a3c9583a6e284fe91483e541f42b` | Deployment scheduling, independent off-host durability/immutability, signing-key custody/rotation, retention/legal-hold enforcement, and periodic offline verification must be proven in deployment operations. Hash chaining alone does not protect against a database superuser rewriting the entire chain | Signed checkpoint implementation and automated validation passed; deployment-owned operational acceptance remains |
| P1-A10 | Secret management | PostgreSQL acceptance covers CRUD, ciphertext-at-rest, tenant denial, and persisted denial audit events with HTTP request correlation; key rotation from v1 to v2 verifies decryption under the new keyring and its audit event; unit acceptance verifies missing historical keys fail closed for decrypt/reencrypt and that ciphertext remains recoverable when the required key is restored; PR #10 CI #46364577912 and #46364583028 passed (103 tests) | Operational key backup/restore drills, key custody, and recovery-time verification remain open | Acceptance coverage passed / operational verification open |
| P1-A11 | Artifact storage | PostgreSQL acceptance covers streaming, versions, tenant denial, soft deletion, permanent cleanup, and audit events for creation, versioning, reads, deletion, and purge; HTTP acceptance verifies upload/download, versioning, CSRF-protected mutations, cross-tenant denial, no-store responses, HTTP 413 for oversized create/version uploads, no orphaned files after rejection, and preservation of the latest valid version; PR #12 CI #46365679729 and #46365704826 passed (105 tests each) | Broader artifact ownership/resource-policy matrix and production ingress/proxy request-size alignment remain open | Partially addressed / CI passed |
| P1-A12 | Durable task worker | PostgreSQL worker acceptance covers handler execution, attempt persistence, retry state, registered-task-type isolation, bounded shutdown, expired-lease recovery, heartbeat lease loss, handler cancellation, stale-worker fencing, replacement-worker recovery after process loss, and concurrent independent workers competing for one task with exactly one claim/attempt; PR #14 CI #46367264065 passed (108 tests) | PR #22 adds a SIGKILL/replacement-process PostgreSQL acceptance test; CI #46374898514 passed on head `e267d511e3880c9ae9da81cbc7ee1e25294f63ad` | Partially addressed / CI passed |
| P1-A13 | Harness boundary | Queue integration proves platform claim/recovery excludes harness work; AST architecture checks enforce platform-only worker imports, queue filters, handler registrations, and task model constraints; CI run #46356163548 passed (70 tests) | PR #22 adds a worker-level regression proving harness-targeted queue rows remain unclaimed by platform workers; CI #46374898514 passed. Actual isolated harness execution is Phase 5 | Partially addressed / tests passed |
| P1-A14 | Transactional outbox | Acceptance covers rollback, retry, expired-lease reclaim, stale dispatcher fencing, terminal failure, retention, concurrent dispatch lease exclusivity, inbox deduplication, and inbox handler rollback; CI #46356163548 passed (70 tests) | External transport delivery guarantees and production broker integration remain operational verification items | Acceptance coverage passed |
| P1-A15 | Readiness and observability | Lifecycle acceptance verifies database-backed readiness; PostgreSQL-backed HTTP acceptance exercises the mounted `/metrics` route, rejects missing/invalid bearer credentials, and confirms Prometheus text plus no-store/nosniff headers; middleware tests verify credentials and request payloads are absent from logs and span attributes; OTLP tests verify optional configuration, endpoint/header propagation, malformed-header rejection, and batch-span export on provider shutdown; PR #16 CI #46368167138 passed (112 tests) | External OTLP collector delivery/retry behavior and deployment-side metrics scrape configuration remain open | Partially addressed / CI passed |
| P1-A16 | Architecture boundaries | `tests/architecture/test_platform_harness_boundary.py` enforces platform/harness execution constraints; PR #23 adds core/subsystem dependency-direction checks, caller-owned transaction checks, and task/harness API persistence isolation; CI #46375368819 passed. PR #24 extends persistence isolation to authorization and service-identity routes; CI #46377020766 passed. PR #25 extends isolation to authentication and secret routes; CI #46377905200 passed. PR #26 adds the canonical table-owner map and cross-subsystem model-import enforcement; current-head CI pending | Extend API persistence isolation to auth, authorization, service identity, and secret routes; add explicit subsystem table ownership and transaction-boundary checks | Partially addressed / API persistence boundaries passed; table ownership pending |

## 3. Architecture constraints to preserve

These are non-negotiable while closing the findings:

1. **Platform orchestration is not harness orchestration.** Platform workers may process platform-targeted tasks only. Harness execution remains delegated to the isolated harness runtime.
2. **Phase 1 is not Phase 2.** Durable task/outbox primitives are in Phase 1; native Workflow definitions, graph execution, scheduling, and workflow recovery semantics remain Phase 2.
3. **Phase 1 is not Phase 5.** Runtime contracts and harness identity/delegation boundaries are in Phase 1; actual isolated harness provisioning and execution remain Phase 5.
4. Human, service, harness, worker, workflow, component, and node identities remain distinct. Authority must be explicitly delegated.
5. Self-hosted operation must not require a Zentronic-hosted identity, security, or orchestration service.

## 4. Remediation sequence

1. Extend lifecycle acceptance only where additional managed subsystems have explicit ownership; PR #19 now verifies real filesystem storage readiness and redacted shutdown diagnostics. Migration failure/retry coverage is in PR #18.
2. PR #20 closes the core service-principal tenant-binding gap (P1-A07/P1-A08): the caller cannot redirect task ownership with an organization header, and cross-organization credential rotation is denied. Audit remaining resource types and add tests only for operations exposed by the Phase 1 API.
3. Add externally verifiable audit checkpoints and export. PR #21 implements Ed25519-signed full-chain exports and offline verification; deployment scheduling, off-host durability, key custody, and retention remain operational acceptance requirements.
4. Complete remaining authentication/session, MFA, password recovery/throttling, service identity, authorization, and denied-audit-event acceptance matrices; retain isolated PostgreSQL identities for throttle tests.
4. Add key-rotation and artifact API/retention acceptance tests.
5. Complete real worker failure-injection coverage for lease expiry/crash, heartbeat loss, and bounded shutdown; preserve the platform/harness boundary.
6. Complete outbox concurrency and inbox rollback coverage; validate retention and stale fencing.
7. Expand architecture checks to subsystem ownership, DB/table ownership, and transaction boundaries; validate the new restore runbook against the actual scripts.
8. Fix every defect revealed by those tests.
9. Run the full CI suite on the final PR head.
10. Repeat the source/spec/test/documentation audit and update the acceptance register with exact evidence.

## 5. Completion rule

Phase 1 remains open until every applicable criterion in the governing plan and specifications has implementation evidence and repeatable validation evidence. A test may be marked complete only when it executes in CI rather than being skipped. A deferred capability must be explicitly out of scope in its governing specification. A green CI result alone is not Phase 1 acceptance.
