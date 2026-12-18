---

description: "Actionable, dependency-ordered TDD task list for Actionable MCP Error & Rate-Limit Reporting"
---

# Tasks: Actionable MCP Error & Rate-Limit Reporting

**Input**: Design documents from `specs/006-mcp-error-handling/`
**Prerequisites**: [plan.md](./plan.md), [spec.md](./spec.md), [research.md](./research.md), [data-model.md](./data-model.md), [contracts/error-classification.md](./contracts/error-classification.md), [quickstart.md](./quickstart.md)

**Tests**: Required by `bhookh` Constitution Principle V (strict Red–Green–Refactor TDD). Write each test task first and observe it failing before implementing the corresponding production change.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (`US1`, `US2`)
- Exact repository-relative file paths are included in every task description.

---

## Phase 1: Setup (Baseline Verification)

**Purpose**: Confirm the existing test suite passes cleanly before starting Red–Green–Refactor work.

- [X] T001 Verify baseline test suite passes by running `uv run pytest` from repository root

---

## Phase 2: Foundational (Shared MCP Error Helpers)

**Purpose**: Create the Single Source of Truth for `BaseExceptionGroup` unwrapping and HTTP `429`/`401` classification shared by `auth/` and `agent/`. MUST complete before user story phases.

- [X] T002 Write failing unit tests for `unwrap_exception_leaves`, `is_rate_limit_error`, `is_unauthorized_error`, `format_rate_limit_message`, and `format_leaf_errors` in `tests/unit/test_mcp_errors.py`
- [X] T003 Implement shared MCP exception unwrapping and `429`/`401` classification helpers per `specs/006-mcp-error-handling/data-model.md` in `src/bhookh/mcp/errors.py`

**Checkpoint**: Foundation ready — `bhookh.mcp.errors` is tested and ready for both auth and comparison flows.

---

## Phase 3: User Story 1 - See Root-Cause Error in Authentication Status & Login (Priority: P1) 🎯 MVP

**Goal**: Unwrap grouped exceptions in `AuthService._status_one` and `AuthService.login` so `bhookh auth status` and `bhookh auth login` report `HTTP 429` rate limits, `HTTP 401` expired sessions, `OAuthCallbackError`, redirect-URI rejections, and network failures directly without `TaskGroup` wrapper noise.

**Independent Test**: Simulate `streamable_http_client` raising nested `ExceptionGroup` errors containing `HTTPStatusError(429)`, `HTTPStatusError(401)`, `AuthRequiredError`, `OAuthCallbackError`, redirect-URI rejection, and `RuntimeError`; verify `PlatformAuthReport.status` and `PlatformAuthReport.detail` match `contracts/error-classification.md`.

### Tests for User Story 1 (TDD — Write First, Verify Failure)

- [X] T004 [US1] Write failing unit tests for `AuthService._status_one` and `AuthService.login` handling wrapped `429`, `401`, `AuthRequiredError`, `OAuthCallbackError`, redirect rejection, and network errors in `tests/unit/test_auth_service.py`

### Implementation for User Story 1

- [X] T005 [US1] Update `AuthService._status_one` and `AuthService.login` to unwrap grouped exceptions via `bhookh.mcp.errors` and classify `429`/`401`/callback/redirect/connection errors per `specs/006-mcp-error-handling/contracts/error-classification.md` (`PlatformAuthReport.status`, `PlatformAuthReport.detail`) in `src/bhookh/auth/service.py`

**Checkpoint**: User Story 1 (MVP) is complete and independently verifiable.

---

## Phase 4: User Story 2 - See Clear Rate-Limit Feedback During Price Comparisons (Priority: P2)

**Goal**: Reuse `bhookh.mcp.errors` in `src/bhookh/agent/nodes.py` so `HTTP 429` rate limits during `bhookh compare` surface clear rate-limit guidance (not an auth error or raw `TaskGroup`) while preserving single-platform fault isolation.

**Independent Test**: Run `_classify_platform_exception` and `run_comparison` with a wrapped `HTTPStatusError(429)` on one platform and a healthy quote on the other; verify the healthy quote is preserved and the throttled platform reports `PLATFORM_ERROR` with the rate-limit message.

### Tests for User Story 2 (TDD — Write First, Verify Failure)

- [X] T006 [US2] Add failing unit/integration tests for wrapped `HTTP 429` rate-limit classification and single-platform fault isolation in `tests/integration/test_comparator_graph.py`

### Implementation for User Story 2

- [X] T007 [US2] Refactor `_classify_platform_exception` to use `bhookh.mcp.errors` and classify `HTTP 429` rate limits per `specs/006-mcp-error-handling/contracts/error-classification.md` (`PlatformQuote.status`, `PlatformQuote.status_reason`) in `src/bhookh/agent/nodes.py`

**Checkpoint**: User Stories 1 and 2 are both complete and independently verified.

---

## Phase 5: Polish & Cross-Cutting Concerns

**Purpose**: Run full automated quality gates, verify read-only policy is untouched, and run live `bhookh auth status` smoke check.

- [X] T008 Run all automated quality gates (`uv run pytest`, `uv run ruff check src tests`, `uv run ruff format --check src tests`, `uv run ty check`, `uv run pydoclint src`) per `specs/006-mcp-error-handling/quickstart.md` and confirm `src/bhookh/mcp/policy.py` is unchanged

---

## Dependencies & Execution Order

- **Phase 1 (Setup)** → **Phase 2 (Foundational: `T002` → `T003`)** → **Phase 3 (US1: `T004` → `T005`)** & **Phase 4 (US2: `T006` → `T007`)** (can run in parallel after Phase 2!) → **Phase 5 (Polish: `T008`)**.

---

## Phase 6: Convergence

- [X] T009 CRITICAL: Decouple `src/bhookh/auth/provider.py` and `src/bhookh/auth/service.py` from `bhookh.cli.render` and `rich.console.Console` by injecting the OAuth link renderer via `on_auth_url` from `src/bhookh/cli/auth_cmd.py` (updating unit/contract tests) per Constitution IV (contradicts)
- [X] T010 CRITICAL: Narrow broad exception handling in `src/bhookh/auth/service.py` (`logout` to `httpx.HTTPError`, `refresh` to specific HTTP/validation errors with HTTP 429 handling) and add inline protocol/boundary rationale comments for `_is_redirect_rejection` and boundary `except Exception` catches in `src/bhookh/auth/service.py`, `src/bhookh/agent/nodes.py`, and `src/bhookh/cli/compare_cmd.py` per Constitution II (contradicts)
- [X] T011 CRITICAL: Remove dead helper `_check_any_platform_authenticated` from `src/bhookh/cli/compare_cmd.py` and obsolete compatibility shim `select_delivery_location` from `src/bhookh/agent/nodes.py` (updating `tests/unit/test_comparison_models.py` to test `resolve_delivery_location` directly) per Constitution IV (contradicts)
