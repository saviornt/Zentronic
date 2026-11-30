# Zentronic contributor instructions

## Start with the owning contract

- Read the [architecture baseline](docs/specs/06%20-%20Architecture%20Baseline.md) and find the owning contract in the [specification index](docs/specs/README.md).
- Use the [development plan](docs/development/00_DEVELOPMENT_PLAN.md), its phase plans, and the [Milestones Task List](docs/development/Milestones%20Task%20List.md) to establish scope, dependencies, and acceptance evidence.
- For operational changes, consult the [deployment acceptance procedures](docs/operations/PHASE_1_DEPLOYMENT_ACCEPTANCE.md) and the runbooks under [operations](docs/operations/).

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
- Record repository CI, reference deployment drills, and target-environment operational acceptance with separate evidence. A deployment checklist item requires evidence from the environment it applies to.
