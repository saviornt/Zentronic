# Phase 1 Post-Merge Acceptance Audit

**Baseline branch:** `main`  
**Baseline commit:** `d0b3d21520e914836d4a17ba6865150f512d0914`  
**Audit date:** 2026-11-29  
**Current-main CI:** [Run #46344163879](https://github.com/saviornt/Zentronic/actions/runs/46344163879) — passed  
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
| P1-A03 | Application lifecycle | FastAPI lifespan, DB connectivity check, registry cleanup, engine disposal; unit tests cover factory construction and registry graph basics | No lifespan integration tests for successful startup, mandatory dependency failure, partial initialization cleanup, readiness transition, or bounded shutdown | Missing acceptance tests |
| P1-A04 | Migrations and persistence | Alembic migration upgrade runs in CI | No explicit migration upgrade/recovery or data-persistence-across-process-restart acceptance scenario | Missing acceptance tests |
| P1-A05 | Human authentication/session | Existing HTTP acceptance covers login, cookie flags, CSRF, privileged MFA, logout, and recovery codes; new `test_password_reset_api_acceptance.py` exercises encrypted outbox delivery through the SMTP transport, one-time token consumption, old-session revocation, password replacement, replay rejection, and generic unknown-account response | New reset test is pending current-head CI; HTTP session expiry/rotation/revocation and reset abuse-throttle boundary/expiry remain open | Partially addressed / CI pending |
| P1-A06 | MFA and abuse controls | TOTP replay rejection, encrypted factor persistence, single-use recovery codes, shared throttle state across service instances | HTTP-level lockout/recovery and throttle boundary/expiry behavior remain unverified | Missing acceptance tests |
| P1-A07 | Service identity | HTTP acceptance covers credential digest storage, token exchange, scoped token, task submission, rotation, and revocation | Explicit wrong-scope, inactive/revoked identity, cross-organization and resource-owner denial matrix is incomplete | Missing acceptance tests |
| P1-A08 | Authorization | PostgreSQL integration test covers role membership, organization separation, membership-role removal, and direct grant tenant scoping | API-level role/grant administration, explicit deny behavior, grant revocation, service-principal tenant boundary, and ownership matrix remain incomplete | Missing acceptance tests |
| P1-A09 | Audit | Audit service and security-sensitive call sites exist | No complete acceptance proof for required event coverage, committed persistence, redaction, and behavior when audit persistence fails | Missing acceptance tests |
| P1-A10 | Secret management | PostgreSQL acceptance covers secret CRUD, ciphertext-at-rest, tenant denial; key rotation helpers exist | Key rotation/recovery across old/new keyrings and audit event verification are not covered end to end | Missing acceptance tests |
| P1-A11 | Artifact storage | PostgreSQL acceptance covers streaming, versions, tenant denial, and soft deletion | HTTP response/authorization behavior and actual retention cleanup are not covered end to end | Missing acceptance tests |
| P1-A12 | Durable task worker | New `test_worker_acceptance.py` exercises real PostgreSQL-backed handler execution, successful attempt persistence, handler failure/retry state, and leaves unrelated task types unclaimed; worker claims are now restricted to its registered task types | New tests pending current-head CI; crash/lease expiry recovery, heartbeat loss, and graceful stop while active remain open | Partially addressed / CI pending |
| P1-A13 | Harness boundary | Existing queue integration proves platform claim/recovery excludes harness work; new AST architecture checks ensure the platform worker does not import harness runtime code and task/handler contracts remain platform-only | Worker-level legacy/corrupt queue-state failure injection remains open; actual isolated harness execution is Phase 5 | Partially addressed |
| P1-A14 | Transactional outbox | New `test_outbox_failure_acceptance.py` covers transaction rollback, expired-lease reclaim, stale dispatcher fencing, terminal failure, and delivered/failed/inbox retention; prior tests cover retry, delivery, and deduplication | New failure-injection tests pending current-head CI; add explicit concurrent-dispatch and inbox-handler rollback coverage if not otherwise established by final audit | Partially addressed / CI pending |
| P1-A15 | Readiness and observability | Health/readiness routes, metrics hooks, optional OTLP tracing and structured logging exist | No comprehensive proof for dependency-backed readiness, metrics authentication, telemetry export, or sensitive-data redaction across logs/traces | Missing acceptance tests |
| P1-A16 | Architecture boundaries | New `tests/architecture/test_platform_harness_boundary.py` adds AST checks for platform-only worker imports, queue claim/recovery filters, handler registration, and task persistence constraints | Expand automated checks to subsystem import ownership, DB/table ownership, and transaction boundaries; new checks pending CI | Partially addressed / CI pending |

## 3. Architecture constraints to preserve

These are non-negotiable while closing the findings:

1. **Platform orchestration is not harness orchestration.** Platform workers may process platform-targeted tasks only. Harness execution remains delegated to the isolated harness runtime.
2. **Phase 1 is not Phase 2.** Durable task/outbox primitives are in Phase 1; native Workflow definitions, graph execution, scheduling, and workflow recovery semantics remain Phase 2.
3. **Phase 1 is not Phase 5.** Runtime contracts and harness identity/delegation boundaries are in Phase 1; actual isolated harness provisioning and execution remain Phase 5.
4. Human, service, harness, worker, workflow, component, and node identities remain distinct. Authority must be explicitly delegated.
5. Self-hosted operation must not require a Zentronic-hosted identity, security, or orchestration service.

## 4. Remediation sequence

1. Add lifespan and migration/persistence integration tests.
2. Complete authentication, MFA, password recovery, service identity, authorization, and audit acceptance matrices.
3. Add key-rotation and artifact API/retention acceptance tests.
4. Complete real worker failure-injection coverage for lease expiry/crash, heartbeat loss, and bounded shutdown; preserve the platform/harness boundary.
5. Complete outbox concurrency and inbox rollback coverage; validate retention and stale fencing.
6. Expand architecture checks to subsystem ownership, DB/table ownership, and transaction boundaries; validate the new restore runbook against the actual scripts.
7. Fix every defect revealed by those tests.
8. Run the full CI suite on the final PR head.
9. Repeat the source/spec/test/documentation audit and update the acceptance register with exact evidence.

## 5. Completion rule

Phase 1 remains open until every applicable criterion in the governing plan and specifications has implementation evidence and repeatable validation evidence. A test may be marked complete only when it executes in CI rather than being skipped. A deferred capability must be explicitly out of scope in its governing specification. A green CI result alone is not Phase 1 acceptance.
