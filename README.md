# Zentronic

**An AI Harness Platform**

Zentronic is a specification-driven project for an extensible platform that enables users to discover, install, configure, manage, and execute specialized AI systems.

The platform is designed around independently deployable components—including harnesses, agents, MCP servers, skills, workflows, connectors, models, evaluators, and data packages—coordinated through shared platform services and governed execution environments.

> **Project status:** Phase 1 platform foundation repository implementation has been accepted; further foundation closeout and Phase 2 development are underway. The repository contains a runnable Python backend, migrations, and automated tests. This is not production deployment approval or evidence that all specified capabilities are implemented or released. See the [Milestones Task List](docs/development/Milestones%20Task%20List.md) for verified acceptance status.

## Vision

Zentronic aims to provide an operating platform for AI-powered systems rather than a single AI application. It is intended to let users assemble specialized systems from reusable components while retaining control over execution, data, permissions, and deployment.

The architecture is intended to support:

- **Self-hosted deployments** that operate on user-controlled infrastructure without a mandatory vendor-hosted dependency.
- **Managed cloud deployments** with hosted platform infrastructure and execution.
- **Hybrid deployments** that combine local resources and hosted services.
- **Independent components** that can be packaged, versioned, distributed, installed, updated, and removed independently.
- **Shared services and data** that authorized components can use through explicit platform interfaces.
- **Single-node operation initially**, with architectural provisions for distributed execution as the platform evolves.

## What makes Zentronic different

Zentronic is intended to be the **platform that manages an ecosystem of AI harnesses**, rather than another individual harness, coding-agent workspace, or single-purpose AI application.

A harness is a specialized operational system: it configures and coordinates the agents, models, tools, workflows, data, and integrations needed for its particular job. Zentronic sits above those systems. It provides the shared management, distribution, execution, security, and governance capabilities that let users install and operate multiple independent harnesses together.

This creates two complementary levels of orchestration:

- **Harness-level orchestration:** A harness owns its internal agent strategy. It may define or bundle agents, instantiate and delegate work to them, manage their context and memory, select authorized models and tools, evaluate results, and handle agent-level retries and coordination.
- **Platform-level orchestration:** Zentronic coordinates work across independently managed harnesses and platform components. Its native Workflow System owns cross-harness workflow definitions, triggers, scheduling, approvals, durable execution state, and recovery. It invokes a harness through an explicit contract rather than taking over the harness's internal agent graph.

Zentronic also provides the platform capabilities around that boundary: a universal component system, harness management and runtime supervision, shared model and data services, identity and authorization, resource governance, observability, and extensible APIs. Harnesses remain independently operable within their granted permissions and declared platform dependencies.

The intended differentiation is therefore **ecosystem-level management and cross-harness coordination with a clear delegation boundary**. Individual products may offer some overlapping capabilities; Zentronic does not depend on claiming that any one capability is unique. Its scope is to provide a common platform in which different harnesses and specialized systems can coexist and work together.

### Where Zentronic sits in the ecosystem

The following projects illustrate adjacent layers of the ecosystem. This is a positioning comparison based on their published descriptions, not a claim of feature-by-feature superiority or an assertion that their capabilities cannot overlap.

