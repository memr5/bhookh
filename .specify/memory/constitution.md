# bhookh Constitution

`bhookh` is a Python 3.12+ CLI for cross-platform food delivery price comparison (Swiggy Food and
Zomato) built on official Streamable HTTP MCP servers, LangGraph/LangChain, Typer/Rich, and
Pydantic v2. This constitution establishes the non-negotiable engineering principles, technical
constraints, quality gates, and governance rules for the project.

## Core Principles

### I. Simplicity First (KISS & YAGNI, No Speculative Generality)

- Implementations MUST adopt the simplest design that satisfies the current specification.
- Contributors MUST NOT add speculative abstractions, multi-tier fallback chains (e.g.,
  parent-directory file discovery, cascading key/format parsers, or silent fallback-on-fallback
  paths), or "just-in-case" configuration knobs not explicitly required by the spec.
- Contributors MUST NOT retain speculative "default-off" backward-compatibility flags, unused
  override hooks, or mode-multiplexing boolean parameters that overload a single function with
  multiple behaviors or allow invalid argument combinations. When two call paths behave
  differently, split them into separate, focused functions.
- Code MUST prefer idiomatic primitives from existing dependencies (`pydantic-settings`, `mcp`,
  `typer`, `langgraph`, `pydantic`) over custom plumbing.

**Rationale**: Speculative flexibility inflates maintenance cost, obscures control flow, and
introduces untestable edge cases. Building only what the current specification demands keeps the
codebase small, predictable, and easy to evolve when real requirements emerge.

### II. Explicit Over Implicit & Fail-Fast (Principle of Least Astonishment)

- Configuration, path resolution, and data parsing MUST follow one obvious, documented rule
  (Single Source of Truth) rather than silent fallback hierarchies.
- Internal functions, methods, and classes MUST declare caller-owned dependencies and required
  inputs as required parameters without `= None` defaults or lazy fallback expressions (e.g.,
  `settings or get_settings()`, `console or Console()`, `llm or build_default_model(...)`).
  Global configuration and infrastructure MUST be resolved once at the composition root (CLI/app
  entrypoints) and passed explicitly inward.
- Optional or defaulted parameters MUST be limited to genuine boundary or domain optionality
  (e.g., user-facing CLI flags, protocol-optional fields, or documented domain defaults such as
  pagination caps or timeouts). Contributors MUST NOT introduce optional parameters that trigger
  defensive `if`/`else` branching for states that cannot legitimately occur in production.
- Inputs and external payloads MUST be validated at system boundaries using Pydantic v2 models
  ("Parse, Don't Validate").
- Code MUST catch specific exception types at clear boundaries and MUST NOT mask failures with
  broad `except Exception` blocks, silent defaults, or brittle error-string heuristics unless an
  external protocol explicitly requires it and the rationale is documented inline.

**Rationale**: Silent fallbacks, optional-by-default signatures, and broad exception swallowing
hide root causes, multiply `if`/`else` branches, and produce surprising runtime behavior.
Explicit signatures and failing fast at well-defined boundaries make contracts obvious and
defects immediately visible.

### III. Strict Read-Only Safety & Secret Hygiene (NON-NEGOTIABLE)

- Phase 1 is strictly read-only: order placement, checkout submission, payment/UPI, and
  address/account-mutation MCP tools MUST be deterministically stripped via a deny-first policy
  before reaching any LLM.
- OAuth tokens and LLM API keys MUST NEVER be logged, printed to stdout/stderr, or committed to
  version control.
- Local token storage MUST use atomic writes with `0600` file permissions and `0700` directory
  permissions.
- All monetary values MUST use `Decimal` (never `float`).

**Rationale**: Because the agent interacts with authenticated food-delivery accounts and real
financial data, deterministic tool filtering prevents accidental real-world side effects, strict
secret hygiene protects user credentials, and exact decimal arithmetic avoids rounding errors in
price comparisons.

### IV. Clean Layering & Modular Maintainability

- Core packages (`models`, `config`, `auth`, `mcp`, `agent`) MUST remain UI-agnostic and MUST NOT
  import from `cli/`.
- The CLI layer (`cli/`) MUST remain a thin presentation shell supporting both human-readable
  (Rich) and machine-readable (`--json`) output.
- Modules and functions MUST stay small, cohesive, and single-responsibility (avoiding god
  modules, deeply nested conditionals, and duplicated logic). Dead code, unused helpers, unused
  parameters, dead default-off branches, and obsolete compatibility shims MUST be deleted rather
  than kept around.
