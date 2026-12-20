---

description: "Actionable, dependency-ordered task list for 008-ui-redesign-brand"
---

# Tasks: Bhookh Brand Identity & Streamlined Phase 1 UI Redesign

**Input**: Design documents from `specs/008-ui-redesign-brand/`

**Prerequisites**: [plan.md](./plan.md), [spec.md](./spec.md), [research.md](./research.md), [data-model.md](./data-model.md), [contracts/ui-contracts.md](./contracts/ui-contracts.md), [quickstart.md](./quickstart.md)

**Tests**: Test-first tasks are included per Constitution Principle V (`tests/contract/test_web_ui.py`), keeping all automated tests fast, deterministic, and offline-safe with zero Node.js dependency.

**Organization**: Tasks are grouped by user story priority (P1 → P2) so each story is independently testable and MVP scope (Phase 1 + Phase 2 + Phase 3) ships first.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: User story label (`[US1]`–`[US5]`) for user-story phases only
- Every task cites exact file paths and canonical `data-model.md` entities/fields where constrained.

---

## Phase 1: Setup (Brand Assets & PWA Versioning)

**Purpose**: Confirm baseline tests pass and update static Bowl Smile brand assets and PWA caching metadata with zero backend changes.

- [X] T001 Run existing backend/contract suite (`uv run pytest tests/contract/test_web_api.py tests/unit/test_web_models.py tests/unit/test_web_streaming.py tests/unit/test_web_cache.py`) to confirm clean baseline before editing static assets
- [X] T002 [P] Regenerate Bowl Smile PNG icons (`192×192`, `512×512`, `180×180`) in `src/bhookh/web/static/icons/icon-192.png`, `src/bhookh/web/static/icons/icon-512.png`, and `src/bhookh/web/static/icons/apple-touch-icon.png` using a stdlib-only Python rasterizer (`struct` + `zlib`) matching `data-model.md` Brand Identity (`--bg-page`, `--brand-bowl`, `--brand-steam`)
- [X] T003 [P] Update `src/bhookh/web/static/manifest.webmanifest` with `name`/`short_name` `"Bhookh"`, `theme_color` `"#FAF6F0"`, `background_color` `"#FAF6F0"`, and verified icon entries per `contracts/ui-contracts.md`
- [X] T004 [P] Bump `CACHE_NAME` from `"bhookh-shell-v1"` to `"bhookh-shell-v2"` in `src/bhookh/web/static/sw.js` while keeping `/api/*` and cross-origin requests strictly network-only per `contracts/ui-contracts.md`

---

## Phase 2: Foundational (TDD Contracts, Shell, Tokens & Core Utilities)

**Purpose**: Establish failing offline UI contract tests, the streamlined Phase 1 HTML shell, warm light/dark CSS tokens, and shared JS primitives that all user stories build upon.

**⚠️ CRITICAL**: Complete Phase 2 before starting User Stories 1–5.

- [X] T005 Write failing offline UI contract tests in `tests/contract/test_web_ui.py` verifying: Phase 1 omits `#welcome-state`, `#chip-veg`, `#chip-budget`, `#chip-fast`, and `#budget-panel`; includes Bowl Smile inline SVG, `data:image/svg+xml` favicon, dual `prefers-color-scheme` theme-color meta tags, unified sticky header, `#offline-banner`, `#sort-bar`, `#verdict-dock`, `#toast-region`, `#sr-announcer`, and both dialog shells; `app.js` exports `formatINR` with no `innerHTML` sinks; `sw.js` uses `bhookh-shell-v2` and keeps `/api/` network-only; `manifest.webmanifest` and PNG icon headers/dimensions (`192×192`, `512×512`, `180×180`) match spec
- [X] T006 Rebuild `src/bhookh/web/static/index.html` with the streamlined Phase 1 DOM contract (`contracts/ui-contracts.md`): inline Bowl Smile SVG wordmark, `data:image/svg+xml` favicon, light/dark `theme-color` meta tags, unified sticky `<header class="site-header">` with integrated `#offline-banner`, `#address-trigger`, `#search-form` (`#query-input`, `#query-clear`, `#search-submit`), `#zero-auth-notice`, `#recent-section`, `#address-mismatch-banner`, `#sort-bar`, `#progress-section` (dual-lane Live Race), `#skeleton-section`, `#results-section`, `#verdict-dock`, `#toast-region`, `#sr-announcer`, `#bill-sheet`, and `#address-sheet` — strictly excluding `#welcome-state` and header filter bar
- [X] T007 Implement warm cream light and warm obsidian dark CSS tokens (`data-model.md` Brand Identity), typography, safe-area insets, unified sticky header (`< 768px` 2-row ↔ `>= 768px` 1-row), and accessibility media queries (`prefers-reduced-motion`, `prefers-reduced-transparency`, `forced-colors`) in `src/bhookh/web/static/styles.css`
- [X] T008 Implement shared client utilities in `src/bhookh/web/static/app.js`: exact integer-paise `MoneyPaise` (`data-model.md` `MoneyPaise.paise`, `MoneyPaise.formatted`, `MoneyPaise.isZero`, `MoneyPaise.isPositive`) preserving `export function formatINR(raw)` plus contiguous `renderPrice(raw)`; strict `safeCartUrl(platform, raw)` matching `contracts/ui-contracts.md`; safe `el()` DOM builder (zero `innerHTML`); `#toast-region` controller layered above open dialogs; `#sr-announcer` helper; and unified dialog controller (drag-to-dismiss bottom sheet `< 640px`, centered modal `>= 640px`, focus trap, `Escape`, scroll preservation)

