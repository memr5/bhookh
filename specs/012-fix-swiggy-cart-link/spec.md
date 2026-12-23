# Feature Specification: Fix Non-Clickable Swiggy Cart Link in Web App

**Feature Branch**: `012-fix-swiggy-cart-link`

**Created**: 2026-12-22

**Status**: Draft

**Input**: User description: "Bug: I want to fix the non-clickable cart link issue for Swiggy on the web app
- If I run comparison from cmd I'm getting the link but not on the web app"

## Clarifications

### Session 2026-12-23

- Q: When removing cart URL checks on both the backend and web app, should we still block empty/non-link values and unsafe executable schemes, or remove literally every check? → A: Only check that the links start with `https://` — remove all other checks (no domain/host allowlist, no app-scheme logic, and no other URL validation).
- Q: Live Swiggy MCP returns `cart_id` (and `restaurant.id`) in `update_food_cart`, `apply_food_coupon`, and `get_food_cart`, with zero checkout/cart URLs in any tool. How should Swiggy cart links be handled? → A: **Option A** — when Swiggy Food prepares a live cart (`cart_id` present in the Swiggy MCP response) for an available quote and returns no `cart_url`, deterministically use `https://www.swiggy.com/checkout` as the quote's cart link. Never use a fallback link for unavailable quotes or when no live cart was prepared, and keep Zomato unchanged.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Open Swiggy Cart Link Directly from Web App (Priority: P1)

When a user runs a price comparison in the web app (or command-line tool) and Swiggy Food prepares a live cart with an available quote—whether Swiggy returns an `https://` cart link directly or returns a live `cart_id` with no URL—the user sees an active, clickable Swiggy cart link and can open Swiggy checkout in a single action to review and place the order manually.

**Why this priority**: This directly resolves the reported bug and restores the core end-to-end journey of jumping from a price comparison straight into Swiggy Food checkout without manually hunting for the app/tab.

**Independent Test**: Run a comparison in both the CLI and web app for a query where Swiggy Food prepares a live cart (e.g., `"Margarita pizza from Grove Pizza"`), and verify both expose `https://www.swiggy.com/checkout` (or the platform-returned `https://` link when provided) as an active, clickable Swiggy cart action.

**Acceptance Scenarios**:

1. **Given** a completed comparison where Swiggy Food returns an available quote with an `https://` cart link or a live prepared `cart_id` with no URL, **When** the user views the comparison card, **Then** the Swiggy cart action is enabled, labeled `"Open Swiggy cart"`, and opens the corresponding `https://` Swiggy destination (`https://www.swiggy.com/checkout` when Swiggy omits the URL for a prepared cart).
2. **Given** the same comparison query run in both the command-line tool and the web app where Swiggy Food prepares a live cart, **When** the user compares both outputs, **Then** both surfaces expose the exact same Swiggy cart link consistently.
3. **Given** a user clicks or taps the Swiggy cart link on the web app, **When** the destination opens, **Then** the user is taken to Swiggy Food to review items and place the order manually, and no order or payment is initiated automatically.

---

### User Story 2 - Consistent Swiggy Cart Link Across All Web App Views (Priority: P2)

Wherever the web app offers a checkout shortcut for a comparison—the main comparison card, the full itemized bill view, the floating winning-deal shortcut bar (when Swiggy wins), and the shared deal summary—the Swiggy cart link behaves consistently with the same active state and valid destination.

**Why this priority**: Users often decide to open the cart after checking the itemized bill breakdown or scrolling down past the top card; having the link work in one surface but fail or disappear in another undermines trust and breaks the checkout handoff.

**Independent Test**: For a comparison where Swiggy Food wins and has an `https://` cart link (returned directly or deterministically set to `https://www.swiggy.com/checkout` for a prepared live cart), verify the Swiggy cart link is active and opens the same destination from (a) the comparison card, (b) the itemized bill view, (c) the floating winning-deal shortcut bar, and (d) the shared summary text.

**Acceptance Scenarios**:

1. **Given** a web app comparison with a valid Swiggy Food cart link, **When** the user opens the full itemized bill view, **Then** the Swiggy checkout action in that view is enabled and opens the same Swiggy destination as the comparison card.
2. **Given** a web app comparison where Swiggy Food is the cheaper winning platform and has a valid cart link, **When** the user scrolls past the top comparison card so the floating winning-deal shortcut appears, **Then** the shortcut action is visible, clickable, and opens the same Swiggy destination.
3. **Given** a web app comparison where Swiggy Food is the winning platform and has a valid cart link, **When** the user triggers the share action, **Then** the shared deal summary includes the Swiggy cart link.

