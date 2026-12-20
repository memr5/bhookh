# Feature Specification: Mobile-First Price Comparison Web App

**Feature Branch**: `007-price-comparison-pwa`

**Created**: 2026-12-20

**Status**: Draft

**Input**: User description: "Mobile-first installable web app (PWA) for comparing food delivery prices across Swiggy Food and Zomato, backed by the existing comparison engine and launchable for fast desktop browser testing and iPhone Home Screen use, inspired by Swiggy's UI/UX."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Search & Compare Food Prices Visually (Priority: P1)

As a diner comparing lunch or dinner options, I want to open the app on my desktop browser or iPhone, type a natural-language craving or restaurant order (with optional quick filters like vegetarian, budget cap, or fast delivery), watch live progress while both platforms are checked, and see side-by-side comparison cards with the cheapest total highlighted and direct cart links so I can immediately pick the better deal and finish checkout in the chosen app.

**Why this priority**: This is the core end-to-end value proposition replacing manual command-line queries with a fast, visual, Swiggy-inspired mobile experience.

**Independent Test**: Start the local web app with valid platform connections (or deterministic mock responses), enter a food query on the home screen, observe step-by-step loading progress and placeholder cards, verify ranked comparison cards appear with accurate payable totals, winner badge, savings amount, itemized bill drawer, disclaimer, and cart action buttons.

**Acceptance Scenarios**:

1. **Given** the app is open on a desktop browser or iPhone viewport, **When** the user submits `"Chicken Biryani from Meghana Foods"`, **Then** the screen immediately displays placeholder loading cards and live progress updates reflecting each stage (understanding the query, checking Swiggy Food and Zomato in parallel, and comparing final totals).
2. **Given** both Swiggy Food and Zomato return complete comparable quotes, **When** results arrive, **Then** each restaurant card displays both platform names, delivery time estimates, ratings, veg/non-veg indicators, final payable totals, a clear winner indicator with exact savings in INR, and a prominent button to open each platform's cart.
3. **Given** a comparison card is displayed, **When** the user taps to inspect the bill breakdown, **Then** an expandable bottom-sheet drawer shows the itemized landed cost for each platform: item subtotal, packaging fee, delivery fee, surge fee (when present), platform fee, taxes/GST, applied coupon code and discount, nearby higher-value offer note (when present), and final payable total.
4. **Given** a user taps a quick filter chip (such as Veg, under a budget, or Fast Delivery) before searching, **When** they submit their query, **Then** the selected filter constraints are reflected in the submitted comparison request.
5. **Given** results are displayed, **When** the user reviews the comparison screen, **Then** a live point-in-time estimate disclaimer noting read-only behavior is clearly visible.

---

### User Story 2 - Handle Ambiguous Queries, Safety Refusals & Partial Failures (Priority: P2)

As a user running real-world comparisons, I want clear inline guidance whenever my query needs clarification, whenever I accidentally ask the app to place an order, or whenever one platform has missing items, portion mismatches, expired sign-in, closed status, or errors—so I never get stuck or misled by an inaccurate winner.

**Why this priority**: Real food-delivery lookups frequently encounter ambiguous dish names, variant differences (such as Half vs Full), out-of-stock items, or single-platform outages; graceful handling builds trust and protects the read-only safety guarantee.

**Independent Test**: Trigger each non-standard outcome independently (ambiguous query, order attempt, variant mismatch, missing item, single-platform outage, expired auth) and verify the UI renders the exact expected banner, warning, follow-up prompt, or fallback action without losing the healthy platform's quote.

**Acceptance Scenarios**:

1. **Given** a comparison returns a clarification request, **When** the result renders, **Then** the app displays an inline follow-up card containing the question and an input field that carries forward the prior query context when the user replies.
2. **Given** the user submits a request attempting to place an order or pay, **When** the result renders, **Then** the app displays a clear read-only safety banner explaining that ordering and payment are not performed and compared items remain in the app carts for manual checkout.
3. **Given** Swiggy Food and Zomato match different portion sizes or variants for the same requested item, **When** the comparison card renders, **Then** an explicit amber warning highlights the exact difference so the user does not mistake a portion difference for real savings.
4. **Given** one platform is unavailable (not listed, closed, out of stock, errored, or requires sign-in), **When** the comparison renders, **Then** the healthy platform's quote and cart button remain visible alongside the unavailable platform's status reason—and if sign-in is required, the message includes guidance to re-authenticate via the existing command-line login tool.
5. **Given** a platform quote does not provide a valid direct cart link, **When** the card renders, **Then** that platform's button indicates that the cart link is unavailable and advises opening the app manually rather than showing a broken link.
6. **Given** one platform is missing a requested item in a multi-item order or both totals are equal, **When** the card renders, **Then** no misleading winner badge is shown (or a tie state is shown clearly).

