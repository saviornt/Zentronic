# Python Documentation Standards

**Status:** Required engineering convention  
**Applies to:** Application source, migrations, scripts, tests, and Python code introduced by pull requests  
**API documentation:** Sphinx with autodoc and Napoleon

---

## 1. Purpose

Python docstrings are part of Zentronic's developer-facing API contract. They must explain intent and behavior clearly enough for maintainers and generated API documentation, without duplicating the normative subsystem specifications.

Use **Google-style docstrings** consistently. Sphinx's Napoleon extension parses this format and makes the descriptions available to generated API documentation.

A comment explains an implementation detail. A docstring documents a module, class, function, method, property, or public contract. Do not use ordinary comments as substitutes for docstrings.

## 2. General rules

- Use triple double quotes for all docstrings.
- Begin with a concise summary sentence in imperative mood for functions and methods; describe the subject for modules and classes.
- End the summary sentence with a period.
- For a multi-line docstring, put the summary on the first line, follow it with a blank line, then explain important behavior and constraints.
- Add Google-style sections when they materially clarify the callable's contract.
- Document every parameter by its exact name when an `Args:` section is needed. Omit `self` and `cls`.
- Document meaningful return values with `Returns:`; use `Yields:` for generators and iterators.
- Document expected, contractually relevant exceptions with `Raises:`.
- Document non-obvious public class state with `Attributes:`.
- Include examples only when they clarify correct use; keep examples executable where practical.
- Type annotations remain the source of truth for types. Do not restate types redundantly in prose unless needed to disambiguate.
- Explain transaction ownership, authorization assumptions, side effects, concurrency, lifecycle, and failure behavior where those affect callers.
- Do not expose secrets, sensitive data, or internal implementation details that are not part of the supported contract.
- Keep docstrings accurate as behavior changes. Do not claim unsupported or placeholder behavior is implemented.

Short docstrings are appropriate for simple constants, private helpers, or trivial methods when a summary fully explains their behavior. Public application-service methods and externally meaningful contracts should document parameters, results, and relevant exceptions.

## 3. Google-style example

```python
async def create_role(
    session: AsyncSession,
    principal: Principal,
    *,
    name: str,
    permissions: list[str],
) -> RoleProjection:
    """Create an organization-owned role from registered permissions.

    The caller owns the surrounding transaction. Permission identifiers are
    validated before persistence, and the role is scoped to the principal's
    organization.

    Args:
        session: Active asynchronous database session.
        principal: Authenticated principal whose organization owns the role.
        name: Unique role name within the organization.
        permissions: Registered permission keys to assign to the role.

    Returns:
        A safe role projection containing the canonical permission set.

    Raises:
        AuthorizationDenied: If the principal is not an organization admin.
        ValueError: If a permission key is invalid or the role already exists.
        KeyError: If a requested permission is not registered.
    """
```

## 4. What to document by construct

### Modules

Use a module docstring to state the module's responsibility and owning subsystem. Avoid repeating the entire architecture specification.

### Classes and protocols

Describe the responsibility, ownership, and important invariants. Use `Attributes:` for public attributes that are not self-explanatory from their names and type annotations. For protocols, document required behavior and lifecycle expectations.

### Functions and methods

Describe observable behavior, not a line-by-line implementation. For public methods, document parameters, meaningful return values, and expected exceptions. State who owns transactions, resources, retries, or cleanup when that matters.

### Exceptions

Explain the condition represented by the exception and when callers should expect it.

### Tests and migrations

Test docstrings should state the behavior or invariant being verified. Migration docstrings should state the schema transition and its purpose. Avoid documenting every assertion or SQL statement.

## 5. Sphinx API documentation

Sphinx source files live under `docs/api/`. The configuration enables:

- `sphinx.ext.autodoc` to import documented Python modules and members.
- `sphinx.ext.autosummary` for generated API summaries.
- `sphinx.ext.napoleon` to parse Google-style docstrings.
- `sphinx.ext.viewcode` to link documented objects to source code.

API documentation is generated from the implementation's docstrings and type annotations. The specifications remain authoritative for platform behavior and subsystem contracts; generated API pages are a developer reference, not a replacement for those specifications.

### Build locally

Install the locked development and documentation dependencies:

```bash
uv sync --locked --extra dev --extra docs
```

Build HTML documentation with warnings treated as errors:

```bash
uv run --locked sphinx-build -b html -W --keep-going docs/api docs/_build/html
```

Open `docs/_build/html/index.html` to review the generated reference. The build output is generated and must not be committed.

## 6. Review and enforcement

- Ruff enforces Google-style conventions, public method and constructor coverage, and parameter coverage for existing `Args:` sections. Public test functions and fixtures must have docstrings describing their invariant or purpose; the D103 exemption is removed.
- CI runs Ruff formatting and lint checks over `src`, `migrations`, `tests`, `scripts`, and `docs/api/conf.py`, and a Sphinx build with warnings treated as errors.
- Pull requests adding or changing Python APIs must update docstrings and generated-documentation inputs as part of the same change.
- Reviewers should reject stale, inaccurate, incomplete, or implementation-comment-style documentation where a callable's contract needs to be documented.
- When changing shared contracts, update the owning specifications and API documentation alongside the code.

This document is maintained as the repository's normative Python documentation convention.