---

### User Story 3 - Clear Feedback & Safe Parity When Link Is Unavailable or Unsupported (Priority: P3)

When Swiggy Food is unavailable, did not prepare a live cart (no `cart_id` and no `https://` link), or returns a value that does not start with `https://`, the web app handles it cleanly without fabricating links for unavailable/empty carts, silently breaking, or misrepresenting why the action cannot be opened.

**Why this priority**: Preserves strict read-only safety and user clarity while trusting any `https://` cart link returned by either platform and deterministically linking prepared Swiggy carts to `https://www.swiggy.com/checkout`.

**Independent Test**: Test rendering with (a) an available Swiggy quote with no `cart_id` and no link, (b) an unavailable Swiggy quote, (c) a non-`https://` value, and (d) a multi-restaurant result; verify non-`https://` values, unavailable quotes, and un-prepared carts are never clickable while every prepared Swiggy cart and every `https://` link renders as clickable.

**Acceptance Scenarios**:

1. **Given** a Swiggy Food quote that is unavailable (closed, not listed, out of stock, sign-in required, or temporary error), **When** the web app displays the comparison, **Then** no clickable Swiggy cart link is shown even if an earlier `cart_id` existed, and the unavailable state is clearly labeled.
2. **Given** an available Swiggy Food quote where no live cart was prepared (`cart_id` absent) and no cart link was returned, **When** the web app displays the comparison, **Then** the price comparison still renders normally and clearly indicates that no direct cart link was returned.
3. **Given** a Swiggy Food quote carrying an empty value or a value that does not start with `https://`, **When** the system processes the comparison, **Then** the invalid value is rejected (`null`), and only when Swiggy actually prepared a live cart (`cart_id` present on an available quote) is `https://www.swiggy.com/checkout` applied deterministically without affecting Zomato's link.
4. **Given** a multi-restaurant craving comparison where multiple restaurants have Swiggy quotes, **When** the web app renders the results, **Then** each restaurant card associates its link strictly with its own Swiggy quote without mixing links across cards.

---

### Edge Cases

