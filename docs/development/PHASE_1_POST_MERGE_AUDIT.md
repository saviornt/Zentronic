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
| P1-A02 | Backup/restore | CI performs PostgreSQL custom-format backup, restores into a separate database, and checks a restored marker | Operational restore runbook, recovery-point/recovery-time assumptions, and post-restore validation steps are not documented | Documentation |
| P1-A03 | Application lifecycle | FastAPI lifespan, DB connectivity check, registry cleanup, engine disposal; unit tests cover factory construction and registry graph basics | No lifespan integration tests for successful startup, mandatory dependency failure, partial initialization cleanup, readiness transition, or bounded shutdown | Missing acceptance tests |
| P1-A04 | Migrations and persistence | Alembic migration upgrade runs in CI | No explicit migration upgrade/recovery or data-persistence-across-process-restart acceptance scenario | Missing acceptance tests |
| P1-A05 | Human authentication/session | HTTP acceptance covers generic bad credentials, secure session cookie, CSRF-protected privileged MFA enrollment, logout, and one-time recovery-code use; separate session rotation unit/integration evidence exists | HTTP expiry, rotation, revocation, and end-to-end password reset delivery/consumption/expiry/replay/throttling are not comprehensively demonstrated | Missing acceptance tests |
| P1-A06 | MFA and abuse controls | TOTP replay rejection, encrypted factor persistence, single-use recovery codes, shared throttle state across service instances | HTTP-level lockout/recovery and throttle boundary/expiry behavior remain unverified | Missing acceptance tests |
| P1-A07 | Service identity | HTTP acceptance covers credential digest storage, token exchange, scoped token, task submission, rotation, and revocation | Explicit wrong-scope, inactive/revoked identity, cross-organization and resource-owner denial matrix is incomplete | Missing acceptance tests |
| P1-A08 | Authorization | PostgreSQL integration test covers role membership, organization separation, membership-role removal, and direct grant tenant scoping | API-level role/grant administration, explicit deny behavior, grant revocation, service-principal tenant boundary, and ownership matrix remain incomplete | Missing acceptance tests |
| P1-A09 | Audit | Audit service and security-sensitive call sites exist | No complete acceptance proof for required event coverage, committed persistence, redaction, and behavior when audit persistence fails | Missing acceptance tests |
| P1-A10 | Secret management | PostgreSQL acceptance covers secret CRUD, ciphertext-at-rest, tenant denial; key rotation helpers exist | Key rotation/recovery across old/new keyrings and audit event verification are not covered end to end | Missing acceptance tests |
| P1-A11 | Artifact storage | PostgreSQL acceptance covers streaming, versions, tenant denial, and soft deletion | HTTP response/authorization behavior and actual retention cleanup are not covered end to end | Missing acceptance tests |
| P1-A12 | Durable task worker | Worker implementation includes handler registration, delegated scopes, heartbeat, cancellation, lease handling, attempts, and bounded supervisor shutdown; queue integration covers submission/idempotency/cancel | No PostgreSQL integration acceptance for real handler execution, successful/failed attempts, retry, worker crash/lease expiry recovery, heartbeat loss, or graceful stop while active | Missing acceptance tests |
| P1-A13 | Harness boundary | Queue filters platform claim/recovery; test verifies harness task is not claimed or recovered; handler registration rejects harness target | Add worker-level regression proving the actual platform worker never invokes a handler for a harness-targeted task, including corrupted/legacy queue state | Missing acceptance test |
| P1-A14 | Transactional outbox | PostgreSQL tests cover retry, successful delivery, and per-consumer deduplication; implementation has lease tokens and retention helpers | Expired lease recovery, stale dispatcher fencing, rollback atomicity, terminal failure behavior, and delivered/failed/inbox retention are not covered | Missing acceptance tests |
| P1-A15 | Readiness and observability | Health/readiness routes, metrics hooks, optional OTLP tracing and structured logging exist | No comprehensive proof for dependency-backed readiness, metrics authentication, telemetry export, or sensitive-data redaction across logs/traces | Missing acceptance tests |
| P1-A16 | Architecture boundaries | Package boundaries and service contracts are documented; no `tests/architecture/` directory exists in current tree | Automated checks for forbidden subsystem imports, database/table ownership, transaction boundaries, and platform/harness execution separation are absent | Missing architecture tests |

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
4. Add real worker and outbox failure-injection tests, preserving the platform/harness boundary.
5. Add architecture tests and operational backup/restore runbook.
6. Fix every defect revealed by those tests.
7. Run the full CI suite on the final PR head.
8. Repeat the source/spec/test/documentation audit and update the acceptance register with exact evidence.

## 5. Completion rule

Phase 1 remains open until every applicable criterion in the governing plan and specifications has implementation evidence and repeatable validation evidence. A test may be marked complete only when it executes in CI rather than being skipped. A deferred capability must be explicitly out of scope in its governing specification. A green CI result alone is not Phase 1 acceptance.
