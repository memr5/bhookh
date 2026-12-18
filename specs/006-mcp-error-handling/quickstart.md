# Quickstart Validation Guide: Actionable MCP Error & Rate-Limit Reporting

**Feature**: `006-mcp-error-handling`
**Date**: 2026-12-19

## Prerequisites

- Python 3.12+ with `uv` installed (`uv sync`).
- Reference contracts: [data-model.md](./data-model.md) and [contracts/error-classification.md](./contracts/error-classification.md).

## 1. Automated Verification (Offline & Deterministic)

Run the full test suite and static quality gates:

```bash
uv run pytest
uv run ruff check src tests
uv run ruff format --check src tests
uv run ty check
uv run pydoclint src
```

Expected outcomes:
- Unit tests in `tests/unit/test_mcp_errors.py` verify `unwrap_exception_leaves`, `is_rate_limit_error`, `is_unauthorized_error`, `format_rate_limit_message`, and `format_leaf_errors`.
- Unit/service tests in `tests/unit/test_auth_service.py` verify `AuthService._status_one` and `AuthService.login` unwrap `ExceptionGroup` for `HTTP 429`, `HTTP 401`, `AuthRequiredError`, `OAuthCallbackError`, redirect-URI rejection, and generic network errors without leaking `"TaskGroup"`.
- Integration tests in `tests/integration/test_comparator_graph.py` verify wrapped `HTTP 429` during `bhookh compare` preserves the healthy platform's quote and surfaces the clear rate-limit notice instead of an auth error or `TaskGroup` string.

## 2. Live Smoke Check (Optional)

Run:

```bash
uv run bhookh auth status
```

If Swiggy Food is still returning `HTTP 429`, the Detail column displays:
`Rate limited by Swiggy Food MCP (HTTP 429 Too Many Requests). Wait a minute and retry (or switch networks if on a shared VPN/IP).`
instead of `Connection error: unhandled errors in a TaskGroup (1 sub-exception)`.
