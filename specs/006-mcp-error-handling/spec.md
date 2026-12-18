# Feature Specification: Actionable MCP Error & Rate-Limit Reporting

**Feature Branch**: `006-mcp-error-handling`

**Created**: 2026-12-19

**Status**: Draft

**Input**: User description: "Implement error handling improvements for Swiggy/Zomato MCP access: unwrap grouped task exceptions in authentication status and login flows, surface clear HTTP 429 rate-limit messages, and classify HTTP 401 session expiry consistently across auth and comparison workflows."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - See Root-Cause Error in Authentication Status & Login (Priority: P1)

When a user runs an authentication status check or sign-in flow and a food delivery platform fails (for example, due to rate limiting, expired credentials, or network failure), the user sees the specific root-cause error and a clear next step instead of an opaque internal concurrency wrapper message.

**Why this priority**: Currently, grouped task errors hide the real failure (such as rate limiting or session expiry) behind a generic `unhandled errors in a TaskGroup` message, leaving users unable to tell whether to wait, switch networks, or re-authenticate.

**Independent Test**: Simulate a platform authentication status check and login flow failing with a wrapped rate-limit error, an expired session error, or a network error, and verify that the user sees the root-cause reason with actionable guidance and never sees an internal task-group wrapper string.

**Acceptance Scenarios**:

1. **Given** a platform MCP endpoint returns a rate-limit response during an authentication status check or login, **When** the status or login report is displayed, **Then** the user sees a clear rate-limit message advising them to wait and retry (and does not see an internal task-group error message).
2. **Given** a platform MCP endpoint rejects a session as unauthorized during an authentication status check, **When** the status report is displayed, **Then** the platform is reported as expired with instructions to sign in again rather than as unreachable.
3. **Given** a platform MCP endpoint fails with a redirect-URI rejection wrapped in a grouped exception during login, **When** the login report is displayed, **Then** the platform is reported as redirect-rejected with the manual redirect-URI retry hint.

---

### User Story 2 - See Clear Rate-Limit Feedback During Price Comparisons (Priority: P2)

When a user runs a food price comparison and one platform is rate-limited, the comparison degrades gracefully for the healthy platform and clearly tells the user that the other platform was rate-limited rather than showing a generic lookup failure.

**Why this priority**: Rate limits on one platform should not look like a broken app or an expired login; clear feedback lets users immediately know why only one platform's quote is shown and when to retry.

**Independent Test**: Simulate a price comparison where one platform fails with a wrapped rate-limit response while the other succeeds, and verify that the healthy platform's quote is rendered normally and the partial-availability notice clearly explains the rate limit for the throttled platform.

**Acceptance Scenarios**:

1. **Given** a price comparison where Swiggy Food is rate-limited and Zomato succeeds, **When** the comparison finishes, **Then** Zomato's quote is displayed normally and the partial-availability notice clearly states that Swiggy Food is temporarily rate-limited and suggests waiting before retrying.
2. **Given** a rate-limit response occurs during comparison, **When** the platform status is classified, **Then** the user is not mistakenly told to re-authenticate when their credentials are still valid.

---

### Edge Cases

- **Nested grouped exceptions**: Multiple levels of nested exception groups must be unwrapped down to the leaf cause(s) without losing diagnostic context.
- **Multiple distinct leaf errors**: If a grouped exception contains multiple distinct leaf errors, all unique root causes are surfaced concisely without duplication.
- **No secret leakage**: Error messages surfaced to the user must never include access tokens, refresh tokens, or API keys.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The system MUST unwrap nested grouped exceptions into their underlying root-cause error(s) before classifying or displaying errors in authentication status, authentication login, and price comparison workflows.
- **FR-002**: The system MUST classify rate-limit responses (HTTP 429) with a clear, user-friendly message indicating that the platform is temporarily rate-limiting requests and advising the user to wait before retrying.
- **FR-003**: In authentication status checks, the system MUST classify unauthorized responses (HTTP 401 or authentication-required errors, even when wrapped in a grouped exception) as expired sessions with a sign-in command hint rather than as unreachable connection errors.
- **FR-004**: In authentication login flows, the system MUST detect redirect-URI rejections and callback errors even when wrapped inside grouped exceptions.
- **FR-005**: In price comparison workflows, the system MUST preserve single-platform fault isolation when one platform is rate-limited, displaying the healthy platform's results alongside a clear rate-limit notice for the throttled platform.
- **FR-006**: Error reporting MUST NOT expose raw OAuth tokens, refresh tokens, or API keys.

### Key Entities *(include if feature involves data)*

- **Platform Auth Report**: Status summary for a single platform's authentication state (`connected`, `expired`, `not_configured`, `unreachable`, `redirect_rejected`) and actionable human-readable detail message.
- **Platform Quote**: Price comparison result for a single platform, carrying a status (`available`, `auth_required`, `platform_error`, etc.) and actionable `status_reason`.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 0% of authentication status, login, or comparison failures caused by wrapped HTTP 429, HTTP 401, or connection errors display opaque `unhandled errors in a TaskGroup` messages to the user.
- **SC-002**: 100% of HTTP 429 rate-limit failures across auth and comparison flows produce a clear rate-limit message advising the user to wait and retry.
- **SC-003**: 100% of wrapped HTTP 401 failures in authentication status checks are classified as `expired` with re-login guidance rather than `unreachable`.
- **SC-004**: 100% of single-platform rate-limit failures during price comparisons preserve the healthy platform's quote without crashing.

## Assumptions

- Upstream rate limits (such as Swiggy's MCP gateway returning HTTP 429) are enforced server-side and cannot be bypassed client-side; this feature focuses on accurate classification and actionable error reporting rather than attempting to circumvent server limits.
- Existing authentication status enum values (`connected`, `expired`, `not_configured`, `unreachable`, `redirect_rejected`) and quote status enum values (`available`, `auth_required`, `platform_error`, etc.) are sufficient and do not require breaking schema changes.