---

### User Story 3 - Delivery Address Switcher & Connection Status (Priority: P2)

As a single-user owner with multiple saved addresses (such as Home and Work), I want a sticky delivery address selector at the top of the app and a clear view of whether Swiggy Food and Zomato are connected—without hammering either platform on every search or page refresh.

**Why this priority**: Price comparisons depend heavily on the selected delivery address (distance, delivery fees, surge, and restaurant availability), while unnecessary status checks risk hitting platform rate limits.

**Independent Test**: Load the app, verify connection status and saved addresses appear once and remain cached across subsequent searches, switch the active delivery address, submit a search, confirm the selected address override is used, and trigger a manual Refresh to re-fetch live status and addresses.

**Acceptance Scenarios**:

1. **Given** the user opens the app, **When** saved addresses and connection status are loaded, **Then** the top bar displays the active delivery address (or platform default indicator) and connection status badges for Swiggy Food and Zomato.
2. **Given** saved addresses are already loaded for the current server session, **When** the user submits multiple comparisons or navigates back to the home view, **Then** the app reuses cached address and status data instead of re-querying the platforms automatically.
3. **Given** the user taps the Refresh control inside the address/status sheet, **When** the refresh completes, **Then** fresh connection status and saved delivery addresses replace the cached values (or a clear rate-limit/error notice is shown without wiping previously useful guidance).
4. **Given** the user selects a saved address or enters a custom address selector (label, building/society name, street substring, or address identifier), **When** they run a comparison, **Then** the selected address is applied to the comparison and displayed in the resolved address header.
5. **Given** either platform's connection is expired or not configured, **When** the user opens the status view, **Then** they see clear instructions to complete sign-in via the existing command-line login tool (no in-app OAuth login form in this milestone).

---

### User Story 4 - Recent Searches & Quick Re-Runs (Priority: P3)

As a repeat user who frequently compares the same meals, I want my recent searches and quick filter presets remembered on my device so I can re-run a comparison with one tap and keep things uncluttered.

**Why this priority**: Instant one-tap repeat searches make the app feel snappy and personal without introducing server-side storage or accounts.

**Independent Test**: Run a few searches with filters, reload the browser tab, confirm recent searches and presets appear in the search view, tap one to re-run it immediately, and verify clearing history removes them from that device.

**Acceptance Scenarios**:

1. **Given** the user runs a comparison query, **When** the query is submitted, **Then** it is saved to the device's recent searches list (deduplicated and capped to a reasonable recent count).
2. **Given** recent searches exist on the device, **When** the user opens the home screen or focuses the search bar, **Then** recent search chips and saved filter presets are visible and tapping one immediately executes the comparison.
3. **Given** the user clears their recent searches, **When** the page reloads, **Then** the recent searches list stays empty.

---

### User Story 5 - Desktop Preview & iPhone Home Screen Installation (Priority: P3)

As the app owner developing on a PC and using it on an iPhone, I want to launch the web app from a single command for instant desktop browser testing in a phone-proportioned layout, optionally expose it to my local or private network for iPhone testing, and install it to my iPhone Home Screen with a polished app-like chrome.

**Why this priority**: Fast desktop iteration dramatically speeds up testing, while iPhone Home Screen installability fulfills the long-term mobile usage goal without maintaining a separate native iOS codebase.

**Independent Test**: Launch the app with default settings and confirm it is reachable locally in a desktop browser with a centered phone-width layout; launch with explicit host and port options and verify it binds as requested; inspect mobile viewport sizing, safe-area spacing, app icon/title metadata, and offline handling for static shell resources.

**Acceptance Scenarios**:

1. **Given** the user starts the web app with default options, **When** they open it in a desktop browser, **Then** the interface renders in a centered phone-width shell with a warm light backdrop, full interactive capability, and no extra app login prompt.
2. **Given** the user starts the web app with custom host and port options, **When** they open the resulting URL from an iPhone on the same local or private network, **Then** the interface adapts edge-to-edge to the mobile screen including safe-area spacing for notches and home indicators.
3. **Given** the app is accessed over a secure context on iPhone Safari, **When** the user adds it to their Home Screen, **Then** it launches with its own name, icon, standalone app chrome, and cached static interface shell—while never serving stale cached live food prices when offline.

---

