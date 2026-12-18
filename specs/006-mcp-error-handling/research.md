# Research: Actionable MCP Error & Rate-Limit Reporting

**Feature**: `006-mcp-error-handling`
**Date**: 2026-12-19

## Research Summary

Diagnosed live `bhookh auth status` failure against Swiggy Food (`https://mcp.swiggy.com/food`) and audited error handling across `src/bhookh/auth/service.py` and `src/bhookh/agent/nodes.py`.

---

### 1. Why `bhookh auth status` Showed `unhandled errors in a TaskGroup`

- **Finding**: `mcp.client.streamable_http.streamable_http_client` executes HTTP requests inside an `anyio.create_task_group()`. When Swiggy's MCP gateway (`agentgateway`) returns `HTTP 429 Too Many Requests` (or `HTTP 401 Unauthorized`), `httpx.Response.raise_for_status()` raises `httpx.HTTPStatusError` inside the task group, which exits with `ExceptionGroup("unhandled errors in a TaskGroup (1 sub-exception)", [HTTPStatusError(...)])`.
- **Gap**: `src/bhookh/agent/nodes.py` already defines `_unwrap_exception_leaves` to flatten `BaseExceptionGroup`, but `src/bhookh/auth/service.py` (`AuthService._status_one` and `AuthService.login`) caught `Exception as exc` directly and formatted `f"Connection error: {exc}"`, hiding the underlying HTTP status code and preventing `AuthRequiredError` / `401` / `OAuthCallbackError` / redirect-URI detection when wrapped in a `TaskGroup`.

---

### 2. Shared Exception Classification Module Placement

- **Decision**: Introduce a small, cohesive module `src/bhookh/mcp/errors.py` providing `unwrap_exception_leaves`, `is_rate_limit_error`, `is_unauthorized_error`, `format_rate_limit_message`, and `format_leaf_errors`, shared by both `src/bhookh/auth/service.py` and `src/bhookh/agent/nodes.py`.
- **Rationale**:
  - Eliminates duplicated `BaseExceptionGroup` unwrapping logic between `auth/` and `agent/` (Constitution Principle IV: modular maintainability, no duplicated logic).
  - Establishes a Single Source of Truth for HTTP `429` and `401` detection and user-facing rate-limit messaging (Constitution Principle II).
  - Clean dependency graph: `auth/service.py` already imports from `bhookh.mcp.addresses`, and `agent/nodes.py` already imports from `bhookh.mcp.*`; `bhookh.mcp.errors` only depends on stdlib, `httpx`, `bhookh.auth.models.Platform`, and `bhookh.auth.provider.AuthRequiredError`.
- **Alternatives considered**:
  - *Duplicating `_unwrap_exception_leaves` in `auth/service.py`*: Rejected — duplicates logic and invites drift between auth and compare error handling.
  - *Adding automatic retry/backoff loops on HTTP 429*: Rejected for this scope — Swiggy's `agentgateway` returns `429` with no `Retry-After` header and retrying immediately can extend the rate-limit window; surfacing a clear, immediate actionable message adheres to Constitution Principle I (KISS/YAGNI) & Principle II (fail-fast).

---

### 3. Status Classification Mapping

- **Decision**: Keep existing `AuthStatus` and `PlatformQuoteStatus` enums unchanged:
  - In `AuthService._status_one`:
    - Wrapped `AuthRequiredError` or `HTTP 401` → `AuthStatus.EXPIRED` with re-login command (`bhookh auth login <platform>`).
    - Wrapped `HTTP 429` → `AuthStatus.UNREACHABLE` with `format_rate_limit_message(platform)`.
    - Other wrapped errors → `AuthStatus.UNREACHABLE` with `Connection error: <unwrapped leaf summary>`.
  - In `AuthService.login`:
    - Wrapped `OAuthCallbackError` → `AuthStatus.EXPIRED` with leaf message.
    - Wrapped redirect-URI rejection → `AuthStatus.REDIRECT_REJECTED` with manual `--redirect-uri` hint.
    - Wrapped `HTTP 429` → `AuthStatus.UNREACHABLE` with `format_rate_limit_message(platform)`.
    - Other wrapped errors → `AuthStatus.UNREACHABLE` with `Authentication failed: <unwrapped leaf summary>`.
  - In `nodes._classify_platform_exception`:
    - Wrapped `AuthRequiredError` / `HTTP 401` → `PlatformQuoteStatus.AUTH_REQUIRED`.
    - Wrapped `HTTP 429` → `PlatformQuoteStatus.PLATFORM_ERROR` with `format_rate_limit_message(platform)`.
    - Other wrapped errors → `PlatformQuoteStatus.PLATFORM_ERROR` with `<Platform> lookup failed: <unwrapped leaf summary>`.
- **Rationale**: Zero breaking schema changes to CLI `--json` contracts while making every error immediately diagnosable and actionable.