**Checkpoint**: Foundation ready — `uv run pytest tests/contract/test_web_ui.py` reflects foundational shell, brand, and security contracts passing.

---

## Phase 3: User Story 1 - Instant Comparison Results With Appetizing, Unmistakable Visual Clarity (Priority: P1) 🎯 MVP

**Goal**: Deliver unmistakable, balanced side-by-side Swiggy vs Zomato comparison cards with exact savings, key-edge explanation, sorting, sticky verdict dock, and real-data-only sharing inside the streamlined Phase 1 layout.

**Independent Test**: Load multi-restaurant comparisons (clean winner, tie, incomplete cart, single-platform) at `320px`, `390px`, `768px`, and `1440px` in light and dark modes; verify zero overflow, clear winner identification, instant sorting, sticky verdict dock updates, validated checkout links, and `Share` toast feedback.

- [X] T009 [P] [US1] Extend `tests/contract/test_web_ui.py` with assertions for `ComparisonCardVM` elements, `#sort-bar` options (`Biggest savings`, `Lowest total`, `Fastest ETA`), `#verdict-dock`, `Share` button wiring, FSSAI markers, and strict Swiggy/Zomato checkout URL guards (`swiggy.com`, `swiggy.onelink.me`, `swiggy:`, `zomato.com`, `zoma.to`, `zomato.onelink.me`, `zomato:`)
- [X] T010 [US1] Implement `ComparisonCardVM` builder and renderer in `src/bhookh/web/static/app.js` referencing `data-model.md` (`ComparisonCardVM.outcome`, `winnerPlatform`, `savingsPaise`, `savingsPct`, `foodEquivHint`, `keyEdgeText`, `duelShare`, `hoistedWarnings`, `sortKeys`): preserved Swiggy/Zomato identities, aligned rating/ETA rows, strikethrough pre-coupon totals strictly when discount > 0, coupon ticket badges, FSSAI circle/triangle dietary markers, capped 2-item list with `+N more items`, hoisted warnings/missing items, and neutral `CompareFilters` on outbound `POST /api/compare`
- [X] T011 [US1] Implement interactive `#sort-bar` reordering (`Biggest savings`, `Lowest total`, `Fastest ETA`), `IntersectionObserver`-driven sticky `#verdict-dock` (hidden when top card visible, dialog open, or input focused), and real-data-only `Share` action (native `navigator.share` with clipboard fallback and toast) in `src/bhookh/web/static/app.js`
- [X] T012 [US1] Style comparison cards, winner/tie/incomplete banners, proportional duel bar (non-color-only cue), coupon tickets, FSSAI markers, `#sort-bar`, and sticky `#verdict-dock` across `320px`–`1440px+` in `src/bhookh/web/static/styles.css`

**Checkpoint**: User Story 1 (MVP) is complete and independently verifiable.

---

## Phase 4: User Story 2 - Honest, Playful Live Comparison Progress (Priority: P1)

**Goal**: Replace the linear stepper with an order-independent dual-lane Live Race showing simultaneous checking, independent completion outcomes, slow-wait reassurance, cancellation, and duplicate-submit suppression.

