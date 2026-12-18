# Interface Contracts: MCP Error & Rate-Limit Classification

**Feature**: `006-mcp-error-handling`
**Date**: 2026-12-19

## Classification Matrix

### 1. `AuthService._status_one` (`bhookh auth status`)

| Wrapped Leaf Exception | `PlatformAuthReport.status` | `PlatformAuthReport.detail` |
|------------------------|-----------------------------|-----------------------------|
| `AuthRequiredError` or `HTTPStatusError(401)` | `AuthStatus.EXPIRED` | `Session expired... Run 'bhookh auth login <platform>'.` |
| `HTTPStatusError(429)` | `AuthStatus.UNREACHABLE` | `Rate limited by <Platform> MCP (HTTP 429 Too Many Requests). Wait a minute and retry (or switch networks if on a shared VPN/IP).` |
| Other exception (e.g. `ConnectError`, `RuntimeError`) | `AuthStatus.UNREACHABLE` | `Connection error: <deduplicated leaf messages>` (never `"unhandled errors in a TaskGroup"`) |

### 2. `AuthService.login` (`bhookh auth login`)

| Wrapped Leaf Exception | `PlatformAuthReport.status` | `PlatformAuthReport.detail` |
|------------------------|-----------------------------|-----------------------------|
| `OAuthCallbackError` | `AuthStatus.EXPIRED` | `<leaf message>` |
| Redirect-URI rejection | `AuthStatus.REDIRECT_REJECTED` | `Server rejected redirect URI '<uri>'. Retry with: bhookh auth login <platform> --redirect-uri <whitelisted-uri> --manual` |
| `HTTPStatusError(429)` | `AuthStatus.UNREACHABLE` | `Rate limited by <Platform> MCP (HTTP 429 Too Many Requests). Wait a minute and retry (or switch networks if on a shared VPN/IP).` |
| Other exception | `AuthStatus.UNREACHABLE` | `Authentication failed: <deduplicated leaf messages>` |

### 3. `_classify_platform_exception` (`bhookh compare` / `bhookh chat`)

| Wrapped Leaf Exception | `PlatformQuote.status` | `PlatformQuote.status_reason` |
|------------------------|------------------------|-------------------------------|
| `AuthRequiredError` | `PlatformQuoteStatus.AUTH_REQUIRED` | `Run 'bhookh auth login <platform>' to reconnect.` |
| `HTTPStatusError(401)` | `PlatformQuoteStatus.AUTH_REQUIRED` | `Session expired (401). Run 'bhookh auth login <platform>' to reconnect.` |
| `HTTPStatusError(429)` | `PlatformQuoteStatus.PLATFORM_ERROR` | `Rate limited by <Platform> MCP (HTTP 429 Too Many Requests). Wait a minute and retry (or switch networks if on a shared VPN/IP).` |
| Other exception | `PlatformQuoteStatus.PLATFORM_ERROR` | `<Platform> lookup failed: <deduplicated leaf messages>` |