### Edge Cases

- **Empty or whitespace-only query**: Submission is prevented inline with a clear prompt rather than calling the comparison engine.
- **Zero authenticated platforms**: The app displays a prominent setup notice explaining that neither Swiggy Food nor Zomato is connected and instructs the user to run the existing CLI login flow.
- **Comparison timeout, network interruption, or mid-stream error**: Live progress cleanly stops, loading skeletons dismiss, and a retryable error message appears with the user's original query preserved in the input.
- **Double submission / rapid re-search**: Starting a new comparison while one is in progress disables duplicate submissions (or cancels the previous display stream cleanly) so stale results never overwrite newer ones.
- **Single-platform rate limit during address refresh**: Shows a clear wait/retry notice and preserves cached state rather than crashing the page.
- **Long restaurant/dish names and multi-item meals**: Item lists, variant warnings, and bill breakdowns wrap and scroll gracefully inside the phone-width card and bottom-sheet drawer without horizontal overflow.
- **Deep links on desktop vs iPhone**: Valid platform cart links open cleanly without breaking the current comparison screen; when a platform only provides an app-scheme link or no link at all, the user still sees full price details and clear manual-open guidance.
- **Offline device state**: If the user opens the installed app while offline, the app shell loads and displays a clear "You are offline — live prices require an internet connection" message rather than showing stale prices as current.
- **Machine-readable access**: Underlying comparison and status operations expose clean structured outputs so automated tests and potential future clients can consume the same data reliably without parsing HTML.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST provide a mobile-first, Swiggy-inspired web interface launchable via the existing command-line tool (defaulting to local-only access, with configurable host and port options for local/private network testing).
- **FR-002**: System MUST render in a centered phone-width layout on desktop browsers and full-width edge-to-edge on mobile screens, respecting mobile safe-area insets.
- **FR-003**: System MUST present a warm light-themed visual hierarchy inspired by Swiggy, with distinct orange visual accents for Swiggy Food, red visual accents for Zomato, veg/non-veg indicators, rounded restaurant cards, and clear green savings highlights.
- **FR-004**: Users MUST be able to submit natural-language food comparison queries (specific dish, craving discovery, or multi-item meal) from a prominent search bar, optionally combined with quick filter chips (e.g., Veg, budget cap, Fast Delivery).
- **FR-005**: System MUST stream real-time step-by-step progress updates during each comparison (query parsing, parallel Swiggy Food and Zomato checks, and final comparison synthesis) accompanied by placeholder loading cards.
- **FR-006**: System MUST display ranked restaurant comparison cards showing platform quotes side-by-side, including restaurant/branch name, rating, ETA, matched items with quantities/variants, final payable total, winner highlight with exact savings in INR when comparable, and direct cart action buttons.
- **FR-007**: Users MUST be able to open an expandable bottom-sheet bill breakdown drawer for any comparison card displaying item subtotal, packaging fee, delivery fee, surge fee (when non-zero/reported), platform fee, taxes/GST, applied coupon code and discount, nearby higher-value offer note (when available), and final payable total for each platform.
- **FR-008**: System MUST display exact backend-computed monetary values formatted in INR (`₹`) without performing client-side floating-point recalculations of totals or savings.
- **FR-009**: System MUST handle and visually distinguish all comparison outcomes: available paired comparison, tie, missing items (suppressing misleading winner badges), variant/portion mismatch warnings, single-platform partial availability (not listed, closed, out of stock, requires sign-in, or platform error), clarification requests, and Phase 1 read-only order-attempt refusals.
- **FR-010**: When a comparison requires clarification, the system MUST display an inline follow-up prompt that retains prior query context when the user submits their clarifying answer.
- **FR-011**: System MUST validate and surface direct cart links only when provided as valid by the comparison engine; otherwise it MUST clearly inform the user that no direct cart link is available for manual checkout.
- **FR-012**: System MUST always remain strictly read-only: no order placement, checkout submission, payment/UPI initiation, or address/account mutation controls may exist anywhere in the interface, and a live point-in-time estimate disclaimer MUST accompany comparison results.
- **FR-013**: System MUST display Swiggy Food and Zomato connection status and saved delivery addresses by reusing the existing single-user local authentication store, loading status/addresses once on initial load (or on demand) and caching them in memory with a manual Refresh control to minimize live platform requests.
- **FR-014**: Users MUST be able to switch the active delivery address from saved platform addresses or enter a custom address selector (label, building/society name, street substring, or ID), and the selected selector MUST be forwarded to subsequent comparisons.
- **FR-015**: System MUST NOT add in-app OAuth login or account-creation flows in this milestone; when authentication is missing or expired, it MUST display clear guidance pointing to the existing CLI login command.
- **FR-016**: System MUST remember recent searches and user-selected filter presets on the user's device (without requiring a server-side database), allowing one-tap re-run and manual clearing.
- **FR-017**: System MUST support installation to an iPhone Home Screen (app metadata, icon, standalone launch experience) and cache only static app-shell assets offline—never caching live price comparison responses as current data.
- **FR-018**: System MUST expose clean, structured machine-readable interfaces for running comparisons (including progress streaming), reading cached status/addresses, and manually refreshing status/addresses, reusing the core domain models and keeping core backend packages free of web-layer dependencies.
- **FR-019**: System MUST NOT log, expose in web responses, or transmit OAuth tokens or LLM API keys to the client browser.
- **FR-020**: System MUST operate without an extra web app login or passcode gate in this milestone, relying on local-only default binding for safety.

