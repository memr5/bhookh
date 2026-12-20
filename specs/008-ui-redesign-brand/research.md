# Research & Technical Decisions: Bhookh Brand Identity & Streamlined Phase 1 UI Redesign

**Branch**: `008-ui-redesign-brand` | **Date**: 2026-12-20 | **Spec**: [spec.md](./spec.md)

No `NEEDS CLARIFICATION` blockers remain. This document records the concrete technical decisions made to deliver Logo #1 ("Bowl Smile") and the streamlined Phase 1 UI redesign with zero backend changes and zero new third-party dependencies.

## 1. Zero-Backend-Change Strategy & Existing API Surface

- **Decision**: Implement the entire redesign strictly within `src/bhookh/web/static/` (`index.html`, `styles.css`, `app.js`, `sw.js`, `manifest.webmanifest`, and `icons/*.png`) plus offline tests in `tests/`. Make **zero** modifications to `src/bhookh/web/app.py`, `models.py`, `streaming.py`, `cache.py`, or any core Python package.
- **Rationale**: Every data field referenced by the spec already exists in the current API payloads:
  - `POST /api/compare` SSE events (`CompareProgressEvent`) already carry `stage`, `message`, `platform`, `platform_status`, `result`, and `retryable`.
  - `ComparisonResult` already carries `query`, `resolved_address_label`, `resolved_addresses`, `comparisons`, `clarification_needed`, `clarification_question`, `read_only_refusal`, `partial_availability_notices`, and `disclaimer`.
  - `RestaurantComparison` already carries `canonical_restaurant_name`, `branch_locality`, `swiggy`, `zomato`, `cheaper_platform`, `savings_inr`, and `variant_mismatch_warnings`.
  - `PlatformQuote` already carries `status`, `rating`, `distance_km`, `eta_minutes`, `items` (with `is_veg`, `available`, `variant`, `variant_mismatch_note`), `missing_items`, `cost` (`item_subtotal_inr`, `packaging_fee_inr`, `delivery_fee_inr`, `surge_fee_inr`, `platform_fee_inr`, `taxes_gst_inr`, `coupon` with `code`/`discount_inr`/`description`, `final_payable_inr`, `nearby_threshold_offer`), `cart_url`, and `status_reason`.
  - `StatusResponse` already carries `platforms` (with `display_name`, `status`, `expires_at`, `saved_addresses_count`, `addresses`, `detail`, `login_command`), `any_connected`, `cached`, `last_refreshed_at`, and `refresh_warning`.
  - Static route `/icons/{filename:str}` in `src/bhookh/web/app.py` serves PNGs with `Cache-Control: public, max-age=86400`.
- **Alternatives considered**:
  - Adding an `/icons/favicon.svg` route in `app.py`: rejected because a `data:image/svg+xml` `<link rel="icon">` in `index.html` provides a crisp scalable Bowl Smile favicon with zero backend changes, while PNG icons (`icon-192.png`, `icon-512.png`, `apple-touch-icon.png`) cover home-screen install and Apple touch icons.
  - Adding a frontend build step (Vite/React/Tailwind): rejected per Constitution Principle I (Simplicity First) and existing repo architecture (feature `007-price-comparison-pwa` uses vanilla ES modules + single CSS file served directly by Starlette with zero Node toolchain required).

## 2. Exact Integer-Paise Monetary Arithmetic & Formatting

- **Decision**: Implement all frontend monetary parsing, addition, subtraction, percentage savings, and comparison math using integer paise (`BigInt` or safe integer cents parsed from decimal strings—never IEEE-754 floating point). Preserve the existing named export `export function formatINR(r)` in `src/bhookh/web/static/app.js` with exact Indian digit grouping (`₹1,23,456.78`) and handle negative zero normalization (`-0.00` -> `0.00`), empty/null inputs (`—`), and rounding carry propagation (`99.995` -> `100.00`). For display polish (de-emphasizing `.00` whole-rupee decimals), render a structured helper `renderPrice(raw)` that keeps the DOM text contiguous for copy-paste and screen readers (`₹365.00`) while styling `.price-frac-zero` subtly via `<span>`.
- **Rationale**: Strictly honors Constitution Principle III ("All monetary values must use exact decimal math, never float"), FR-014 (reconciled receipt rows with zero rounding drift), and FR-018 (preserving `formatINR()` export).
- **Alternatives considered**:
  - `Number(str).toFixed(2)`: rejected due to floating-point rounding drift and negative zero bugs.
  - Splitting integer and decimal with a space/hidden node: rejected because it degrades copy-paste and screen-reader announcements.

## 3. Logo #1 — "Bowl Smile" Brand Identity & Pure-Python Icon Generation

