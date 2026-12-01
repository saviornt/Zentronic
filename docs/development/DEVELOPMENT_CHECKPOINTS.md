# Zentronic development checkpoints

**Status:** Current approved execution sequence; not an acceptance register.
**Governance:** [AGENTS.md](../../AGENTS.md)
**Roadmap:** [Milestones Task List](Milestones%20Task%20List.md)
**Execution state:** [Autonomous Development Journal (#123)](https://github.com/saviornt/Zentronic/issues/123)

This document defines checkpoint scope and dependency order for the foundation closeout,
security increments, and Phase 2. Apply the permanent checkpoint methodology in
AGENTS.md. The phase plans and specifications remain authoritative for technical
requirements. Verify actual progress in the roadmap, journal, and live repository;
a checkpoint's presence here does not establish completion.

## Checkpoint A — Foundation closeout

- Complete Issue #55 within its approved scope.
- Complete Issue #85.
- Reconcile all relevant implementation and documentation PRs.
- Identify and explicitly document external deployment acceptance dependencies.
- Prepare all repository-owned changes for integration into main.

## Security increments after Checkpoint A

After Checkpoint A is merged and accepted, address [#115](https://github.com/saviornt/Zentronic/issues/115) (mandatory tenant/account isolation) and [#114](https://github.com/saviornt/Zentronic/issues/114) (optional PQC profile) in distinct focused PR streams, with tenant isolation preceding dependent PQC implementation. Independent research and design may proceed where safe. Coordinate shared key contracts, preserve existing security behavior, and validate their integration before resuming the remaining Phase 2 checkpoints. Record actual dependencies and defer only explicitly agreed later-phase scope.

Before security acceptance, reconcile the foundational security contracts and
[verification register](SECURITY_VERIFICATION.md) with the active integration
candidate. Ratification is distinct from implementation acceptance; resolve
applicable security gates before Checkpoint B.

## Checkpoint B — Phase 2 integration baseline

- Reconcile the existing Phase 2 PR stack.
- Preserve accepted implementation from earlier and superseded PRs.
- Complete Milestones 2.1 and 2.2 under Issues #56 and #57.
- Validate the integrated registry, persistence and coordinator implementation.

## Checkpoint C — Core Workflow execution

- Complete Milestones 2.3 and 2.4 under Issues #58 and #59.
- Complete conditional branch routing and skip propagation.
- Complete parallel execution, bounded loops and immutable-version subworkflows.
- Complete scheduler and worker recovery.
- Complete Issue #90.
- Preserve and validate replacement coverage from PR #50.

## Checkpoint D — Failure management

- Complete Milestone 2.5 under Issue #60.
- Implement retry policies, timeout handling, idempotency, failure policies, compensation and ambiguous operation reconciliation.

## Checkpoint E — Workflow interaction

- Complete Milestone 2.6 under Issue #61.
- Implement invocation APIs, triggers, signals, approvals, suspension, resumption and associated execution management.

## Checkpoint F — Phase 2 acceptance

- Complete Milestones 2.7 and 2.8 under Issues #62 and #63.
- Complete execution identity, delegated authority, observability, security and API acceptance.
- Perform comprehensive Phase 2 integration, recovery, architecture, security and documentation audits.
- Resolve all repository-owned acceptance gaps.

## Checkpoint G — Final integration and handoff

- Prepare the final Phase 2 integration PR targeting main.
- Validate all original Phase 2 objectives and acceptance criteria.
- Prepare milestone and issue closeout documentation.
- Establish the Phase 3 entry baseline.
- Do not begin Phase 3 implementation before authorization.

## Future phases

Derive future checkpoint scope and acceptance criteria from the governing phase
plan and Milestones Task List. Revise this document through reviewed PRs when
checkpoint scope or sequencing changes. Do not mark progress here or duplicate
the roadmap checklist. Preserve the historical rationale in Git history and
record execution transitions in the journal.

## Security gates between A and B

S1: reconcile all specifications and research, threat model, traceability, external references and exact-head CI; maintainer approval and merge required. S2: audit #172 against approved contracts, remediate current #114/#115 requirements, verify adversarial and combined CI, then obtain merge authorization and post-merge acceptance. Future plugin research is not a prerequisite for current isolation acceptance.