### Key Entities

- **Comparison Session Request**: A user-submitted query containing the natural-language food request, optional active filter constraints, optional delivery address selector, and optional prior clarification context.
- **Comparison Progress Event**: A transient real-time status milestone emitted while a comparison runs (parsing query, checking Swiggy Food, checking Zomato, synthesizing comparison, completed, or failed).
- **Comparison Result**: The structured outcome of a comparison including parsed query, resolved address label(s), ranked paired restaurant comparisons, optional clarification question, optional read-only refusal notice, partial-availability notices, and mandatory disclaimer.
- **Restaurant Comparison & Platform Quote**: Paired Swiggy Food and Zomato quotes for a restaurant, containing status, metadata (branch, rating, distance, ETA), matched items, missing items, itemized landed cost breakdown, validated cart URL, winner/savings calculation, and variant mismatch warnings.
- **Platform Connection & Saved Address Cache**: In-memory snapshot of Swiggy Food and Zomato authentication health and saved delivery locations with a timestamp indicating when it was last refreshed.
- **Recent Search Entry**: On-device record of a previously submitted food query and associated quick-filter preset for instant replay.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Users can launch the app with a single command and complete a full visual price comparison in a desktop browser in under 30 seconds end-to-end (including user input and review), with zero command-line flags required beyond starting the server.
- **SC-002**: Users receive visual feedback (placeholder cards and initial progress step) within 500 milliseconds of submitting a search query.
- **SC-003**: 100% of itemized bill fields, coupon discounts, variant warnings, savings amounts, and cart links displayed in the UI match the backend comparison output exactly, with zero rounding discrepancies.
- **SC-004**: 100% of non-happy-path states (ambiguous query clarification, read-only order refusal, single-platform failure, missing item tie-suppression, expired auth, missing cart URL) render clear, actionable UI feedback without crashing or losing healthy platform data.
- **SC-005**: Running 5 consecutive comparisons without tapping Refresh triggers zero additional redundant saved-address/auth status fetches to Swiggy Food or Zomato.
- **SC-006**: The interface renders with zero horizontal overflow across both a standard desktop browser viewport (within its centered mobile shell) and mobile viewports (375px to 430px wide), and passes standard installability checks for Home Screen launch when served over a secure connection.
- **SC-007**: Zero OAuth tokens, refresh tokens, or LLM API keys appear anywhere in browser responses, page markup, client storage, or error messages.
- **SC-008**: One-tap re-run from recent searches restores the query and triggers a fresh live comparison in a single interaction.

## Assumptions

- The feature is built for a single personal user running the server on their own machine and accessing it from a desktop browser or their iPhone (over local Wi-Fi or a private network such as Tailscale).
- Full iPhone Safari Home Screen offline app-shell installability requires HTTPS (e.g., via a private-network HTTPS proxy or local TLS setup); plain HTTP on localhost works immediately for desktop browser testing, and plain HTTP on a local LAN IP allows functional mobile testing without standalone caching.
- Existing CLI authentication (`bhookh auth login`, `bhookh auth status`, `bhookh auth refresh`) remains the sole mechanism for completing Swiggy Food and Zomato OAuth flows during this milestone.
- Live comparison latency is dominated by external LLM and MCP server calls (typically 5–20 seconds); progress updates improve perceived responsiveness without altering upstream latency.
- Existing core packages remain strictly UI-agnostic and unchanged in read-only safety guarantees; any new web-layer dependencies will be explicitly justified during `/speckit-plan`.
- No server-side comparison history database, user accounts, push notifications, or in-app order checkout are included in this milestone.