- **Decision**:
  - Render the **Bowl Smile** wordmark (`Bhookh` with expressive `oo` eyes above a steaming terracotta bowl grin and gentle saffron steam curls) as crisp, accessible inline SVG in `index.html` (with compact icon variant for header and larger variant for the subtle empty-state / onboarding context, adapting via CSS custom properties for light and dark themes).
  - Embed a matching compact **Bowl Smile** SVG as `<link rel="icon" type="image/svg+xml" href="data:image/svg+xml,...">`.
  - Regenerate `src/bhookh/web/static/icons/icon-192.png`, `icon-512.png`, and `apple-touch-icon.png` directly from the Bowl Smile geometry using a deterministic stdlib-only Python script (`struct` + `zlib` RGBA anti-aliased rasterizer—no Pillow/Cairo dependency required).
  - Update `manifest.webmanifest` `theme_color` and `background_color` plus `index.html` `<meta name="theme-color">` media queries (`prefers-color-scheme: light` and `dark`) to match the warm cream / warm obsidian brand palette.
- **Rationale**: Satisfies FR-001, FR-005, and SC-004 with crisp legibility at `24px`, `56px`, `192px`, and `512px`, while adding zero third-party dependencies.
- **Alternatives considered**:
  - Adding `pillow` or `cairosvg` to `pyproject.toml`: rejected per Constitution Dependency Discipline (unnecessary for generating 3 static icons).
  - Keeping old orange placeholder icons: rejected because returning/installed PWA users must see the new Bowl Smile brand identity everywhere.

## 4. Streamlined Phase 1 Layout & Single Unified Sticky Header

- **Decision**:
  - Remove the **Welcome / Craving Launchpad** (`#welcome-state` and example suggestion launchpad hero) and remove the **filter chip bar** (`#chip-veg`, `#chip-budget`, `#chip-fast`, `#budget-panel`) from Phase 1.
  - Replace the two separate sticky bars (`.top-bar` + `.search-section`) with a single unified sticky `<header class="site-header">` that:
    - Stacks cleanly into 2 compact rows on narrow phones (`< 768px`): Row 1 = Bowl Smile brand mark + address/status trigger pill; Row 2 = search input (with clear `×` button) + `Compare` button.
    - Expands into 1 balanced horizontal row on tablet/desktop (`>= 768px`).
    - Integrates the `#offline-banner` cleanly inside the sticky header flow so it never overlaps content.
    - Compacts smoothly on scroll via an `IntersectionObserver` sentinel / hysteresis threshold so scrolling never flickers.
    - Uses `env(safe-area-inset-*)` on all edges.
  - Always send default neutral `filters: { dietary: "any", max_budget_inr: null, fast_delivery: false }` to `POST /api/compare` so the backend contract remains unchanged.
  - Keep a minimal, quiet empty prompt directly under the header before the first search (plus recent searches when present, and the calm two-step onboarding card when `any_connected === false`) without bringing back a hero Welcome page.
- **Rationale**: Satisfies FR-002, FR-003, FR-004, and SC-006, reclaiming vertical space so comparison cards appear comfortably above the fold on `390×844` mobile viewports.
- **Alternatives considered**:
  - Hiding filter chips behind a toggle: rejected because the user explicitly asked to remove filter options/bar in Phase 1.
  - Separate `position: sticky` bars with hardcoded `top: 55px`: rejected because hardcoded pixel offsets break when font scaling, safe-area insets, or offline banners change header height.

## 5. Order-Independent Parallel Live Race State Machine

- **Decision**: Track live progress with an explicit client-side state object `{ runKey, status, parsedSummary, lanes: { swiggy: laneState, zomato: laneState }, startedAt, timerId, abortCtrl, previousSnapshot }`:
  - Immediately on `parsing` completion (or when `checking_swiggy` / `checking_zomato` begins without waiting sequentially), mark **both** platform lanes as `checking`.
  - When an SSE `progress` event arrives with `platform` + `platform_status`, update **only** that platform's lane to its mapped terminal label (`Cart ready`, `Not listed`, `Closed now`, `Out of stock`, `Sign in needed`, `Temp error`) while leaving the other lane `checking`.
  - Run a lightweight 1-second interval timer (cleaned up on completion/error/cancel) displaying live elapsed seconds, switching reassurance copy at `8s` (peak-hour note) and `22s` (keep waiting or cancel), and rotating lighthearted culinary status cues (disabled/static under `prefers-reduced-motion`).
  - Suppress duplicate in-flight submissions when `runKey === activeRunKey` (same trimmed lowercase query + active address). If a *different* query is submitted, abort the prior run immediately and start the new one.
  - On `Cancel`, abort the request, clear timers, restore `previousSnapshot` (prior results or idle state), preserve the typed query in `#query-input`, and display a confirmation toast.
- **Rationale**: Satisfies FR-013, User Story 2, and SC-005 cleanly without modifying backend streaming.
- **Alternatives considered**:
  - Reusing the linear 4-step `.stepper`: rejected because it falsely implies Swiggy must finish before Zomato starts.