**Independent Test**: Simulate a live SSE comparison where Zomato completes before Swiggy (and vice versa), one lane returns a non-available status, elapsed wait hits 8s/22s, user double-submits identical query (suppressed), user pivots to a different query (restarts), and user clicks `Cancel` (restores prior view, preserves query).

- [X] T013 [P] [US2] Extend `tests/contract/test_web_ui.py` with assertions for dual-lane Live Race DOM elements (`#progress-section`, Swiggy/Zomato lanes, `#cancel-compare`) and all 6 mapped `PlatformQuoteStatus` labels (`Cart ready`, `Not listed`, `Closed now`, `Out of stock`, `Sign in needed`, `Temp error`)
- [X] T014 [US2] Implement order-independent `LiveRaceState` and `PlatformLaneState` engine in `src/bhookh/web/static/app.js` referencing `data-model.md` (`LiveRaceState.runKey`, `phase`, `parsedSummary`, `lanes`, `startedAtMs`, `elapsedSec`, `cueIndex`, `previousSnapshot`, `abortController`, `PlatformLaneState.state`, `status`, `label`): simultaneous `checking` after `parsing`, independent lane resolution, 1-second timer with `8s` and `22s` reassurance copy, rotating cues, duplicate in-flight suppression by `runKey`, pivot-to-new-query cancellation, and `#cancel-compare` restoring `previousSnapshot` while preserving `#query-input`
- [X] T015 [US2] Style dual-lane Live Race progress card, active/done/error lane pills, slow-wait reassurance strip, cancel button, and layout-matched skeleton placeholders in `src/bhookh/web/static/styles.css`

**Checkpoint**: Both P1 user stories (US1 and US2) work independently.

---

## Phase 5: User Story 3 - Collector-Grade Itemized Receipt Breakdown (Priority: P2)

**Goal**: Render a reconciled side-by-side itemized receipt inside `#bill-sheet` using exact integer-paise math with `FREE` delivery highlighting, surge/material-delta flags, nearby threshold offers, legend, and sticky checkout footer.

**Independent Test**: Open `Compare full bill` on mobile (`< 640px` drag-to-dismiss sheet) and desktop (`>= 640px` modal) for a quote with packaging, free vs paid delivery, surge fee, GST/platform fee, coupon, and threshold offer; confirm every column sums exactly to `To pay` with zero overflow at `320px`.

- [X] T016 [P] [US3] Extend `tests/contract/test_web_ui.py` with contract assertions verifying `#bill-sheet` modal/sheet attributes, close controls, and presence of receipt reconciliation labels (`Items`, `Packaging`, `Delivery`, `Surge / Rain`, `GST & platform fee`, `Coupon`, `To pay`) in `app.js`
- [X] T017 [US3] Implement `ReceiptRowVM` builder and renderer in `src/bhookh/web/static/app.js` referencing `data-model.md` (`ReceiptRowVM` rows and Reconciliation Rule): exact integer-paise sum, `FREE` badge for `0.00` delivery, `—` for zero packaging/surge/platform/coupon, omit `Surge / Rain` only if both are `0.00`, delta flag when `>= ₹10`, optional rounding/other adjustment row when payload differs, lower-cost legend, nearby threshold offer callout, and sticky footer with validated checkout buttons
- [X] T018 [US3] Style responsive side-by-side receipt grid, `FREE` badge, surge/material-delta highlights, threshold offer callout, lower-cost legend, and sticky footer down to `320px` width in `src/bhookh/web/static/styles.css`

**Checkpoint**: User Story 3 works independently with exact paisa reconciliation.

---

## Phase 6: User Story 4 - Delivery Address & Account Control Center (Priority: P2)

**Goal**: Upgrade `#address-sheet`, `#address-mismatch-banner`, and `#zero-auth-notice` with live/cached freshness, expiry countdown, copyable login commands with toast layered above open dialogs, saved address selection, manual refresh, and `Align both`.

**Independent Test**: Inspect Delivery & Accounts with expiring token and cross-platform address mismatch; verify freshness badge, expiry text, copy command toast visible above open dialog, `Align both` updating active selection, and zero-auth onboarding card when disconnected.

