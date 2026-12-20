---

description: "Task list for Mobile-First Price Comparison Web App (007-price-comparison-pwa)"
---

# Tasks: Mobile-First Price Comparison Web App

**Input**: Design documents from `/specs/007-price-comparison-pwa/`

**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/http-api.md`, `quickstart.md`

**Tests**: Required per Constitution Principle V (Test-First TDD & Deterministic Testing). Write tests first and verify they fail before implementing production code.

**Organization**: Tasks are grouped by user story to enable independent implementation and testing of each story.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (e.g., `[US1]`, `[US2]`, `[US3]`, `[US4]`, `[US5]`)
- Include exact file paths in descriptions

## Path Conventions

- Backend & CLI: `src/bhookh/web/`, `src/bhookh/cli/`
- Frontend (zero-build PWA): `src/bhookh/web/static/`
- Tests: `tests/unit/`, `tests/contract/`

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Promote already-installed ASGI/SSE dependencies and initialize the `src/bhookh/web/` package skeleton.

- [X] T001 Promote `starlette>=0.46.0`, `uvicorn>=0.34.0`, and `sse-starlette>=2.2.0` to direct runtime dependencies in `pyproject.toml` (already locked transitively via `mcp>=1.9.0`)
- [X] T002 [P] Create web package skeleton with `src/bhookh/web/__init__.py` and `src/bhookh/web/static/icons/` directory

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core DTOs, in-memory status cache, LangGraph-to-SSE streaming adapter, Starlette ASGI app factory, and `bhookh serve` CLI entry point.

**⚠️ CRITICAL**: No user story work can begin until this phase is complete.

### Tests for Foundational Phase (TDD — write FIRST, verify FAIL)

- [X] T003 [P] Write failing unit tests for web DTO validation, whitespace trimming, `Decimal` JSON string serialization, and secret-free `PlatformStatusSummary` mapping in `tests/unit/test_web_models.py`
- [X] T004 [P] Write failing unit tests for `SessionStatusCache` lazy loading, `asyncio.Lock` request coalescing, explicit refresh, and partial failure/rate-limit preservation in `tests/unit/test_web_cache.py`
- [X] T005 [P] Write failing unit tests for query composition (`prior_context` + `query` + `filters`) and LangGraph `astream` → `CompareProgressEvent` mapping (happy path, `ORDER_ATTEMPT` short-circuit, runtime failure) in `tests/unit/test_web_streaming.py`
- [X] T006 [P] Write failing contract tests for `bhookh serve` CLI flags (`--host`, `--port`, `--model`, default `127.0.0.1:8000`) in `tests/contract/test_serve_cli.py`

### Implementation for Foundational Phase

- [X] T007 [P] Implement web DTOs in `src/bhookh/web/models.py` matching `specs/007-price-comparison-pwa/data-model.md`: `CompareFilters` (`CompareFilters.dietary`, `CompareFilters.max_budget_inr`, `CompareFilters.fast_delivery`), `CompareRequest` (`CompareRequest.query`, `CompareRequest.address`, `CompareRequest.prior_context`, `CompareRequest.filters`), `ProgressStage`, `CompareProgressEvent` (`CompareProgressEvent.event`, `CompareProgressEvent.stage`, `CompareProgressEvent.message`, `CompareProgressEvent.platform`, `CompareProgressEvent.platform_status`, `CompareProgressEvent.result`, `CompareProgressEvent.retryable`), `PlatformStatusSummary` (`PlatformStatusSummary.platform`, `PlatformStatusSummary.display_name`, `PlatformStatusSummary.status`, `PlatformStatusSummary.expires_at`, `PlatformStatusSummary.saved_addresses_count`, `PlatformStatusSummary.addresses`, `PlatformStatusSummary.detail`, `PlatformStatusSummary.login_command`), and `StatusResponse` (`StatusResponse.platforms`, `StatusResponse.any_connected`, `StatusResponse.cached`, `StatusResponse.last_refreshed_at`, `StatusResponse.refresh_warning`)
- [X] T008 [P] Implement `SessionStatusCache` with `asyncio.Lock`, lazy initial fetch, explicit refresh, and `PlatformAuthReport` → `PlatformStatusSummary` sanitization (stripping all tokens/secrets and setting `login_command` when `not_configured` or `expired`) in `src/bhookh/web/cache.py` (depends on T007)
- [X] T009 Implement `compose_effective_query()` and `stream_comparison()` bridging `build_comparator_graph(...).astream(..., stream_mode="updates")` to `CompareProgressEvent` SSE frames in `src/bhookh/web/streaming.py` (depends on T007)
- [X] T010 Implement Starlette ASGI app factory `create_web_app()` with `GET /api/health`, `Cache-Control: no-store` middleware on `/api/*`, static PWA asset routes matching `contracts/http-api.md` cache headers, and injectable `auth_service` / `graph_builder` seams in `src/bhookh/web/app.py` (depends on T007, T008, T009)
- [X] T011 Implement `serve_command()` Typer wrapper launching `uvicorn.run` in `src/bhookh/cli/serve_cmd.py` and register `app.command("serve")` in `src/bhookh/cli/app.py` (depends on T010)

**Checkpoint**: Foundation ready — `bhookh serve` starts cleanly, DTOs/cache/streaming unit tests and CLI contract tests pass.

---

## Phase 3: User Story 1 - Search & Compare Food Prices Visually (Priority: P1) 🎯 MVP

**Goal**: Deliver the core end-to-end visual comparison flow: natural-language search bar with quick filter chips, immediate skeleton loading cards and live SSE progress updates, side-by-side Swiggy Food vs Zomato comparison cards with exact INR (`₹`) totals/winner/savings/cart buttons, expandable bottom-sheet bill breakdown drawer, and mandatory read-only estimate disclaimer.

**Independent Test**: Submit `"Chicken Biryani from Meghana Foods"` against deterministic mocked `POST /api/compare`, confirm skeleton cards and staged progress updates appear immediately, verify comparison cards display exact backend-computed INR values, winner badge, savings amount, itemized bottom-sheet bill drawer, disclaimer, and cart action buttons.

### Tests for User Story 1 (TDD — write FIRST, verify FAIL)

- [X] T012 [P] [US1] Write failing contract tests for `POST /api/compare` happy-path SSE stream (`parsing` → `checking_swiggy` → `checking_zomato` → `synthesizing` → `result`), exact `Decimal` string serialization, `422` validation errors (empty/whitespace `query`, invalid `dietary`, non-positive `max_budget_inr`), `Cache-Control: no-store`, and secret hygiene in `tests/contract/test_web_api.py`

### Implementation for User Story 1

- [X] T013 [US1] Wire `POST /api/compare` SSE endpoint using `sse-starlette` (`EventSourceResponse`) and `stream_comparison()` in `src/bhookh/web/app.py` (depends on T009, T010, T012)
- [X] T014 [P] [US1] Build mobile-first Swiggy-inspired HTML shell (header placeholder, search bar, quick filter chips for Veg / Budget cap / Fast Delivery, progress stepper, skeleton cards, results container, bottom-sheet bill breakdown drawer, disclaimer) in `src/bhookh/web/static/index.html`
- [X] T015 [P] [US1] Implement warm light-theme stylesheet (centered phone-width desktop shell up to 430px, edge-to-edge mobile layout, Swiggy orange / Zomato red accents, veg/non-veg indicators, rounded comparison cards, green savings highlight, shimmer skeleton cards, bottom-sheet drawer) in `src/bhookh/web/static/styles.css`
- [X] T016 [US1] Implement core ES module logic in `src/bhookh/web/static/app.js`: string-only `formatINR()` helper (zero JS float arithmetic), search form with quick filter chips (`CompareFilters`), `fetch()` + `ReadableStream` SSE client with `AbortController`, live progress stepper & skeleton toggling, ranked restaurant comparison cards with cart buttons, expandable itemized bottom-sheet bill breakdown drawer (subtotal, packaging, delivery, surge when present, platform fee, taxes/GST, coupon code & discount, nearby threshold offer, final payable total), and mandatory read-only disclaimer (depends on T013, T014, T015)

**Checkpoint**: User Story 1 (MVP) is complete and independently testable end-to-end.

---

## Phase 4: User Story 2 - Handle Ambiguous Queries, Safety Refusals & Partial Failures (Priority: P2)

**Goal**: Provide clear inline UI guidance for clarification prompts (preserving `prior_context`), read-only order-attempt refusals, variant/portion mismatch warnings, missing items / ties, single-platform partial availability (including expired auth CLI login hint), missing/invalid cart links, empty query validation, and mid-stream network/timeout errors with retry.

**Independent Test**: Trigger each non-standard outcome independently via mocked SSE payloads and verify the UI renders the expected banner, warning, follow-up card, or fallback action while preserving healthy platform quotes and the user's query.

### Tests for User Story 2 (TDD — write FIRST, verify FAIL)

- [X] T017 [P] [US2] Add failing contract tests in `tests/contract/test_web_api.py` covering `ORDER_ATTEMPT` short-circuit refusal stream, clarification round-trip preserving `prior_context`, partial availability / expired auth detail, variant mismatch warnings, missing-item winner suppression / tie state, and sanitized runtime `error` SSE event

### Implementation for User Story 2

- [X] T018 [P] [US2] Add styles for inline clarification card, read-only refusal banner, amber variant mismatch warning, tie and partial-availability panels, disabled/manual-open cart button, and retryable error banner in `src/bhookh/web/static/styles.css`
- [X] T019 [US2] Implement non-happy-path rendering and recovery handlers in `src/bhookh/web/static/app.js`: inline clarification prompt carrying forward `prior_context`, read-only refusal banner, amber variant mismatch warnings, missing-item winner suppression & tie badge, unavailable platform status panel with `bhookh auth login <platform>` guidance, safe cart URL validation with manual-open fallback, inline empty-query prompt, and retryable mid-stream error banner preserving the original query (depends on T016, T017, T018)

**Checkpoint**: User Story 2 is complete and independently testable without regressing User Story 1.

---

## Phase 5: User Story 3 - Delivery Address Switcher & Connection Status (Priority: P2)

**Goal**: Add a sticky top-bar delivery address selector and Swiggy Food / Zomato connection status badges backed by cached `GET /api/status` and manual `POST /api/status/refresh`, plus custom address selector input and `bhookh.selected_address.v1` persistence.

**Independent Test**: Load the app and confirm status/addresses are fetched once and cached across 5 consecutive comparisons; switch to a saved or custom address selector and verify it is sent in `POST /api/compare`; trigger manual Refresh and verify cache updates or displays a rate-limit/error warning without wiping prior useful guidance.

### Tests for User Story 3 (TDD — write FIRST, verify FAIL)

- [X] T020 [P] [US3] Add failing contract tests for `GET /api/status` (lazy load then cached `cached: true`), `POST /api/status/refresh` (`cached: false` and `refresh_warning` on partial failure/rate limit), zero-authenticated-platforms state, and secret hygiene in `tests/contract/test_web_api.py`

### Implementation for User Story 3

- [X] T021 [US3] Wire `GET /api/status` and `POST /api/status/refresh` routes to `SessionStatusCache` with `Cache-Control: no-store` in `src/bhookh/web/app.py` (depends on T008, T010, T020)
- [X] T022 [P] [US3] Add markup and styles for sticky top address bar, Swiggy/Zomato connection status badges, zero-auth setup notice, and address/status bottom sheet (saved addresses list, custom selector input, manual Refresh button) in `src/bhookh/web/static/index.html` and `src/bhookh/web/static/styles.css`
- [X] T023 [US3] Implement status loading, cached reuse across searches, address/status sheet interactions, manual Refresh handling (preserving prior guidance on error/rate limit), `localStorage` persistence for `bhookh.selected_address.v1` (per `data-model.md`), and forwarding `address` on `POST /api/compare` in `src/bhookh/web/static/app.js` (depends on T016, T021, T022)

**Checkpoint**: User Story 3 is complete; 5 consecutive comparisons trigger zero redundant status/address calls.

---

## Phase 6: User Story 4 - Recent Searches & Quick Re-Runs (Priority: P3)

**Goal**: Remember recent searches and quick filter presets on-device in `localStorage` (`bhookh.recent_searches.v1`), deduplicated and capped at 10, with one-tap re-run and manual clearing.

**Independent Test**: Run searches with filters, reload the browser tab, confirm recent chips appear, tap one to immediately re-run the comparison, clear history, and reload to confirm the list stays empty.

### Implementation for User Story 4

- [X] T024 [P] [US4] Add markup and styles for recent searches chip bar and "Clear recent searches" control inside the search view in `src/bhookh/web/static/index.html` and `src/bhookh/web/static/styles.css`
- [X] T025 [US4] Implement `localStorage` helpers for `bhookh.recent_searches.v1` (per `data-model.md`: case-insensitive deduplication on `(trimmed query, filters)`, cap at 10, evict oldest, never store tokens/prices), one-tap re-run restoring query + filters and triggering comparison, and clear action in `src/bhookh/web/static/app.js` (depends on T016, T024)

**Checkpoint**: User Story 4 is complete and persists cleanly across browser reloads.

---

## Phase 7: User Story 5 - Desktop Preview & iPhone Home Screen Installation (Priority: P3)

**Goal**: Enable iPhone Home Screen standalone PWA installation with web app manifest, PNG icons, iOS safe-area insets, static-shell-only Service Worker (`sw.js`), and explicit offline banner (never serving cached live prices).

**Independent Test**: Verify manifest, `sw.js`, and PNG icon routes return expected `Content-Type` and `Cache-Control` headers; confirm `sw.js` enforces network-only for `/api/*`; confirm zero horizontal overflow on 375px–430px viewports and safe-area inset CSS is present.

### Tests for User Story 5 (TDD — write FIRST, verify FAIL)

- [X] T026 [P] [US5] Add failing contract tests in `tests/contract/test_web_api.py` verifying `GET /`, `/styles.css`, `/app.js`, `/manifest.webmanifest`, `/sw.js`, and `/icons/*` return expected `Content-Type` and `Cache-Control` headers, manifest exposes standalone PWA fields and icons, and `sw.js` excludes `/api/*` from caching

### Implementation for User Story 5

- [X] T027 [P] [US5] Create `src/bhookh/web/static/manifest.webmanifest` with `name`, `short_name`, `start_url`, `display: "standalone"`, warm orange `theme_color`, `background_color`, and icon entries
- [X] T028 [P] [US5] Create valid PNG app icons at `src/bhookh/web/static/icons/icon-192.png`, `src/bhookh/web/static/icons/icon-512.png`, and `src/bhookh/web/static/icons/apple-touch-icon.png`
- [X] T029 [P] [US5] Implement `src/bhookh/web/static/sw.js` caching only static app-shell assets offline (cache-first) and enforcing network-only for all `/api/*` requests
- [X] T030 [US5] Add iOS PWA meta tags (`apple-mobile-web-app-capable`, `apple-touch-icon`, `viewport-fit=cover`), manifest link, safe-area inset padding (`env(safe-area-inset-*)`), Service Worker registration, and online/offline banner (`"You are offline — live prices require an internet connection"`) in `src/bhookh/web/static/index.html`, `src/bhookh/web/static/styles.css`, and `src/bhookh/web/static/app.js` (depends on T026, T027, T028, T029)

**Checkpoint**: All 5 user stories are independently functional and installable as a PWA.

---

## Phase 8: Polish & Cross-Cutting Concerns

**Purpose**: Verify architecture boundaries, secret hygiene, static shell size, and full quality gates.

- [X] T031 Verify core packages (`src/bhookh/models/`, `config/`, `auth/`, `mcp/`, `agent/`) have zero imports from `bhookh.web`, `starlette`, `uvicorn`, or `sse_starlette`, and verify no secrets or OAuth tokens appear anywhere in `src/bhookh/web/static/`
- [X] T032 Run full quality gate suite from `specs/007-price-comparison-pwa/quickstart.md` (`uv run pytest`, `uv run ruff check src tests`, `uv run ruff format --check src tests`, `uv run ty check`, `uv run pydoclint src`) and resolve any failures
- [X] T033 Verify static PWA shell payload is under 50 KB uncompressed (excluding PNG icons) and perform quickstart smoke check (`uv run bhookh serve`)

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1 (Setup)**: No dependencies — start immediately.
- **Phase 2 (Foundational)**: Depends on Phase 1 — **BLOCKS** all user stories.
- **Phase 3 (US1 - P1 MVP)**: Depends on Phase 2.
- **Phase 4 (US2 - P2)**: Depends on US1 frontend core (`app.js`, `styles.css`). Contract tests (T017) can run immediately after Phase 2.
- **Phase 5 (US3 - P2)**: Backend (T020–T021) can start immediately after Phase 2 in parallel with US1/US2; frontend wiring (T023) depends on T016.
- **Phase 6 (US4 - P3)**: Markup/styles (T024) can run in parallel; JS wiring (T025) depends on T016.
- **Phase 7 (US5 - P3)**: Tests/manifest/icons/sw.js (T026–T029) can run in parallel after Phase 2; registration/banner (T030) depends on T014–T016 and T027–T029.
- **Phase 8 (Polish)**: Depends on all desired user stories being complete.

### Within Each Phase

- Write TDD tests FIRST and verify they fail before implementing production code.
- Models before cache/streaming; cache/streaming before ASGI routes; routes before frontend wiring.
- Tasks marked `[P]` touch different files and have no dependency on incomplete tasks.

### Parallel Opportunities

- **Foundational**: T003, T004, T005, T006 in parallel (tests); then T007, T008 in parallel.
- **US1**: T014 (`index.html`) and T015 (`styles.css`) in parallel with T013 (`app.py`).
- **US2 / US3 / US4 / US5**: Contract tests (T017, T020, T026) and static assets (T027, T028, T029) can all execute in parallel.

---

## Parallel Example: Foundational Phase

```bash
# Write all failing tests in parallel first:
Task T003: tests/unit/test_web_models.py
Task T004: tests/unit/test_web_cache.py
Task T005: tests/unit/test_web_streaming.py
Task T006: tests/contract/test_serve_cli.py
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Complete Phase 1: Setup (`T001`–`T002`)
2. Complete Phase 2: Foundational (`T003`–`T011`)
3. Complete Phase 3: User Story 1 (`T012`–`T016`)
4. **STOP and VALIDATE**: Run `uv run pytest` and test `uv run bhookh serve` in a desktop browser.

### Incremental Delivery

1. Setup + Foundational → Core server & CLI ready
2. Add US1 (P1) → Visual search, live SSE progress, comparison cards, bill drawer (MVP!)
3. Add US2 (P2) → Clarification, refusal, variant mismatch, partial failure handling
4. Add US3 (P2) → Cached status badges, saved/custom delivery address switcher
5. Add US4 (P3) → On-device recent searches & one-tap re-run
6. Add US5 (P3) → iPhone Home Screen PWA manifest, icons, safe areas, offline shell
7. Polish → Boundary check, full quality gates, payload check, smoke test
