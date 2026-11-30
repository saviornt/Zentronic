# Phase 1 Merge and Acceptance Record

**Status:** The historical Phase 1 PR stack is merged into `main`. Final acceptance remediation PRs #34 and #35 have passing push and PR-event CI but remain open; the consolidated audit documentation is also pending merge.  
**Current baseline:** `main` commit `613ba34a0a0c0ea04abe89db9be872fda0be18b6`; CI [#1261](https://github.com/saviornt/Zentronic/actions/runs/46464092123) passed.  
**Scope:** Phase 1 only. This document records evidence and does not authorize merging any pull request.

## Current acceptance state

- PR #34 adds the missing JWT negative-validation and key-rotation acceptance tests; push CI #1263 and PR-event CI #1264 passed.
- PR #35 fixes rollback of partially initialized subsystems; push CI #1268 and PR-event CI #1269 passed.
- Neither remediation is in `main` until merged. A fresh full CI run on the resulting main commit remains mandatory.
- Production-specific checks remain in `docs/operations/PHASE_1_DEPLOYMENT_ACCEPTANCE.md` and are not inferred from CI.

## Acceptance reconciliation

The Platform Foundation Implementation Specification requires a clean installation to start, validate configuration, connect to PostgreSQL, apply migrations, initialize subsystems, authenticate a local user, enforce authorization, write audit events, persist data across restarts, store artifacts and secrets, execute durable tasks, dispatch outbox events, report health, and shut down without unmanaged resources. Its resolved security baseline additionally requires local authentication, opaque sessions, TOTP/recovery controls, shared throttling, persisted RBAC/ABAC, scoped service credentials, and security audit coverage.

The current PR stack implements and validates those requirements. PR #29 supplies the provider-neutral infrastructure contracts; PR #30 supplies the local key-management and historical-key recovery evidence:

| Acceptance area | PR evidence | Latest successful CI |
|---|---|---|
| Reproducible package, toolchain, CI and security scans | #9 | [#46361812965](https://github.com/saviornt/Zentronic/actions/runs/46361812965) |
| Identity, secrets, recovery and authentication | #10, #24, #25 | [#46380947707](https://github.com/saviornt/Zentronic/actions/runs/46380947707) |
| Append-only audit history and signed offline export | #11, #21 | [#46374390670](https://github.com/saviornt/Zentronic/actions/runs/46374390670) |
| Artifact upload, versioning, tenant boundaries and storage cleanup | #12 | [#46365918560](https://github.com/saviornt/Zentronic/actions/runs/46365918560) |
| Authorization and service-principal tenant/resource boundaries | #13, #20, #24 | [#46380926722](https://github.com/saviornt/Zentronic/actions/runs/46380926722) |
| Durable task execution, worker recovery and platform/harness queue isolation | #14, #22 | [#46379746040](https://github.com/saviornt/Zentronic/actions/runs/46379746040) |
| Authenticated metrics and OTLP lifecycle/export behavior | #15, #16 | [#46368167138](https://github.com/saviornt/Zentronic/actions/runs/46368167138) |
| Secret recovery evidence and migration rollback/retry | #17, #18 | [#46369032529](https://github.com/saviornt/Zentronic/actions/runs/46369032529) |
| Real subsystem health and bounded shutdown observability | #19 | [#46372719374](https://github.com/saviornt/Zentronic/actions/runs/46372719374) |
| API-to-subsystem service boundaries and typed projections | #23, #24, #25 | [#46380947707](https://github.com/saviornt/Zentronic/actions/runs/46380947707) |
| Database table ownership and cross-subsystem dependency enforcement | #26 | [#46381047040](https://github.com/saviornt/Zentronic/actions/runs/46381047040) |
| Cross-worker MFA replay, recovery-code and shared-throttle state | #27 | [#46381466578](https://github.com/saviornt/Zentronic/actions/runs/46381466578) |
| Replaceable storage, encryption, and task adapter contracts | #29 | [#46383150938](https://github.com/saviornt/Zentronic/actions/runs/46383150938) |
| Local secrets key management and PostgreSQL-backed historical-key recovery | #30 | [#46383995124](https://github.com/saviornt/Zentronic/actions/runs/46383995124) |
| Final acceptance reconciliation, merge order, and deployment checklist | #28 | [#46385396811](https://github.com/saviornt/Zentronic/actions/runs/46385396811) |

Historical validation: the code PR heads #9–#27 and #29–#30 and final reconciliation PR #28 each recorded successful CI runs in their PR history. Those results establish the recorded PR-head validation at the time; they do not replace a fresh run against the current merged `main` commit. The configured workflow includes Python 3.14, PostgreSQL integration, Ruff formatting and lint, strict typing, migration upgrade and rollback/retry, PostgreSQL backup/restore, tests, Bandit, dependency audit, secret detection, dependency review, and Trivy repository security analysis.

## Historical merge sequence (completed)

The stack was intentionally layered and has now been merged. The historical order was:

#9 → #10 → #11 → #12 → #13 → #14 → #15 → #16 → #17 → #18 → #19 → #20 → #21 → #22 → #23 → #24 → #25 → #26 → #27 → #29 → #30 → #28

Historical stack merge order: PRs #9–#27, followed by #29, #30, and finally #28. That sequence is complete. The remaining gates are the open remediation PRs #34/#35, the consolidated documentation PR, and fresh current-main CI. Do not bypass required checks. This document records the historical sequence and current acceptance state; it does not authorize any additional merge.

## Remaining deployment acceptance

The following items require a real deployment environment and are tracked separately from the Phase 1 implementation merge gate. They must be completed for each production environment before production use:

- Define environment-specific RPO/RTO, backup retention, access controls, and periodic full-environment restore drills.
- Prove signing-key custody/rotation, off-host audit export durability/immutability, retention/legal holds, and scheduled offline verification.
- Perform encryption-key and MFA-secret backup/restore drills with measured recovery time.
- Configure and verify the production SMTP/password-reset delivery adapter and selected outbox transport/broker.
- Align reverse-proxy request-body limits with application artifact upload/version limits and verify ingress-level rejection leaves no orphaned objects.
- Configure worker supervisor restart policy, production concurrency, lease/heartbeat tuning, and verify recovery under the deployment topology.
- Configure the OTLP collector endpoint, retry behavior, metrics scrape authentication, dashboards and alerts; verify end-to-end telemetry delivery.
- Verify production readiness and shutdown behavior with the actual enabled/optional subsystem set.

These are deployment-owned activities; CI does not prove an external provider, proxy, collector, broker, backup destination, or production supervisor is configured correctly. Existing automated backup/restore, signed-export, key-recovery, worker-recovery and telemetry tests provide the implementation baseline for those drills.

## Completion decision

The historical Phase 1 implementation stack and PR #33 reconciliation are merged into `main`. Phase 1 is not complete until PRs #34 and #35 plus the consolidated audit documentation are merged, full CI passes on the resulting main commit, and the final audit confirms the original criteria. The Phase 2 planning documents are present, but Phase 2 implementation must not begin until this acceptance gate is satisfied.