- **Observed live root cause (2026-12-23)**: Swiggy's live MCP server does **not** return a cart/checkout/deep-link URL in any tool (`update_food_cart`, `apply_food_coupon`, `get_food_cart`, or `search_restaurants`). It returns `cart_id` (and `restaurant.id`) inside `structuredContent.data`. Because Swiggy leaves the live cart prepared, deterministically setting `https://www.swiggy.com/checkout` when `cart_id` is present on an available quote resolves both the CLI and web app gap.
- **No LLM fabrication**: The fallback `https://www.swiggy.com/checkout` is set deterministically in backend code strictly when Swiggy's live MCP response carried a non-empty `cart_id` and `status == available` with `cart_url is None`; the LLM itself must never invent URLs.
- **Stale cached web app view**: Returning users who already opened the web app before the fix receive the updated behavior via the bumped Service Worker cache (`bhookh-shell-v4`).
- **Simplified `https://` link check**: Both the backend and the web app check ONLY that a platform-returned cart link (after trimming surrounding whitespace) starts with `https://`; all domain/host allowlists, app-scheme checks, and other URL restrictions are removed for both Swiggy Food and Zomato.
- **Zomato parity and regression safety**: Fixing Swiggy cart links must not break, downgrade, or alter Zomato cart links or any comparison calculations.
- **Minimal single-button UI**: The web app keeps its single clickable checkout button per platform with no extra copy control or raw URL text added beneath the button.
- **Missing or out-of-stock items in a partial cart**: When a Swiggy cart is available with missing or out-of-stock items, its `https://` cart link (returned or deterministic checkout link when `cart_id` is present) remains clearly paired with the partial-cart warning so the user notices before checking out.
- **Order-placement refusal (read-only mode)**: When a user asks the system to place an order directly and the request is refused, no cart links are fabricated or displayed.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The system MUST accept and propagate every Swiggy Food and Zomato cart link for an available quote that starts with `https://` (after trimming surrounding whitespace), removing all domain/host allowlists, app-scheme rules, and other URL checks. Additionally, for an **available** Swiggy Food quote where no valid `https://` cart link was returned **and** Swiggy's live MCP response confirmed a prepared cart (`cart_id` present), the system MUST deterministically set the cart link to `https://www.swiggy.com/checkout`.
- **FR-002**: Whenever a completed comparison includes an `https://` Swiggy Food cart link (returned directly or deterministically set to `https://www.swiggy.com/checkout` for a prepared live cart), the web app MUST display an enabled, clickable `"Open Swiggy cart"` button on the restaurant comparison card—never the disabled `"Cart link unavailable"` label.
- **FR-003**: The web app MUST propagate the exact Swiggy Food cart link identically across all web checkout surfaces: the comparison card, the full itemized bill view, the floating winning-deal shortcut bar (when Swiggy wins), and the shared deal summary.
- **FR-004**: Both the backend and the web app MUST enforce only one validation rule on cart links: the trimmed link MUST start with `https://`; any other check (host/domain allowlist, subdomain check, internal whitespace check, or custom app-scheme check) MUST be removed.
- **FR-005**: Clicking or tapping a valid Swiggy Food cart link on the web app MUST open the destination via a single clickable action (with no extra copy-link control or raw URL text) so the user can review their cart and complete checkout manually without losing the web app comparison view.
- **FR-006**: When Swiggy Food returns an unavailable quote, or returns an available quote with no valid `https://` link and **no** prepared live `cart_id`, the web app MUST disable/omit the clickable link and display clear status feedback while leaving the rest of the comparison (including Zomato's link) fully usable.
- **FR-007**: The fix MUST preserve strict read-only safety: opening a Swiggy cart link from the web app MUST NEVER place an order, submit checkout, or initiate payment automatically.
- **FR-008**: Returning users visiting the web app after the fix is deployed MUST receive the updated Swiggy cart link behavior instead of being served an outdated cached version.
- **FR-009**: The web app MUST continue to handle Zomato cart links and existing price, savings, coupon, and receipt comparisons with zero regressions.
- **FR-010**: In comparisons returning multiple restaurants, each card MUST associate its Swiggy cart link solely with that restaurant's Swiggy quote.

### Key Entities *(include if feature involves data)*

- **Platform Quote**: The per-platform result for a restaurant option (Swiggy Food or Zomato), including availability status, matched items, cost breakdown, and optional **Cart Link** (any trimmed string starting with `https://`, or deterministically `https://www.swiggy.com/checkout` when Swiggy prepared a live cart with `cart_id` and returned no URL).
- **Restaurant Comparison**: A paired Swiggy Food and Zomato view for a single restaurant option displayed in the web app and command-line output.
- **Web Checkout Surface**: Any user-facing location in the web app where a platform's cart link is presented or exported (comparison card, itemized bill view, floating winning-deal shortcut, and share summary).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: In 100% of test cases where an available Swiggy Food quote returns an `https://` cart link—or prepares a live cart (`cart_id` present) with no URL—both CLI and web app preserve the `https://` link (using `https://www.swiggy.com/checkout` when omitted) and render an active, clickable `"Open Swiggy cart"` link.
- **SC-002**: Users can navigate from a completed Swiggy comparison result in the web app to opening Swiggy checkout in a single click or tap across every applicable web checkout surface (card, itemized bill view, and floating shortcut when Swiggy wins).
- **SC-003**: 100% of unavailable quotes, un-prepared quotes (no `cart_id` and no URL), and invalid non-`https://` values remain non-clickable with zero LLM-fabricated links.
- **SC-004**: 100% of Zomato cart link scenarios continue to pass with no regressions after the Swiggy fix.
- **SC-005**: 0% of interactions automatically place an order, submit checkout, or trigger payment.

## Assumptions

- Swiggy Food and Zomato are trusted for any `https://` cart link they return; domain allowlisting is intentionally removed per the 2026-12-23 clarification.
- Because Swiggy's live MCP server currently omits cart URLs while populating `cart_id`, `https://www.swiggy.com/checkout` is the deterministic checkout link selected by the user (Option A).
- Users already have a web browser and/or the Swiggy mobile app available to complete manual checkout after following the link.
- Strict read-only safety constraints remain unchanged; the comparison workflow leaves items in the cart for manual review and never submits orders.
- Keeping a single clickable button (without an extra copy-link button or visible raw URL fallback) matches the user's explicit preference for a minimal bug fix.
