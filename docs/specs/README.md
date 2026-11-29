# Zentronic Specifications

This directory contains the architectural, subsystem, and implementation specifications for **Zentronic — An AI Harness Platform**.

The documents define the intended platform architecture, subsystem responsibilities, shared contracts, technical direction, and initial implementation foundation. They are design and implementation guidance; their presence does not establish that the described functionality has already been implemented.

## How the specifications fit together

The specification set progresses from the overall product architecture, through individual platform domains, into cross-domain reconciliation and implementation guidance.

| Document | Focus | Role |
|---|---|---|
| [00 — Platform Architecture Specification](00%20-%20Platform%20Architecture%20Specification.md) | Product vision, deployment models, platform layers, component ecosystem, marketplace, shared services, and high-level architecture | Overall product and architecture definition |
| [01 — Universal Component Specification](01%20-%20Universal%20Component%20Specification.md) | Component identity, manifests, package structure, registry, dependencies, capabilities, installation, lifecycle, and configuration | Common extensibility contract |
| [02 — Data Plane Specification](02%20-%20Data%20Plane%20Specification.md) | Resource and artifact identity, storage abstraction, namespaces, access gateway, versioning, integrity, caching, and retention | Shared data and artifact domain |
| [03 — Model Specification](03%20-%20Model%20Specification.md) | Model identities and metadata, artifacts, providers, inference adapters, BYOM, deployments, profiles, and model lifecycle | Model management domain |
| [04 — Workflow Specification](04%20-%20Workflow%20Specification.md) | Workflow definitions, tasks, execution state, graph control flow, triggers, scheduling, retries, approvals, recovery, and observability | Native orchestration domain |
| [05 — Security Specification](05%20-%20Security%20Specification.md) | Identity, authentication, authorization, permissions, secrets, isolation, network and data protection, artifact trust, and audit | Platform-wide security domain |
| [06 — Architecture Baseline](06%20-%20Architecture%20Baseline.md) | Cross-specification reconciliation, subsystem ownership, shared identities and contracts, execution and deployment architecture, and conflict resolution | **Authoritative cross-platform architecture baseline** |
| [07 — Technical Architecture Decision Register](07%20-%20Technical%20Architecture%20Decision%20Register.md) | Technical selections, alternatives, rationale, decision status, implementation priority, dependencies, and validation | Technical decision governance |
| [08 — Platform Foundation Implementation Specification](08%20-%20Platform%20Foundation%20Implementation%20Specification.md) | Initial repository structure, bootstrap, configuration, persistence, migrations, dependency container, subsystem registration, API foundation, and testing | Initial implementation foundation |
| [09 — Harness Runtime Specification](09%20-%20Harness%20Runtime%20Specification.md) | Harness instances, runtime provisioning, isolation, resource enforcement, lifecycle, health, communication, persistence, and recovery | Harness execution domain |
| [10 — Platform Backend API Specification](10%20-%20Platform%20Backend%20API%20Specification.md) | Frontend API/BFF, domain APIs, internal service and event interfaces, external integrations, transport, security, and versioning | Backend API and communication contracts |

The directory also contains `shift_headers.py`, a helper script associated with specification document maintenance. It is not itself a platform specification.

## Recommended reading order

For readers new to Zentronic:

1. **Start with [00 — Platform Architecture Specification](00%20-%20Platform%20Architecture%20Specification.md)** to understand the product goals, architectural areas, deployment models, and component ecosystem.
2. **Read the domain specifications (01–05)** to understand the component, data, model, workflow, and security responsibilities.
3. **Read [06 — Architecture Baseline](06%20-%20Architecture%20Baseline.md)** to understand how those domains fit together and which shared contracts take precedence when documents conflict.
4. **Read [07 — Technical Architecture Decision Register](07%20-%20Technical%20Architecture%20Decision%20Register.md)** to understand the proposed implementation choices, their status, priorities, and validation requirements.
5. **Read [08 — Platform Foundation Implementation Specification](08%20-%20Platform%20Foundation%20Implementation%20Specification.md)** for the initial application and repository foundation.
6. **Read [09 — Harness Runtime Specification](09%20-%20Harness%20Runtime%20Specification.md)** and **[10 — Platform Backend API Specification](10%20-%20Platform%20Backend%20API%20Specification.md)** for the runtime and backend communication contracts.

Implementation work should consult the relevant domain specification alongside the baseline and implementation documents, rather than relying on reading order alone.

## Platform-level and harness-level orchestration

Zentronic's central Workflow System coordinates work across independently managed harnesses and platform components. Each harness owns its internal agent strategy and specialized execution. The [Architecture Baseline](06%20-%20Architecture%20Baseline.md) establishes this as a cross-platform ownership contract; the [Workflow Specification](04%20-%20Workflow%20Specification.md) defines the orchestration boundary; and the [Harness Runtime Specification](09%20-%20Harness%20Runtime%20Specification.md) distinguishes workload supervision from internal agent orchestration.

In short: **Zentronic manages and coordinates harnesses; harnesses coordinate their own agents.** Platform identity, authorization, resource limits, isolation, and audit requirements remain authoritative at every level.

## Document authority and conflict resolution

The [Platform Architecture Baseline](06%20-%20Architecture%20Baseline.md) defines the documentation hierarchy and is authoritative for shared architectural contracts. Its stated hierarchy is:

1. Platform Architecture Baseline.
2. Platform Architecture Specification.
3. Foundational subsystem specifications.
4. Detailed technical design documents.
5. Implementation and deployment documentation.

The baseline does not replace the detailed domain specifications. Each domain document remains responsible for requirements within its own subsystem, subject to the shared contracts established by the baseline.

When documents appear to disagree:

- Apply the Architecture Baseline to shared platform contracts.
- Use the relevant subsystem specification for details within that subsystem's ownership.
- Do not treat a lower-level technical design as permission to silently change an established contract.
- Record changes to authoritative contracts through an explicit architecture decision and update the affected documents.

## Interpreting decision and implementation status

The specifications include proposed designs and technical choices at different levels of maturity. In particular:

- The Architecture Baseline distinguishes **Established**, **Proposed baseline**, and **Open decision**.
- The Technical Architecture Decision Register uses **Accepted**, **Accepted with validation**, **Deferred**, **Rejected**, and **Superseded**.
- A proposed schema, adapter, API, technology, or workflow is not automatically an implemented capability.
- The implementation foundation describes an intended starting structure; it should not be read as evidence that the corresponding source code or deployment artifacts already exist.

Always use the status and qualification stated in the source document. Do not promote a proposed or deferred decision to an established implementation requirement without an explicit update.

## Maintaining the specification set

When a platform contract or subsystem responsibility changes:

1. Identify the owning subsystem and the shared contracts affected.
2. Review the Architecture Baseline and relevant domain specification.
3. Check the Technical Architecture Decision Register for related decisions and dependencies.
4. Update all affected documents in the same change where practical.
5. Preserve document authority, status labels, terminology, and existing requirements.
6. Check internal links, document references, version/status metadata, and cross-document consistency before submitting the change.

The root [project README](../../README.md) provides the project overview and links back to this specification catalog.