| Project | Published focus | How it relates to Zentronic's intended scope |
|---|---|---|
| [T3 Code](https://t3code.org/) | A local-first control plane and workspace for operating multiple coding agents, their threads, worktrees, and reviews. | A focused coding-agent operations experience. Zentronic's intended scope extends to managing multiple kinds of independently packaged harnesses and coordinating workflows across them. |
| [Orca Agent Engine](https://www.runorca.ai/agent-engine) | An open runtime for defining, running, and governing managed agents across supported harnesses, models, and sandboxes. | A substantial adjacent runtime and governance system. Zentronic's intended platform scope additionally covers the broader component ecosystem, harness management, shared platform services, and cross-harness workflow coordination. |
| [Herdr](https://github.com/herdrdev/herdr) | A persistent runtime and workspace for coding-agent sessions, including background terminals and multi-machine operation. | A specialized coding-agent execution and session-management environment. Zentronic is intended to provide a broader platform in which such specialized systems could be integrated where their interfaces and packaging permit. |

These projects are not interchangeable, and their capabilities evolve. Zentronic's differentiation should be evaluated against its **intended platform boundary and ecosystem scope**, not by suggesting that adjacent products lack orchestration, runtime, governance, or management features. Compatibility with any particular project is not implied until its interfaces and integration requirements have been validated.

## Architectural overview

The architecture separates platform responsibilities into cooperating logical areas:

| Area | Responsibility |
|---|---|
| Management and marketplace | User-facing platform management, component discovery and distribution, model discovery, and publisher workflows |
| Control plane | Component registration and lifecycle, configuration, identity, authorization, scheduling, resource management, and platform coordination |
| Runtime and execution | Isolated execution and supervision of harnesses and other executable components |
| Shared services | Reusable model, MCP, workflow, event, data-access, identity, and observability capabilities |
| Data plane | Persistent storage, artifact and dataset management, metadata, versioning, provenance, and controlled access |
| Security and governance | Identity, authentication, authorization, secrets, isolation, trust, and audit enforcement |
| Observability and metering | Operational visibility and usage measurement across platform operations |

These are logical boundaries, not a requirement to deploy every area as a separate service. The current architectural baseline proposes a modular-monolith foundation, with separate execution environments where isolation or workload requirements call for them.

## Core capabilities described by the specifications

- **Universal Component System:** Common packaging, identity, manifests, compatibility, dependencies, capabilities, permissions, installation, and lifecycle contracts.
- **Harness Runtime:** Provisioning, isolation, resource allocation, supervision, health, persistence, and recovery for harness instances.
- **Workflow orchestration:** Durable workflows that coordinate components, models, tools, connectors, events, schedules, and human approvals.
- **Model management:** Model registration, metadata, artifact references, provider adapters, Bring Your Own Model (BYOM), deployment, profiles, and inference access.
- **Shared Data Plane:** Governed storage and access for artifacts, datasets, model files, component data, and generated resources.
- **Security:** Platform-wide identity, authentication, deterministic authorization, permissions, secrets, runtime isolation, artifact trust, and audit.
- **Backend APIs:** Defined boundaries for frontend-to-backend communication, domain APIs, internal subsystem communication, events, and external integrations.

These are capabilities specified for the platform, not a feature-completion statement.

## Documentation

The repository's current source of truth is its specification set:

- **[Specification index](docs/specs/README.md)** — document catalog, reading order, and authority guidance.
- **[Platform Architecture Specification](docs/specs/00%20-%20Platform%20Architecture%20Specification.md)** — product vision and high-level platform architecture.
- **[Platform Architecture Baseline](docs/specs/06%20-%20Architecture%20Baseline.md)** — reconciled cross-platform architectural contracts and document precedence.
- **[Technical Architecture Decision Register](docs/specs/07%20-%20Technical%20Architecture%20Decision%20Register.md)** — proposed technical choices, status, priorities, and validation requirements.
- **[Platform Foundation Implementation Specification](docs/specs/08%20-%20Platform%20Foundation%20Implementation%20Specification.md)** — initial repository and application foundation.
- **[Harness Runtime Specification](docs/specs/09%20-%20Harness%20Runtime%20Specification.md)** — harness execution and supervision.
- **[Platform Backend API Specification](docs/specs/10%20-%20Platform%20Backend%20API%20Specification.md)** — frontend/backend, domain, internal, and external API boundaries.

See the [complete specification catalog](docs/specs/README.md) for all documents and their relationships. The [Python Documentation Standards](docs/development/PYTHON_DOCUMENTATION.md) define Google-style docstrings and the Sphinx workflow; the [generated Python API reference sources](docs/api/index.rst) describe the currently documented implementation modules.

## Implementation direction

The current technical direction proposes:

- Python 3.14+.
- FastAPI for the backend API foundation.
- Pydantic v2 for validation and typed contracts.
- PostgreSQL with SQLAlchemy 2 async and Alembic for relational persistence and migrations.
- A modular-monolith application structure with explicit subsystem boundaries and dependency injection.
- Docker and Docker Compose as the initial container and development deployment baseline, behind replaceable runtime interfaces.
- Replaceable storage and provider adapters, with local-first operation as a core requirement.

These choices and their decision statuses are documented in the [Technical Architecture Decision Register](docs/specs/07%20-%20Technical%20Architecture%20Decision%20Register.md) and [Platform Foundation Implementation Specification](docs/specs/08%20-%20Platform%20Foundation%20Implementation%20Specification.md). Some choices are explicitly deferred or require validation; consult those documents before treating a technology as a finalized dependency.

## Repository status and contribution

The repository now contains a Python application under `src/zentronic/`, PostgreSQL migrations under `migrations/`, operational scripts, and unit, integration, and architecture tests under `tests/`. Implementation is in progress; the presence of these foundations does not mean that every capability described by the specifications is complete or released.

The following development commands are exercised by the repository's CI workflow:

```bash
uv sync --locked --extra dev --extra docs
uv run --locked ruff format --check src migrations tests scripts docs/api/conf.py
uv run --locked ruff check src migrations tests scripts docs/api/conf.py
uv run --locked mypy src migrations
uv run --locked pytest -q
uv run --locked alembic upgrade head
uv run --locked sphinx-build -b html -W --keep-going docs/api docs/_build/html
```

Local configuration and PostgreSQL prerequisites are documented in the development and operations guides. Consult the phase plans and specifications before treating a planned capability as implemented.

When changing platform behavior or shared contracts:

1. Identify the owning subsystem and relevant specifications.
2. Check the [Platform Architecture Baseline](docs/specs/06%20-%20Architecture%20Baseline.md) for authoritative cross-platform contracts.
3. Check the [Technical Architecture Decision Register](docs/specs/07%20-%20Technical%20Architecture%20Decision%20Register.md) for the status of relevant technical decisions.
4. Update affected specifications together when a shared contract changes.
5. Keep proposed, accepted, deferred, and implemented behavior clearly distinguished.

## License

No repository license was present in the reviewed root listing. Until a license is added, do not assume that the project is available for unrestricted reuse or redistribution.
