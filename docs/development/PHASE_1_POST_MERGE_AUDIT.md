# Phase 1 Post-Merge Acceptance Audit

**Baseline branch:** `main`  
**Baseline commit:** `d0b3d21520e914836d4a17ba6865150f512d0914`  
**Audit date:** 2026-11-29  
**Current-main CI:** [Run #46344163879](https://github.com/saviornt/Zentronic/actions/runs/46344163879) — passed  
**Remediation-head CI:** [Run #46351671047](https://github.com/saviornt/Zentronic/actions/runs/46351429024) — passed (55 tests)  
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
| P1-A03 | Application lifecycle | New lifespan acceptance covers ready/not-ready database transitions, mandatory database startup failure, telemetry/engine cleanup, and subsystem initialization failure; registry test covers rollback of initialized/started modules | Additional lifecycle scenarios for shutdown errors and real registered subsystem health remain open | Partially addressed / tests passed in CI #46350677492 |
| P1-A04 | Migrations and persistence | Alembic migration upgrade runs in CI | No explicit migration upgrade/recovery or data-persistence-across-process-restart acceptance scenario | Missing acceptance tests |
| P1-A05 | Human authentication/session | HTTP acceptance covers login, cookie flags, CSRF, privileged MFA, logout, recovery codes, encrypted password-reset delivery, one-time reset, session revocation, password replacement, replay rejection, generic unknown-account response, idle-session expiry, reset-token expiry, and reset-request throttle boundary; new session acceptance exercises revoke-others, safe audit metadata, rotation, absolute-expiry preservation and expiry enforcement; latest PR-head CI is pending | Reset-completion throttle boundary and throttle-window expiry remain open; latest session test has not yet completed CI | Partially addressed / new acceptance pending |
| P1-A06 | MFA and abuse controls | TOTP replay rejection, encrypted factor persistence, single-use recovery codes, shared throttle state across service instances | HTTP-level lockout/recovery and throttle boundary/expiry behavior remain unverified | Missing acceptance tests |
| P1-A07 | Service identity | HTTP acceptance covers digest storage, token exchange, task submission, rotation, revocation, and now rejects a service token with an insufficient `artifact:read` scope when it attempts `task:submit`; CI run #46351671047 passed | Inactive/revoked identity, cross-organization, and resource-owner denial matrix still needs explicit coverage | Partially addressed / tests passed |
| P1-A08 | Authorization | PostgreSQL integration test covers role membership, organization separation, membership-role removal, and direct grant tenant scoping; the test now explicitly manages rollback and denial assertions | API-level role/grant administration, explicit deny behavior, grant revocation, service-principal tenant boundary, and ownership matrix remain incomplete; CI has continued to report a SQLAlchemy unreturned-connection warning from this test despite cleanup changes | Missing acceptance tests / test-hygiene warning under investigation |
| P1-A09 | Audit | PostgreSQL acceptance verifies committed persistence and rollback atomicity; writer now rejects free-form detail and permits only the currently approved numeric `rotated_records=N` and `revoked_sessions=N` metadata; password-reset requests/completions record success, denial, and failure outcomes; unit tests cover rejection of password/token/email/free-form detail; current PR-head CI is pending | Complete security-event coverage for authorization denials, MFA enrollment/disablement, service credential failures, and resource lifecycle; audit persistence-failure behavior, tamper resistance, retention, and export remain open | Partially addressed / new acceptance pending |
| P1-A10 | Secret management | PostgreSQL acceptance covers CRUD, ciphertext-at-rest, and tenant denial; new test rotates a persisted secret from v1 to v2, verifies decryption under the new keyring, and checks the key-rotation audit event; CI run #46350195383 passed | Recovery when a required old key is missing and operational key backup/restore drills remain open | Partially addressed / tests passed |
| P1-A11 | Artifact storage | PostgreSQL acceptance covers streaming, versions, tenant denial, soft deletion, and permanent cleanup; new HTTP acceptance covers upload/download, versioning, CSRF-protected mutations, cross-tenant denial, and no-store response; CI run #46351671047 passed | Multipart/large-stream limits and broader artifact ownership/resource-policy matrix remain open | Partially addressed / tests passed |
| P1-A12 | Durable task worker | `test_worker_acceptance.py` exercises PostgreSQL-backed handler execution, success/failure attempt persistence, retry state, registered-task-type claim isolation, bounded shutdown, and expired-lease recovery; CI run #46350677492 passed | Heartbeat-loss fencing and abrupt process-kill recovery remain open | Partially addressed / tests passed |
| P1-A13 | Harness boundary | Queue integration proves platform claim/recovery excludes harness work; AST architecture checks enforce platform-only worker imports, queue filters, handler registrations, and task model constraints; CI run #46350195383 passed | Worker-level legacy/corrupt queue-state failure injection remains open; actual isolated harness execution is Phase 5 | Partially addressed / tests passed |
| P1-A14 | Transactional outbox | `test_outbox_failure_acceptance.py` covers rollback, expired-lease reclaim, stale dispatcher fencing, terminal failure, and delivered/failed/inbox retention; existing tests cover retry, delivery, and deduplication; CI run #46350195383 passed | Concurrent-dispatch and inbox-handler rollback coverage remain under review | Partially addressed / tests passed |
| P1-A15 | Readiness and observability | New lifecycle acceptance verifies database-backed readiness transitions; metrics tests verify bearer authentication, denial, and no-store response; CI run #46351671047 passed | OTLP export behavior, metrics scrape integration, and sensitive-data redaction across logs/traces still need explicit end-to-end tests | Partially addressed / tests passed |
| P1-A16 | Architecture boundaries | `tests/architecture/test_platform_harness_boundary.py` enforces platform/harness execution constraints with AST checks; CI run #46350195383 passed | Expand checks to core/infrastructure imports, API-private repository access, subsystem table ownership, and transaction boundaries | Partially addressed / tests passed |

## 3. Architecture constraints to preserve

These are non-negotiable while closing the findings:

1. **Platform orchestration is not harness orchestration.** Platform workers may process platform-targeted tasks only. Harness execution remains delegated to the isolated harness runtime.
2. **Phase 1 is not Phase 2.** Durable task/outbox primitives are in Phase 1; native Workflow definitions, graph execution, scheduling, and workflow recovery semantics remain Phase 2.
3. **Phase 1 is not Phase 5.** Runtime contracts and harness identity/delegation boundaries are in Phase 1; actual isolated harness provisioning and execution remain Phase 5.
4. Human, service, harness, worker, workflow, component, and node identities remain distinct. Authority must be explicitly delegated.
5. Self-hosted operation must not require a Zentronic-hosted identity, security, or orchestration service.

## 4. Remediation sequence

1. Add lifespan and migration/persistence integration tests.
2. Complete authentication/session, MFA, password recovery/throttling, service identity, authorization, and audit acceptance matrices; retain isolated PostgreSQL identities for throttle tests.
3. Add key-rotation and artifact API/retention acceptance tests.
4. Complete real worker failure-injection coverage for lease expiry/crash, heartbeat loss, and bounded shutdown; preserve the platform/harness boundary.
5. Complete outbox concurrency and inbox rollback coverage; validate retention and stale fencing.
6. Expand architecture checks to subsystem ownership, DB/table ownership, and transaction boundaries; validate the new restore runbook against the actual scripts.
7. Fix every defect revealed by those tests.
8. Run the full CI suite on the final PR head.
9. Repeat the source/spec/test/documentation audit and update the acceptance register with exact evidence.

## 5. Completion rule

Phase 1 remains open until every applicable criterion in the governing plan and specifications has implementation evidence and repeatable validation evidence. A test may be marked complete only when it executes in CI rather than being skipped. A deferred capability must be explicitly out of scope in its governing specification. A green CI result alone is not Phase 1 acceptance.