- Strict Spec-Driven Development separation MUST be maintained: `spec.md` defines WHAT and WHY
  without implementation details; `plan.md` defines HOW (stack, architecture, dependencies).

**Rationale**: Enforcing clean module boundaries keeps core logic independently testable and
reusable across interfaces, while separating requirements from design preserves clarity across
the development lifecycle.

### V. Test-First (TDD) & Deterministic Testing (NON-NEGOTIABLE)

- Contributors MUST follow a strict Red–Green–Refactor workflow: tests MUST be written and
  observed failing before implementing or modifying production code.
- Production signatures MUST NOT include test-only optional parameters or dependency-injection
  hooks solely to simplify testing (e.g., optional fake fetchers, parsers, builders, or path
  overrides unused in production). Tests MUST either pass explicit fakes for already-required
  parameters or mock/patch at the real module or collaborator boundary (e.g.,
  `monkeypatch.setattr`).
- Every behavior change MUST include appropriate unit, contract (CLI/schema), and/or integration
  tests covering both happy paths and failure/edge cases, including platform fault isolation so
  that one platform's failure degrades gracefully.
- Automated tests MUST be fast, deterministic, offline-safe, and isolated from developer `.env`
  files and local token stores; tests MUST verify observable behavior rather than private
  implementation details.

**Rationale**: Test-first development ensures every requirement is verifiable from the start,
guards against regressions, and guarantees reliable CI execution without external network or
local environment flakiness—without polluting production APIs with test-specific plumbing.

### VI. Static Code Quality & Documentation Discipline

- All production code MUST carry complete Python 3.12+ type annotations passing `ty check` and
  MUST adhere strictly to `ruff` lint and formatting rules.
- Public modules, classes, and functions in `src/` MUST maintain accurate Google-style docstrings
  verified by `pydoclint`; inline comments SHOULD explain *why* non-obvious decisions exist
  rather than restating *what* the code does.
- Lint or type suppressions (`# noqa`, `# type: ignore`) MUST NOT be added without a brief inline
  justification explaining why the rule cannot be satisfied cleanly.

**Rationale**: Enforced static checks and accurate docstrings catch entire classes of bugs before
runtime and keep the codebase immediately legible to both humans and AI coding agents.

## Technical & Stack Constraints

- **Runtime & Packaging**: Python 3.12+ managed with `uv` using a `src/` layout.
- **CLI Layer**: Typer + Rich for command routing, human-readable output, and `--json` structured
  output.
- **Models & Configuration**: Pydantic v2 + `pydantic-settings`.
- **MCP & Auth**: Official `mcp` SDK + `httpx` for Streamable HTTP transport and OAuth 2.1 PKCE.
- **Agent Orchestration**: LangGraph + LangChain.
- **Dependency Discipline**: Adding any new third-party dependency MUST be explicitly justified in
  the relevant feature's `plan.md` before adoption.

## Quality Gates & Development Workflow

- Every change MUST pass all automated quality gates before merge:
  - `uv run pytest`
  - `uv run ruff check src tests`
  - `uv run ruff format --check src tests`
  - `uv run ty check`
  - `uv run pydoclint src`
  - Secret scanning (`gitleaks` via pre-commit)
- Any deviation from Principle I (Simplicity First) or Principle II (Explicit Over Implicit &
  Fail-Fast)—including any fallback logic, non-boundary optional parameter, or test-only hook—MUST
  be explicitly justified in the `plan.md` Complexity Tracking table.

## Governance

- **Supremacy**: This constitution supersedes all other ad-hoc practices, conventions, or
  preferences within the repository.
- **Compliance Verification**: Every `/speckit-plan` (Constitution Check gate), `/speckit-analyze`
  audit, and pull request review MUST verify compliance with all principles and constraints herein.
- **Versioning Policy**: The constitution follows Semantic Versioning (`MAJOR.MINOR.PATCH`):
  - `MAJOR`: Backward-incompatible governance changes, or principle removals/redefinitions.
  - `MINOR`: Addition of a new principle/section or materially expanded guidance.
  - `PATCH`: Clarifications, wording refinements, or typo fixes with no semantic change.
- **Amendment Procedure**: Proposed amendments MUST state their rationale, bump the version and
  `Last Amended` date per the versioning policy, include a Sync Impact Report for human review
  (removed before commit), and receive explicit approval before merging.

**Version**: 1.1.0 | **Ratified**: 2026-12-19 | **Last Amended**: 2026-12-22
