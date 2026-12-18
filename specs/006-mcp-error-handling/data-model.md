# Data Model: Actionable MCP Error & Rate-Limit Reporting

**Feature**: `006-mcp-error-handling`
**Date**: 2026-12-19

## Entity Impact

No new persisted entities or breaking field changes are introduced. Existing Pydantic v2 models remain schema-compatible:

- **`PlatformAuthReport`** (`src/bhookh/auth/models.py`):
  - `status: AuthStatus` — unchanged enum (`connected`, `expired`, `not_configured`, `unreachable`, `redirect_rejected`).
  - `detail: str | None` — now populated from unwrapped leaf exceptions with explicit `HTTP 429` rate-limit guidance and `HTTP 401` expiry detection.
- **`PlatformQuote`** (`src/bhookh/models/comparison.py`):
  - `status: PlatformQuoteStatus` — unchanged enum (`available`, `not_listed`, `closed`, `out_of_stock`, `auth_required`, `platform_error`).
  - `status_reason: str | None` — now populated with explicit `HTTP 429` rate-limit guidance when a platform MCP returns `429 Too Many Requests`.

## Shared Helper Interface (`src/bhookh/mcp/errors.py`)

| Function | Signature | Behavior |
|----------|-----------|----------|
| `unwrap_exception_leaves` | `(exc: BaseException) -> list[BaseException]` | Recursively flattens nested `BaseExceptionGroup` into ordered leaf exceptions. |
| `is_rate_limit_error` | `(leaves: Sequence[BaseException]) -> bool` | Returns `True` if any leaf is `httpx.HTTPStatusError` with `status_code == 429`. |
| `is_unauthorized_error` | `(leaves: Sequence[BaseException]) -> bool` | Returns `True` if any leaf is `AuthRequiredError`, `httpx.HTTPStatusError` with `status_code == 401`, or carries `401`/`unauthorized`/`token expired` markers. |
| `format_rate_limit_message` | `(platform: Platform) -> str` | Returns standardized rate-limit message for `Swiggy Food` or `Zomato` advising the user to wait and retry. |
| `format_leaf_errors` | `(leaves: Sequence[BaseException]) -> str` | Returns deduplicated `"; "`-joined leaf error descriptions without `TaskGroup` wrapper noise. |
