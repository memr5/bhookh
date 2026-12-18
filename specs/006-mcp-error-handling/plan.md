# Implementation Plan: Actionable MCP Error & Rate-Limit Reporting

**Branch**: `006-mcp-error-handling` | **Date**: 2026-12-19 | **Spec**: [spec.md](./spec.md)

**Note**: This plan was generated via `/speckit-plan` following the `bhookh` Constitution (`v1.0.0`).

## Summary

Replace opaque `unhandled errors in a TaskGroup (1 sub-exception)` messages across `bhookh auth status`, `bhookh auth login`, and `bhookh compare` with clear, actionable root-cause reporting—including dedicated `HTTP 429 Too Many Requests` rate-limit guidance and consistent `HTTP 401` session-expiry classification.

Technical approach:
1. Extract shared `BaseExceptionGroup` unwrapping and HTTP `429`/`401` classification helpers into a small, cohesive module `src/bhookh/mcp/errors.py` (Single Source of Truth).
2. Update `AuthService._status_one` and `AuthService.login` in `src/bhookh/auth/service.py` to unwrap grouped exceptions and classify `401`/`AuthRequiredError`, `OAuthCallbackError`, redirect-URI rejection, `429` rate limits, and network errors accurately.
3. Update `_classify_platform_exception` in `src/bhookh/agent/nodes.py` to delegate unwrapping to `bhookh.mcp.errors` and surface the clear `429` rate-limit message during comparisons while preserving single-platform fault isolation.

## Technical Context

**Language/Version**: Python 3.12+ (managed with `uv`)
**Primary Dependencies**: `httpx`, `mcp`, Pydantic v2, Rich, Typer, LangGraph (no new dependencies)
**Storage**: N/A
**Testing**: `pytest`, `ruff`, `ty check`, `pydoclint`
**Target Platform**: Linux / macOS terminal CLI (`bhookh auth`, `bhookh compare`, `bhookh chat`)
**Project Type**: Single Python CLI package (`src/bhookh/` layout)
**Performance Goals**: Pure in-memory exception inspection (<1ms overhead, zero additional network calls)
**Constraints**: Zero changes to `src/bhookh/mcp/policy.py` or token storage; no secret leakage in formatted error strings; backward-compatible `AuthStatus` and `PlatformQuoteStatus` enums
**Scale/Scope**: Adds 1 small helper module (`src/bhookh/mcp/errors.py`), updates 2 production modules (`src/bhookh/auth/service.py`, `src/bhookh/agent/nodes.py`), and adds unit/integration tests (`tests/unit/test_mcp_errors.py`, `tests/unit/test_auth_service.py`, `tests/integration/test_comparator_graph.py`)

## Constitution Check

*GATE: Evaluated before Phase 0 research and re-verified after Phase 1 design.*

| Principle | Gate Status | Assessment |
|-----------|-------------|------------|
| **I. Simplicity First (KISS & YAGNI)** | PASS | Small single-purpose helper module shared by two callers; no speculative retry/backoff loops or new dependencies. |
| **II. Explicit Over Implicit & Fail-Fast** | PASS | Single Source of Truth for `429`/`401` classification and exception unwrapping; catches specific leaf exception types cleanly instead of masking root causes behind `TaskGroup`. |
| **III. Strict Read-Only Safety & Secret Hygiene** | PASS | `mcp/policy.py` and token storage are untouched; formatted error messages never include tokens or API keys. |
| **IV. Clean Layering & Modular Maintainability** | PASS | Eliminates duplicated exception unwrapping; `mcp/`, `auth/`, and `agent/` remain UI-agnostic with zero `cli/` imports. |
| **V. Test-First (TDD) & Deterministic Testing** | PASS | Red–Green–Refactor unit and integration tests cover nested `ExceptionGroup`, `HTTP 429`, `HTTP 401`, `OAuthCallbackError`, redirect rejections, and single-platform fault isolation offline. |
| **VI. Static Code Quality & Documentation Discipline** | PASS | Complete Python 3.12+ annotations, Google-style docstrings verified by `pydoclint`, passing `ruff` and `ty check`. |

**Post-Design Re-Check**: All Phase 1 artifacts (`research.md`, `data-model.md`, `contracts/error-classification.md`, `quickstart.md`) pass all six Constitution gates with zero violations.

## Project Structure

### Documentation (this feature)

```text
specs/006-mcp-error-handling/
├── spec.md                              # Feature specification
├── plan.md                              # This implementation plan
├── research.md                          # Phase 0 diagnosis & design decisions
├── data-model.md                        # Phase 1 entity impact & helper interface
├── quickstart.md                        # Phase 1 verification & smoke-check guide
└── contracts/
    └── error-classification.md          # Phase 1 auth & compare error classification matrix
```

### Source Code (repository root)

```text
src/bhookh/
├── mcp/
│   └── errors.py                        # Shared ExceptionGroup unwrapping & 429/401 helpers
├── auth/
│   └── service.py                       # Use mcp.errors in _status_one() and login()
└── agent/
    └── nodes.py                         # Use mcp.errors in _classify_platform_exception()

tests/
├── unit/
│   ├── test_mcp_errors.py               # Unit tests for unwrap & 429/401 classification helpers
│   └── test_auth_service.py             # Unit tests for AuthService status/login error handling
└── integration/
    └── test_comparator_graph.py         # Integration test for wrapped HTTP 429 fault isolation
```

**Structure Decision**: Place shared MCP/HTTP error unwrapping in `src/bhookh/mcp/errors.py` so both `auth/` and `agent/` share one canonical implementation without circular dependencies.

## Complexity Tracking

> No Constitution Check violations; no complexity justifications required.