## 6. Responsive Theme Tokens, Dialogs (Bottom Sheet ↔ Modal), and Toast Layering

- **Decision**:
  - Define semantic CSS custom properties for warm cream light mode (`:root`) and warm obsidian dark mode (`@media (prefers-color-scheme: dark)`), maintaining WCAG AA (`>= 4.5:1`) contrast for all normal text, badges, buttons, and platform tags (Swiggy warm orange `#FC8019` / accessible dark orange ink; Zomato red `#E23744` / accessible deep red ink; terracotta bowl accent; saffron steam accent; neutral referee winner emerald).
  - Use progressive font loading (`system-ui` fallback immediately, optional non-blocking Google Fonts stylesheet or pure refined system stack—we will use a crisp system-first editorial stack with zero blocking external requests so offline PWA mode and strict privacy/speed remain unaffected).
  - Implement both dialogs (**Itemized Receipt** and **Delivery & Accounts**) as a single accessible sheet/modal controller:
    - `< 640px`: bottom sheet with touch drag-to-dismiss handle (vertical pointer drag exceeding threshold dismisses smoothly).
    - `>= 640px`: centered elevated modal dialog.
    - Focus trap inside active dialog, restore focus to trigger element on close, `Escape` closes, lock body scroll while preserving exact `window.scrollY` on close.
  - Render toast notifications in a top-level `#toast-region` positioned at a `z-index` strictly above open dialogs/sheets so `Copied!` confirmations inside Delivery & Accounts are always visible.
  - Support `prefers-reduced-motion: reduce`, `prefers-reduced-transparency: reduce`, and `forced-colors: active` / `prefers-contrast: more`.
- **Rationale**: Satisfies FR-005, FR-015, FR-016, FR-020, and SC-004 cleanly with zero library overhead.
- **Alternatives considered**:
  - Separate DOM markup for mobile sheets and desktop modals: rejected as duplicated state and harder accessibility testing.
  - Blocking `<link href="https://fonts.googleapis.com/...">`: rejected because offline mode and local fast paint should never stall on external CDNs.

## 7. Security, URL Validation & Read-Only Safety

- **Decision**:
  - Tighten `safeUrl(platform, raw)` in `app.js` to mirror backend `validate_platform_cart_url()` in `src/bhookh/models/comparison.py`: allow only `https:` URLs on official hosts (`swiggy.com`, `swiggy.onelink.me` for Swiggy; `zomato.com`, `zoma.to`, `zomato.onelink.me` for Zomato, including subdomains) or the platform's official app deep-link scheme (`swiggy:` / `zomato:` with non-empty host/path). Reject all other schemes (`javascript:`, `data:`, `http:`), whitespace-containing strings, or foreign hosts.
  - Keep all DOM rendering strictly via `document.createElement` and `textContent` (zero `innerHTML` with API/user strings).
  - Bump Service Worker cache name from `bhookh-shell-v1` to `bhookh-shell-v2` in `src/bhookh/web/static/sw.js` while keeping `/api/*` and cross-origin requests strictly network-only.
- **Rationale**: Satisfies FR-019, FR-021, and Constitution Principle III (Strict Read-Only Safety).
- **Alternatives considered**:
  - Allowing generic `http:`/`https:` URLs as the old `safeUrl()` did: rejected because FR-019 explicitly requires validating official Swiggy/Zomato checkout URLs only.

## 8. Deterministic Offline Testing Strategy

- **Decision**:
  - Keep all existing pytest unit/contract/integration tests passing untouched.
  - Add static/contract tests in `tests/contract/test_web_ui.py` verifying:
    - HTML structure omits `#welcome-state`, `#chip-veg`, `#chip-budget`, `#chip-fast`, and `#budget-panel`, and includes the Bowl Smile SVG mark, unified sticky header, sort bar container, verdict dock, toast region, live-region announcer, and both dialog containers.
    - `sw.js` bumps cache version beyond `bhookh-shell-v1` and keeps `/api/` network-only.
    - `manifest.webmanifest` defines updated brand theme/background colors and valid icon entries whose PNG files exist and are valid PNG headers at `192×192`, `512×512`, and `180×180` (`apple-touch-icon.png`).
    - `app.js` preserves `export function formatINR` and contains zero unsafe `innerHTML` sinks or `http:` cart-link acceptance.
  - Check WCAG contrast ratios and pure integer-paise math edge cases deterministically in Python/Node (if Node is absent, verify JS syntax/logic or keep test harness strictly Python-based via `pytest` so CI never requires Node).
- **Rationale**: Node is not installed in this environment (`/usr/bin/python3` is present; `pyproject.toml` is pure Python). Keeping automated tests in `pytest` honors Constitution Principle V (fast, deterministic, offline-safe tests) while we can also perform visual/interactive verification directly in a browser when implementing.
