# Feature Specification: Bhookh Brand Identity & Streamlined Phase 1 UI Redesign

**Feature Branch**: `008-ui-redesign-brand`

**Created**: 2026-12-20

**Status**: Draft

**Input**: User description: "Let's go with logo #1 and the new UI changes." (building on the finalized 10-loop UI critique, the user's hand-drawn Bhookh logo sketch, Logo #1 "Bowl Smile" selection from Round 2 logo exploration, and explicit Phase 1 streamlining feedback to remove the Welcome page and the filter options/bar)

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Instant Comparison Results With Appetizing, Unmistakable Visual Clarity (Priority: P1)

A hungry user opens Bhookh on a phone (`320px` to `412px` wide) or desktop computer, enters a dish or restaurant query, and immediately scans side-by-side Swiggy Food vs Zomato landed-price results inside a sleek, distraction-free interface wearing the new **Bowl Smile** brand identity. Within a glance, they can tell which platform is cheaper, by how much (including a playful food-equivalent cue when helpful), why it won in plain language, what each platform's rating and delivery time are, what coupon applies, and tap straight into the winning checkout cart—or share the deal with friends.

**Why this priority**: Delivering fast, accurate, joyful, and visually trustworthy price comparisons is the core purpose of Bhookh. The prior UI felt cramped on mobile, visually muted, and hid important price context.

**Independent Test**: Load a multi-restaurant comparison response on narrow phone (`320px` and `390px`), tablet (`768px`), and wide desktop (`1440px`) viewports in both light and dark themes; confirm zero overlapping text, clear winner identification, preserved brand identity for both platforms, accurate savings math, sortable ordering, and working checkout and share actions.

**Acceptance Scenarios**:

1. **Given** a user opens Bhookh, **When** the app loads, **Then** they land directly on the streamlined search-and-results interface featuring the **Bowl Smile** logo, address/account indicator, and search bar—with **no** Welcome landing page and **no** filter bar or filter options cluttering the header.
2. **Given** a comparison returns multiple restaurants where Swiggy wins one and Zomato wins another, **When** results render, **Then** each card preserves its platform's distinct visual identity (Swiggy warm orange vs Zomato red), displays a clear winner banner with exact rupee savings, percentage difference, and a playful food-equivalent hint where appropriate, shows a plain-language explanation of the top fee/coupon driver (noting any material offsetting cost), and displays both platforms' ratings and estimated delivery times on aligned rows.
3. **Given** a user views results on a narrow phone (`320px`–`412px`), **When** scanning any comparison card, **Then** platform options stack cleanly with generous horizontal room, zero horizontal page overflow, zero clipped badges, crisp dish dietary markers distinguishable by both shape and color (circle for veg, triangle for non-veg), and comfortably tappable action buttons.
4. **Given** a user views results on a wide screen (`768px`–`1440px+`), **When** scanning any comparison card, **Then** the interface expands cleanly into a balanced desktop layout with equal-height paired platform options whose checkout buttons align along the same horizontal baseline.
5. **Given** a user receives multiple restaurant results, **When** they tap a sort option (`Biggest savings`, `Lowest total`, or `Fastest ETA`), **Then** cards reorder immediately using exact numerical values and the sticky bottom quick-action verdict dock updates to match the top relevant deal.
6. **Given** a user scrolls past the top restaurant card, **When** a valid winning deal exists and no modal or text input is active, **Then** a compact sticky bottom verdict dock appears showing the winning platform, total, savings, and a one-tap checkout shortcut without covering the footer disclaimer or overflowing narrow phone widths.
7. **Given** a user taps `Share` on any comparison card, **When** sharing completes (or falls back to copying), **Then** a concise real-data-only deal summary is shared/copied accurately for winners, ties, incomplete carts, or single-platform availability, and a visible confirmation toast appears on screen regardless of scroll position.

---

### User Story 2 - Honest, Playful Live Comparison Progress (Priority: P1)

When a user submits a comparison request, the several-second wait feels reassuring, transparent, and fun instead of frozen. Both Swiggy and Zomato checking lanes animate in parallel and resolve independently the moment each platform finishes—regardless of order—with live elapsed time, calm slow-wait reassurance, rotating lighthearted status cues, and a clean cancel option.

**Why this priority**: Real-time price checks take several seconds; misleading or frozen progress makes users abandon the app or double-submit requests.

**Independent Test**: Simulate a live comparison where parsing completes first, Zomato finishes before Swiggy (or vice versa), one platform returns an unavailable status (closed, out of stock, not listed, sign-in needed, or temporary error), and verify both lanes reflect actual progress, slow-wait messaging appears cleanly, cancellation restores the prior view without losing the typed query, and identical duplicate submits are ignored.

**Acceptance Scenarios**:

1. **Given** a user submits a comparison query, **When** query parsing completes, **Then** both platform lanes enter an active checking state simultaneously rather than appearing idle sequentially.
2. **Given** both platforms are checking in parallel, **When** one platform completes before the other, **Then** only that completed lane immediately resolves to its true outcome (`Cart ready`, `Not listed`, `Closed now`, `Out of stock`, `Sign in needed`, or `Temp error`) while the other lane stays active until finished.
3. **Given** a comparison takes longer than usual, **When** elapsed time reaches 8 seconds (and 22 seconds), **Then** calm reassurance copy appears explaining peak-hour checks (and later noting the user can keep waiting or cancel), without forcibly terminating a healthy slow comparison.
4. **Given** a comparison is actively running, **When** the user taps `Cancel`, **Then** the request stops cleanly, the previous results view (or blank search state) returns, the user's typed query stays intact, and a brief confirmation toast appears.
5. **Given** a comparison is already running for the exact same query and address, **When** the user accidentally double-taps `Compare` or presses Enter again, **Then** the duplicate request is suppressed rather than restarting the live check, whereas submitting a *different* query cancels the prior run and starts the new one immediately.
6. **Given** the live comparison finishes with results, **When** results replace the progress view, **Then** layout-matched loading placeholders transition smoothly into the final cards with minimal jarring jump or blank flash.

---

### User Story 3 - Collector-Grade Itemized Receipt Breakdown (Priority: P2)

A user taps `Compare full bill` on any comparison card to see exactly *where* every rupee goes side-by-side—items, packaging, delivery (with `FREE` clearly highlighted), surge/rain fees, GST and platform fees, applied coupons with descriptions, nearby threshold upsell offers, and reconciled final totals—inside a clean modal on desktop or drag-to-dismiss bottom sheet on mobile.

**Why this priority**: Users only trust a savings headline when the itemized math visibly adds up to the paisa.

**Independent Test**: Open the itemized receipt for a restaurant with differing packaging, free vs paid delivery, surge fee, GST/platform fee, applied coupon, and nearby threshold offer across `320px` phone and desktop viewports; verify every column sums exactly to the displayed payable total with zero overflow, clear lower-cost row cues, and direct checkout buttons.

**Acceptance Scenarios**:

1. **Given** a user opens a comparison card's receipt, **When** the itemized breakdown displays, **Then** every fee line (`Items`, `Packaging`, `Delivery`, `Surge / Rain`, `GST & platform fee`, and `Coupon`) reconciles exactly to each platform's final payable total with zero rounding drift.
2. **Given** delivery is zero on a platform, **When** the delivery row renders, **Then** it displays a clear `FREE` badge; when packaging, surge, or platform fee is zero, it displays a subtle dash (`—`) to keep real charges scannable.
3. **Given** a platform charges a surge/rain fee or charges materially more (`₹10` or more higher) on a fee line than its rival, **When** the user inspects the receipt, **Then** that line is visibly flagged so hidden fees stand out immediately.
4. **Given** a nearby coupon threshold offer exists on a platform, **When** the receipt displays, **Then** the offer appears as a clear callout explaining how to unlock additional savings.
5. **Given** a user views the receipt on a `320px` phone, **When** monetary values include four-digit rupee figures, **Then** labels and amounts remain legible without horizontal clipping or column collisions, and a legend clarifies the lower-cost indicator.
6. **Given** a user opens the receipt on mobile, **When** they drag the handle downward past the dismiss threshold, tap the backdrop, press close, or press `Escape`, **Then** the sheet closes smoothly and restores keyboard focus and the exact prior scroll position.

---

### User Story 4 - Delivery Address & Account Control Center (Priority: P2)

A user taps the location/account indicator in the header (or an address-mismatch alert above results) to see live vs cached connection freshness, session expiry status, saved addresses for Swiggy and Zomato, reconnect guidance with one-tap copyable sign-in commands, and a quick way to align both platforms to the same delivery address.

**Why this priority**: Price comparisons are misleading if Swiggy prices Home while Zomato prices Office, or if a user's session silently expires.

**Independent Test**: Open the Delivery & Accounts dialog when one platform has an expiring token and the two platforms resolve different addresses; verify status badges, expiry countdown, copy-command toast appearing *above* the open dialog, address selection updates, mismatch warning resolution when aligned, and live status refresh.

**Acceptance Scenarios**:

1. **Given** Swiggy and Zomato resolved different addresses for the latest comparison, **When** results display, **Then** a prominent warning banner appears above results naming both labels and tapping it opens the Delivery & Accounts dialog directly.
2. **Given** the user opens Delivery & Accounts, **When** inspecting platform statuses, **Then** each platform shows a clear connection card with saved address count, freshness badge (`Live` vs `Cached`), human-readable token expiry status (highlighting expiring or expired sessions), and one-tap copyable sign-in commands when authentication is needed or expiring.
3. **Given** the user taps a copy command inside the open dialog, **When** text is copied, **Then** the button briefly confirms `Copied!` and any toast notification renders visibly *above* the open dialog rather than behind it.
4. **Given** the user taps a saved address option or the quick `Align both` action, **When** confirmed, **Then** the active selection updates immediately, the header label reflects the selection, and mismatch warnings clear appropriately for subsequent comparisons.
5. **Given** no platform accounts are currently connected, **When** the user opens Bhookh, **Then** a calm two-step onboarding card presents copyable sign-in commands and a direct `Check status` action right in place.

---

### User Story 5 - Joyful Bowl Smile Brand Identity & Inclusive Polish (Priority: P2)

The entire app embodies Bhookh's playful, appetizing **Bowl Smile** brand identity—inspired by the user's hand-drawn sketch where the two `oo` letters form cheerful hungry eyes above a steaming terracotta bowl grin with gentle saffron steam curls—adapted cleanly for headers, app icons, favicons, light and dark themes, keyboard navigation, screen readers, and extreme accessibility modes.

**Why this priority**: A memorable, warm, accessible identity makes users smile, trust the tool as an independent referee (not a clone of Swiggy or Zomato), and feel comfortable using it in any environment.

**Independent Test**: Inspect the brand mark, app icon, and theme surfaces in both light (`warm cream`) and dark (`warm obsidian`) modes, verify reduced-motion, reduced-transparency, and high-contrast modes, test keyboard navigation (including `/` or `⌘K`/`Ctrl+K` search shortcut and modal focus traps), and confirm screen readers announce completed comparison winners clearly.

**Acceptance Scenarios**:

1. **Given** the user views the app header, browser tab, or installed home-screen icon, **When** rendered in either light or dark theme, **Then** the **Bowl Smile** mark (`Bhookh` wordmark with expressive `oo` eyes over a terracotta steaming bowl smile and saffron steam curls) stays crisp, legible, and properly contrasted at small (`24px`–`28px`), medium (`56px`), and large app-icon sizes.
2. **Given** the user's device prefers dark mode or light mode, **When** Bhookh loads, **Then** the full app, theme bar color, brand ink, status badges, duel bars, coupon stubs, and subtle winner glows adapt automatically while meeting readable contrast standards (`>= 4.5:1` for normal text).
3. **Given** the user enables reduced motion, reduced transparency, or forced/high-contrast colors, **When** interacting with the app, **Then** blinking/steam/shimmer/reveal animations pause, frosted surfaces fall back cleanly to solid opaque surfaces, and active/selected/winner states remain clearly outlined.
4. **Given** a keyboard or screen-reader user interacts with Bhookh, **When** a comparison completes or a dialog opens, **Then** focus stays trapped inside open dialogs and returns to the trigger on close, search responds to `/` or `⌘K`/`Ctrl+K` outside text inputs, and a polite live announcement summarizes the comparison outcome and best deal.

---

### Edge Cases

- **Exact price tie (`₹0.00` difference):** Display a neutral tie verdict highlighting the faster ETA instead of inventing a winner; `Share` reports an exact tie rather than fake savings.
- **Incomplete cart / missing item on one or both platforms:** Suppress winner banner, hoist missing or out-of-stock items visibly above collapsed item lists (never hiding warnings inside a `+N more` toggle), and indicate partial comparison clearly in both cards and share text.
- **Variant or portion mismatch:** Surface both overall mismatch warnings and inline item-level mismatch tags prominently above collapsed rows.
- **Single-platform availability (other closed / not listed / out of stock / auth required / error):** Keep the available platform fully actionable with a calm, informative unavailable state for its rival—never a broken or alarming red wall.
- **Multi-item meal orders (3+ items):** Cap visible available dish lines per platform at 2 with an expandable `+N more items` control so cards stay scannable, while keeping all warnings/unavailable items visible above the fold.
- **Zero results / retryable error / network offline:** Show a clear offline banner integrated cleanly into the sticky header (never overlapping content), preserve the user's query on retryable errors with a one-tap retry, and offer calm guidance for zero-result queries.
- **Read-only refusal (order-placement request):** Display a calm informational banner reinforcing that Bhookh compares prices and opens carts without ever placing orders, while still presenting any returned price quotes.
- **Ultra-narrow phone (`320px`) and landscape notch devices:** Respect safe-area insets on all sides, prevent header/table/dock crowding, and never produce horizontal page scrolling.
- **Stale cached app shell after update:** Installed PWA users automatically receive the updated UI shell and brand assets without stale cached styling conflicts, while live price data is never served stale from offline cache.
- **Unsafe or malformed checkout links / monetary strings:** Only validated official Swiggy/Zomato checkout URLs appear as clickable links across cards, receipts, verdict dock, and shared summaries; exact decimal string parsing avoids floating-point drift (including negative zero and rounding carry cases).

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The app MUST adopt **Logo #1 — "Bowl Smile"** as Bhookh's primary brand identity across the navigation header, browser/app icon, install manifest, and light/dark themes, honoring the hand-drawn `Bh👀kh` concept with steaming terracotta bowl smile and saffron steam curls.
- **FR-002**: For Phase 1, the app MUST launch directly into the streamlined search-and-results experience across four core views/dialogs—**Results**, **Live Race**, **Itemized Receipt**, and **Delivery & Accounts**—and MUST NOT include a Welcome/onboarding landing page.
- **FR-003**: For Phase 1, the app header MUST NOT include a filter bar or filter options (`All / Veg / Non-veg`, `Budget cap`, or `Fast Delivery`); the header MUST contain only the brand identity, location/account control, search input with clear action, and `Compare` action (plus an offline banner when offline).
- **FR-004**: The app MUST use a single unified sticky header that adapts cleanly from a compact 2-row layout on phones (`320px`–`412px`) to a single-row layout on tablet/desktop (`768px+`), compacts smoothly on scroll without flickering or colliding with content, and respects device safe-area insets.
- **FR-005**: The app MUST provide full warm **Light** and warm **Dark** visual themes following system preference automatically, maintaining WCAG AA text contrast (`>= 4.5:1`) for all normal text, buttons, status pills, and brand badges in both themes.
- **FR-006**: Every comparison result card MUST preserve distinct Swiggy vs Zomato visual identity (even for the winner), display both platforms' ratings and ETAs on aligned rows, show exact final payable totals (with subtle visual de-emphasis of `.00` whole-rupee decimals while keeping copy/screen-reader values contiguous), show strikethrough pre-coupon totals strictly when a positive coupon discount applies, and display a proportional comparison bar distinguishable without relying solely on color.
- **FR-007**: For every clean win with complete carts on both platforms, the card MUST show a winner banner with exact savings, percentage difference, playful food-equivalent phrasing where helpful, and a deterministic plain-language key-edge explanation derived strictly from real cost differences (explicitly surfacing any opposing fee difference of `₹10` or more).
- **FR-008**: Coupon offers MUST be presented as distinct ticket-styled badges showing coupon code and brief description, with nearby threshold offers clearly surfaced when provided by a platform.
- **FR-009**: Multi-item platform listings MUST display at most 2 available dish rows initially with an expandable `+N more items` control, while ALWAYS displaying missing items, out-of-stock matched items, and variant mismatch warnings visibly above the fold; dish dietary markers MUST use FSSAI-style shapes (circle for veg, triangle for non-veg).
- **FR-010**: When multiple restaurants are returned, the app MUST display an interactive single-row scrollable sort bar (`Biggest savings`, `Lowest total`, `Fastest ETA`) that reorders cards accurately and updates the summary strip and sticky verdict dock.
- **FR-011**: The app MUST display a compact sticky bottom verdict dock whenever the user scrolls past the top winning card (and hide it while the top card is visible, any dialog is open, or a text input is focused), without covering page footers or overflowing narrow phone widths.
- **FR-012**: Each comparison card MUST include a `Share` action (using native sharing when available and clipboard copy with a visible confirmation toast otherwise) generating a concise real-data-only summary handling clean winners, ties, incomplete carts, and single-platform availability accurately.
- **FR-013**: During live comparison checks, the app MUST render an order-independent dual-lane race view that marks both platforms as actively checking immediately after query parsing completes, updates each lane independently as its real completion status arrives across all 6 platform statuses, shows elapsed time with calm slow-wait reassurance (at 8s and 22s), provides a working `Cancel` action that restores the prior view and preserves the typed query, and suppresses identical in-flight duplicate submissions while allowing immediate pivoting to a different query.
- **FR-014**: The Itemized Receipt dialog MUST reconcile every real cost component (`Items`, `Packaging`, `Delivery`, `Surge / Rain`, `GST & platform fee`, `Coupon`, and `To pay`) exactly using integer-paise decimal math with zero floating-point drift, highlight `FREE` delivery and surge/material fee differences (`>= ₹10`), show a lower-cost row legend, include nearby threshold offer tips, fit legibly down to `320px` width, and provide direct checkout buttons in a sticky footer.
- **FR-015**: The Delivery & Accounts dialog MUST show platform connection cards with `Live` vs `Cached` freshness, human-readable token expiry status, copyable sign-in commands with visible confirmation feedback (toast layered above open dialogs), clickable saved address selections, a manual status refresh action, and an `Align both` option when cross-platform addresses differ; when no platform is connected, a calm two-step onboarding card MUST appear in place.
- **FR-016**: Both dialogs (`Itemized Receipt` and `Delivery & Accounts`) MUST behave as smooth drag-to-dismiss bottom sheets on narrow screens (`< 640px`) and centered elevated modal dialogs on wider screens (`>= 640px`), preserving scroll position when opened/closed and enforcing keyboard focus trapping and restoration on `Escape`.
- **FR-017**: The app MUST display a cross-platform address mismatch alert above results whenever Swiggy and Zomato resolve different delivery addresses, opening Delivery & Accounts directly when tapped.
- **FR-018**: All monetary formatting and arithmetic MUST use exact decimal/integer-paise logic (handling empty values, negative zero normalization, and rounding carry propagation safely), preserving existing exported currency formatting behavior for downstream compatibility.
- **FR-019**: All checkout links across comparison cards, receipt footers, verdict dock, and shared summaries MUST only render validated official Swiggy/Zomato URLs; all external/API text MUST be rendered safely without injecting untrusted markup; Phase 1 MUST remain strictly read-only (never placing orders).
- **FR-020**: All interactive controls MUST provide comfortable touch targets (aiming for `40px`–`44px` minimum height on primary controls), readable text (`>= 12px` across UI labels and badges), keyboard focus indicators, search focus shortcuts (`/` or `⌘K`/`Ctrl+K` outside inputs), live-region winner announcements, and graceful support for reduced motion, reduced transparency, and high-contrast modes.
- **FR-021**: The PWA static shell cache MUST version cleanly so returning users immediately receive the updated UI and **Bowl Smile** assets, while live comparison and status requests always fetch fresh network data.
- **FR-022**: Existing backend behavior, streaming progress contracts, and read-only safety guarantees MUST remain unchanged; the UI MUST gracefully surface existing comparison details (per-platform completion status, parsed query summary, item availability, inline portion/variant mismatch notes, session expiry, live vs cached freshness, coupon descriptions, nearby threshold offers, and resolved delivery addresses per platform).

### Key Entities

- **Brand Identity ("Bowl Smile")**: The canonical Bhookh wordmark and compact app icon uniting the playful `oo` eyes with a steaming terracotta bowl grin and saffron steam curls, adapted for light/dark themes and small-to-large sizes.
- **Comparison Card**: A restaurant-level head-to-head view uniting canonical outlet details, winner verdict, plain-language key-edge explanation, proportional comparison bar, paired Swiggy/Zomato quotes, hoisted warnings, receipt trigger, and share action.
- **Platform Quote Lane**: One platform's status, rating, ETA, final payable total, pre-coupon strikethrough, coupon ticket, capped item list with FSSAI markers, missing/unavailable indicators, and validated checkout link.
- **Itemized Receipt**: Reconciled side-by-side breakdown of all fee lines, coupon discounts, surge/fee flags, nearby threshold offers, and direct checkout CTAs.
- **Live Race State**: Parallel, order-independent progress state tracking query parsing, each platform's independent completion outcome, elapsed wait timer, cancellation state, and duplicate-request key.
- **Account & Address Summary**: Connection health, cached vs live status, token expiry countdown, copyable authentication commands, saved address choices, and cross-platform address mismatch state.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Zero overlapping elements, clipped text, truncated monetary figures, or horizontal page scrolling occur at `320px`, `360px`, `390px`, `412px`, `768px`, and `1440px` widths across both light and dark themes.
- **SC-002**: A first-time user can identify the cheaper platform, exact rupee savings, and primary checkout button on a comparison result in under 2 seconds of visual scanning.
- **SC-003**: 100% of itemized receipt rows reconcile mathematically to each platform's displayed final payable total with zero rounding discrepancies.
- **SC-004**: 100% of interactive text, buttons, status pills, and brand badges meet WCAG AA contrast (`>= 4.5:1`) in both light and dark themes, and zero UI labels drop below `12px`.
- **SC-005**: 100% of live comparison progress transitions reflect actual parallel platform completion order accurately, with duplicate identical submissions prevented and cancellation restoring the prior view cleanly within 1 interaction.
- **SC-006**: The streamlined Phase 1 UI opens directly to search/results with zero Welcome screen and zero header filter bar, reclaiming vertical space so the primary comparison card and savings verdict appear comfortably above the fold on standard mobile viewports (`390×844`).
- **SC-007**: All existing automated project tests and static quality gates pass with zero regressions after implementation.

## Assumptions

- **No backend changes required:** All newly surfaced data (per-platform progress statuses, parsed query details, token expiry, cached flag, item availability, inline mismatch notes, coupon descriptions, nearby threshold offers, and resolved addresses per platform) already exists in the current web API responses.
- **Phase 1 deferred scope:** The **Welcome / Craving Launchpad** page and **header filter bar** (`All / Veg / Non-veg`, `Budget cap`, `Fast Delivery`) are intentionally excluded from this phase and may be revisited in a future iteration.
- **Offline font grace:** Enhanced editorial typography loads progressively when online and falls back seamlessly to crisp native system fonts offline without blocking initial paint or breaking offline mode.
- **Theme preference:** Automatic light/dark mode follows the user's OS preference without adding a manual theme-toggle control to the streamlined header.
- **Read-only Phase 1:** Checkout buttons only open official Swiggy/Zomato cart pages; order placement remains strictly out of scope.
- **Logo asset generation:** Matching browser favicon and installable app-icon assets will be derived directly from the approved **Bowl Smile** design during implementation.