- [X] T019 [P] [US4] Extend `tests/contract/test_web_ui.py` with assertions for `#address-sheet`, `#address-mismatch-banner`, `#zero-auth-notice`, `Align both`, and copy-command toast layering (`z-index` ordering in `styles.css`)
- [X] T020 [US4] Implement `AddressAccountVM` rendering and interactions in `src/bhookh/web/static/app.js` referencing `data-model.md` (`AddressAccountVM.mismatch`, `freshness`, `expiryLabel`, `loginCommand`, `alignAction`): `#address-mismatch-banner` opening `#address-sheet`, connection cards with `Live`/`Cached` badge and human-readable expiry countdown, copyable `bhookh auth login` commands with `Copied!` + toast feedback, saved address buttons, `Align both` action, manual `Refresh`, and calm two-step `#zero-auth-notice` with `Check status`
- [X] T021 [US4] Style Delivery & Accounts connection cards, freshness/expiry badges, copy buttons, `#address-mismatch-banner`, two-step onboarding card, and `#toast-region` strictly above dialog backdrop/sheets in `src/bhookh/web/static/styles.css`

**Checkpoint**: User Story 4 works independently.

---

## Phase 7: User Story 5 - Joyful Bowl Smile Brand Identity & Inclusive Polish (Priority: P2)

**Goal**: Complete keyboard shortcuts, scroll-compacting sticky header, screen-reader winner announcements, subtle Bowl Smile micro-animations (respecting reduced motion), and inclusive contrast/touch-target polish.

**Independent Test**: Verify `/` and `Cmd+K`/`Ctrl+K` focus `#query-input` outside inputs, `Escape` closes dialogs and restores focus, header compacts smoothly on scroll without flickering, reduced-motion disables animations, and contrast/touch-targets meet WCAG AA.

- [X] T022 [US5] Wire global keyboard shortcuts (`/` and `Cmd+K`/`Ctrl+K` outside text inputs), scroll-compacting sticky header hysteresis observer, and polite `#sr-announcer` winner summary on comparison completion in `src/bhookh/web/static/app.js`
- [X] T023 [US5] Polish Bowl Smile subtle blinking-eye and steam-curl animations (paused under `prefers-reduced-motion`), high-contrast/forced-colors outlines, `:focus-visible` rings, and comfortable `40px–44px` touch targets in `src/bhookh/web/static/styles.css`

**Checkpoint**: All 5 user stories are complete and independently testable.

---

## Phase 8: Verification & Polish

**Purpose**: Confirm zero regressions, zero unintended backend edits, and end-to-end compliance with `quickstart.md`.

- [X] T024 Run full automated quality gates (`uv run pytest`, `uv run ruff check src tests`, `uv run ruff format --check src tests`, `uv run ty check`, `uv run pydoclint src`) and confirm `git status` shows no modifications to `src/bhookh/web/*.py` or core Python packages
- [ ] T025 Validate the running PWA (`uv run bhookh serve --port 8765`) against `specs/008-ui-redesign-brand/quickstart.md` across `320px`–`1440px` viewports, light/dark themes, and Service Worker cache update (`bhookh-shell-v2`)

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1 (Setup)**: Starts immediately; `T002`, `T003`, `T004` run in parallel after/alongside `T001`.
- **Phase 2 (Foundational)**: Depends on Phase 1; blocks all user story phases (`T005` written first to fail before `T006`–`T008`).
- **Phase 3 (US1, P1 MVP)**: Depends on Phase 2.
- **Phase 4 (US2, P1)**: Depends on Phase 2; modifies `app.js` and `styles.css` cleanly after US1 (or in parallel if coordinated by section).
- **Phase 5 (US3, P2)**: Depends on Phase 2 (and US1 receipt trigger integration in `app.js`).
- **Phase 6 (US4, P2)**: Depends on Phase 2.
- **Phase 7 (US5, P2)**: Depends on Phases 3–6.
- **Phase 8 (Verification)**: Depends on all prior phases.

### Parallel Opportunities

- **Setup**: `T002`, `T003`, `T004` touch separate files (`icons/*.png`, `manifest.webmanifest`, `sw.js`).
- **Per-Story Tests**: `T009`, `T013`, `T016`, `T019` target `tests/contract/test_web_ui.py` and can be added before each story's JS/CSS edits.

### Implementation Strategy

1. **MVP First**: Complete Phase 1 + Phase 2 + Phase 3 (US1) for an immediately testable, branded, streamlined comparison experience.
2. **Core P1 Completion**: Add Phase 4 (US2) for honest parallel Live Race progress.
3. **P2 Depth & Polish**: Add Phases 5, 6, and 7 (US3 Receipts, US4 Address & Accounts, US5 Brand/Accessibility polish).
4. **Gate**: Finish with Phase 8 verification (`quickstart.md` + full pytest/ruff/ty/pydoclint suite).
