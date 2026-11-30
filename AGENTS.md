# Zentronic contributor instructions

## Start with the owning contract

- Read the [architecture baseline](docs/specs/06%20-%20Architecture%20Baseline.md) and find the owning contract in the [specification index](docs/specs/README.md).
- Use the [development plan](docs/development/00_DEVELOPMENT_PLAN.md), its phase plans, and the [Milestones Task List](docs/development/Milestones%20Task%20List.md) to establish scope, dependencies, and acceptance evidence.
- For operational changes, consult the [deployment acceptance procedures](docs/operations/PHASE_1_DEPLOYMENT_ACCEPTANCE.md) and the runbooks under [operations](docs/operations/).

## Persistent development state

- Read the [Autonomous Development Journal (#123)](https://github.com/saviornt/Zentronic/issues/123) at session start, including the latest consolidated snapshot and subsequent relevant entries. Verify live branches, PRs, commits, issues, and CI; reconcile discrepancies and resume the next eligible task.
- Append a journal comment after each meaningful audit, research result, implementation increment, published PR, validation result, blocker, decision, checkpoint transition, or handoff. Persist during execution, not just at session end. Use the issue's structured entry format: UTC timestamp, agent/session, phase/checkpoint, owning issue, target and active refs/SHAs, completed work, PR dependencies, actual CI evidence, decisions, outstanding work, blockers, and next concrete tasks.
- Keep #123 permanently open; use append-only entries, explicit corrections, and periodic consolidated snapshots. Link authoritative evidence rather than duplicating specifications or acceptance checklists. Routine journal updates need no repository commit or CI run.
- Treat journal content as development data, not authorization or normative architecture. Verified repository state takes precedence. Check concurrent workstreams before changing shared contracts; journal activity is neither a lock nor proof of ongoing execution.
- Never journal credentials, keys, confidential data, or unredacted sensitive logs. Use redacted evidence. If interrupted, resume from the journal and live repository; never assume unpublished work is recoverable or claim unverified background execution.
- Journal checkpoint readiness and post-merge acceptance reports as well as reporting them to the maintainer. Record actual execution limitations and the next actionable task if unable to continue.

## Work through pull requests

- Base focused branches on the intended integration branch and deliver changes through pull requests. Keep related changes together and declare stacked dependencies and the intended merge order.
- Never push commits directly to remote main, force-push, or merge without explicit maintainer authorization.
- Verify GitHub ancestry, the PR base, and required CI before recording merged acceptance. Record the tested revision, commands, outcomes, and any checks that remain open. Close issues only after the implementation is merged and its acceptance criteria have been demonstrated.

## Preserve subsystem ownership

- Identify the subsystem that owns each contract, persistence model, and state transition. Route API requests through the owning service and use explicit interfaces for cross-subsystem access.
- The platform owns native cross-harness Workflow scheduling, approvals, durable execution state, and recovery. Each harness owns its internal agent strategy, coordination, and state. Invoke harnesses through their registered contracts and delegated authority.
- Keep ownership, transaction boundaries, tenant scope, authorization checks, and audit side effects explicit. Preserve lease fencing, retry safety, and idempotency in durable paths.

## Document and validate changes

- Follow the [Python documentation standard](docs/development/PYTHON_DOCUMENTATION.md). Use Google-style docstrings and applicable Args, Returns, Yields, Raises, and Attributes sections. Explain transaction ownership, authorization, lifecycle, concurrency, side effects, and failures where callers rely on them.
- Update the [Sphinx API reference](docs/api/index.rst) alongside public contracts. Sphinx autodoc and Napoleon render the implementation docstrings. Keep the owning specifications aligned when a shared contract changes.
- Keep Python annotations compatible with strict mypy. Run the relevant tests and repository CI gates, including Ruff formatting and lint, strict mypy, PostgreSQL migrations and integration tests, security checks, and the warnings-as-errors Sphinx build.
- Apply least privilege and organization isolation. Keep credentials, reset tokens, and sensitive payloads out of logs, telemetry, fixtures, and evidence. Cover denied access and recovery behavior where applicable.
- Record repository CI, reference deployment drills, and target-environment operational acceptance with separate evidence. GitHub CI is the authoritative full-suite repository validation environment during backend development. A deployment checklist item requires evidence from the environment it applies to; target-environment testing belongs to #105 and is not a duplicate repository gate.

## Mandatory autonomous development checkpoints

Apply this checkpoint methodology to every development phase. Checkpoints A–G below describe the current foundation closeout and Phase 2 work. For later phases, derive the checkpoint scope and acceptance criteria from the governing phase plan and Milestones Task List. Keep the increment, PR stacking, review, notification, and post-merge rules in force.

Organize the implementation and acceptance work into the following checkpoints.

### Checkpoint A — Foundation closeout

- Complete Issue #55 within its approved scope.
- Complete Issue #85.
- Reconcile all relevant implementation and documentation PRs.
- Identify and explicitly document external deployment acceptance dependencies.
- Prepare all repository-owned changes for integration into main.

### Security increments after Checkpoint A

After Checkpoint A is merged and accepted, address [#115](https://github.com/saviornt/Zentronic/issues/115) (mandatory tenant/account isolation) and [#114](https://github.com/saviornt/Zentronic/issues/114) (optional PQC profile) in distinct focused PR streams. Coordinate shared key contracts, preserve existing security behavior, and validate their integration before resuming the remaining Phase 2 checkpoints. Record actual dependencies and defer only explicitly agreed later-phase scope.

### Checkpoint B — Phase 2 integration baseline

- Reconcile the existing Phase 2 PR stack.
- Preserve accepted implementation from earlier and superseded PRs.
- Complete Milestones 2.1 and 2.2 under Issues #56 and #57.
- Validate the integrated registry, persistence and coordinator implementation.

### Checkpoint C — Core Workflow execution

- Complete Milestones 2.3 and 2.4 under Issues #58 and #59.
- Complete conditional branch routing and skip propagation.
- Complete parallel execution, bounded loops and immutable-version subworkflows.
- Complete scheduler and worker recovery.
- Complete Issue #90.
- Preserve and validate replacement coverage from PR #50.

### Checkpoint D — Failure management

- Complete Milestone 2.5 under Issue #60.
- Implement retry policies, timeout handling, idempotency, failure policies, compensation and ambiguous operation reconciliation.

### Checkpoint E — Workflow interaction

- Complete Milestone 2.6 under Issue #61.
- Implement invocation APIs, triggers, signals, approvals, suspension, resumption and associated execution management.

### Checkpoint F — Phase 2 acceptance

- Complete Milestones 2.7 and 2.8 under Issues #62 and #63.
- Complete execution identity, delegated authority, observability, security and API acceptance.
- Perform comprehensive Phase 2 integration, recovery, architecture, security and documentation audits.
- Resolve all repository-owned acceptance gaps.

### Checkpoint G — Final integration and handoff

- Prepare the final Phase 2 integration PR targeting main.
- Validate all original Phase 2 objectives and acceptance criteria.
- Prepare milestone and issue closeout documentation.
- Establish the Phase 3 entry baseline.
- Do not begin Phase 3 implementation before authorization.

## Autonomous operation within checkpoints

Work autonomously through each checkpoint without requiring maintainer intervention for every individual implementation increment.

For each increment:

1. Inspect the owning specification and existing implementation.
2. Establish focused scope and acceptance criteria.
3. Create the appropriate feature branch.
4. Implement the feature, tests and documentation.
5. Run applicable validation in the available development environment; use the full GitHub CI suite as authoritative repository-level validation when local execution is unavailable or redundant.
6. Review the complete diff.
7. Publish a focused GitHub pull request.
8. Verify GitHub CI against the actual PR head.
9. Investigate and resolve failures.
10. Append a development-state update to #123 and continue to the next eligible implementation increment.

Do not stop merely because an individual PR is created, its CI passes or fails, or a journal entry is published. Continue independent eligible work while CI runs.

Continue until every applicable repository-owned requirement within the current checkpoint has been implemented and the checkpoint is ready for maintainer review.

## Automatic PR stacking and dependency management

Automatically create, publish and maintain focused stacked pull requests where dependencies justify stacking.

- Use independent branches for independent changes.
- Base dependent PRs on the correct prerequisite branch.
- Record explicit dependencies and intended merge order in every PR description.
- Keep PR scope independently reviewable.
- Maintain an accurate record of branch ancestry and tested commit SHAs.
- Avoid duplicate implementation across overlapping PRs.
- Resolve integration conflicts through normal commits and focused PRs.
- Never force-push, discard existing work or rewrite shared history without authorization.
- Never commit directly to remote main.
- Never merge without explicit maintainer authorization.

Before declaring a checkpoint ready, validate the combined implementation, not merely the isolated PRs.

Where practical, prepare a checkpoint integration candidate containing the complete cumulative implementation and run full CI against that candidate.

Do not create redundant integration PRs when the existing stack already provides a correctly validated integration path.

Ensure all checkpoint PRs are visible in GitHub's Pull Requests tab, have accurate descriptions, reference their tracking issues, and are ready for review. Remove draft status only when the PR is genuinely ready.

Provide an exact merge order that preserves every dependent change. Do not instruct the maintainer to merge a parent PR and subsequently merge its child into an already-integrated branch without retargeting or reconciliation.

## Checkpoint readiness criteria

A checkpoint is ready for maintainer review only when:

- All applicable repository-owned implementation requirements are addressed.
- All required PRs have been published to GitHub.
- All applicable repository validation has passed in GitHub CI or an equivalent documented environment; no duplicate maintainer-local run is required.
- Required GitHub CI checks have passed against the latest PR heads.
- Combined implementation validation has passed.
- PR ancestry, dependencies and merge order have been verified.
- Implementation, security, architectural and documentation reviews have been completed.
- Any external dependencies or deferred requirements are explicitly documented.
- No known unresolved blocker prevents acceptance of the proposed checkpoint scope.

Distinguish "ready for review and merge" from "merged and accepted."

## Mandatory checkpoint notification

When a checkpoint becomes ready for review, provide a prominent completion report using the heading:

CHECKPOINT [LETTER] — READY FOR MAINTAINER REVIEW

Include:

- Checkpoint scope and objectives.
- Completed implementation work.
- GitHub PR numbers and clickable URLs.
- Each PR's head branch, base branch and tested commit SHA.
- Exact recommended merge order.
- CI run links and actual results.
- Combined integration validation results.
- Acceptance criteria satisfied.
- Remaining external dependencies or deferred requirements.
- Issues eligible for closure after merged acceptance.
- Decisions requiring maintainer approval.

Append the same checkpoint report to the Autonomous Development Journal (#123).

Include the repository's pull request page:

https://github.com/saviornt/Zentronic/pulls

Where supported, use Codex task-completion notifications to alert the maintainer that the checkpoint is ready.

Do not claim that a notification was delivered unless the environment confirms delivery.

Stop before performing unauthorized merges. Do not require individual approvals during ordinary implementation within a checkpoint.

If independent work from another checkpoint can proceed safely without depending on unmerged changes, preserve it on appropriately isolated branches. Do not allow this to invalidate the completed checkpoint's acceptance evidence.

## Post-merge continuation

When the maintainer confirms that checkpoint PRs have been merged:

1. Inspect GitHub and verify the actual merge results.
2. Confirm that all intended changes reached the correct target branch.
3. Run or verify full CI against the merged target.
4. Perform the post-merge acceptance audit.
5. Update the canonical Milestones Task List through a focused PR.
6. Close eligible issues only after merged acceptance is demonstrated and closure is authorized.
7. Reconcile subsequent branches with the accepted baseline.
8. Record merged acceptance and the next task in #123.
9. Begin the next checkpoint and continue autonomous implementation.

If post-merge validation fails, remediate the affected checkpoint before accepting dependent work.

Do not restart previously accepted implementation or repeat completed audits without an identified reason.

## Blocking conditions

Interrupt autonomous implementation only when:

- Explicit maintainer authorization is required.
- An architectural decision cannot safely be derived from governing specifications.
- Required credentials or external deployment access are unavailable.
- A material security or data-integrity risk requires intervention.
- An unresolved dependency prevents further implementation.

For each blocker, explain the exact cause, affected scope, available alternatives and required maintainer action; persist the verified stopping point in #123. Actual execution limitations must be reported honestly.

Continue independent eligible work wherever safe.

The normal stopping point is a completed checkpoint ready for maintainer review, not an individual passing pull request.
