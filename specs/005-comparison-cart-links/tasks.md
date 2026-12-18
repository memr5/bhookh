---

description: "Actionable, dependency-ordered TDD task list for Cart Links in Final Comparison"
---

# Tasks: Cart Links in Final Comparison

**Input**: Design documents from `specs/005-comparison-cart-links/`
**Prerequisites**: [plan.md](./plan.md), [spec.md](./spec.md), [research.md](./research.md), [data-model.md](./data-model.md), [contracts/comparison-output.md](./contracts/comparison-output.md), [quickstart.md](./quickstart.md)

**Tests**: Required by `bhookh` Constitution Principle V (strict Red–Green–Refactor TDD). Write each test task first and observe it failing before implementing the corresponding production change.

**Organization**: Tasks are grouped by user story to enable independent implementation and testing of each story.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (`US1`, `US2`, `US3`)
- Exact repository-relative file paths are included in every task description.

---

## Phase 1: Setup (Baseline Verification)

**Purpose**: Confirm the existing test suite passes cleanly before starting Red–Green–Refactor work.

- [X] T001 Verify baseline test suite passes by running `uv run pytest` from repository root

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Add validated `PlatformQuote.cart_url` storage at the domain model boundary and instruct platform workers to capture returned cart URLs without fabrication. MUST complete before user story phases.

- [X] T002 Write failing unit tests for `validate_platform_cart_url` and `PlatformQuote.cart_url` (valid Swiggy/Zomato HTTPS & app deep links, whitespace stripping, rejection of `http://`/`javascript:`/non-platform/cross-platform URLs, and automatic clearing when `status != AVAILABLE`) in `tests/unit/test_comparison_models.py`
- [X] T003 Implement `validate_platform_cart_url` and add `PlatformQuote.cart_url` per canonical field definition and validation rules in `specs/005-comparison-cart-links/data-model.md` (`PlatformQuote.cart_url`) inside `src/bhookh/models/comparison.py`
- [X] T004 [P] Update `_PLATFORM_WORKER_SYSTEM_PROMPT` to capture returned cart/checkout URLs into `cart_url` and forbid URL fabrication (`null` when absent) per `specs/005-comparison-cart-links/contracts/comparison-output.md` in `src/bhookh/agent/nodes.py`

**Checkpoint**: Foundation ready — `PlatformQuote.cart_url` is validated at the Pydantic boundary and workers are instructed to populate it safely.

---

## Phase 3: User Story 1 - Open Cart Links from Final Comparison (Priority: P1) 🎯 MVP

**Goal**: Display clearly labeled Swiggy Food and Zomato cart links (clickable OSC-8 label + visible copyable raw URL) directly below each restaurant's comparison table.

**Independent Test**: Run a comparison where both Swiggy Food and Zomato return available quotes with valid `cart_url` values and verify both clickable links and full raw URLs appear beneath the restaurant's table without placing an order.

### Tests for User Story 1 (TDD — Write First, Verify Failure)

- [X] T005 [P] [US1] Add integration test verifying `PlatformQuote.cart_url` propagates for both Swiggy Food and Zomato in specific-dish comparisons in `tests/integration/test_comparator_graph.py`
- [X] T006 [P] [US1] Add CLI contract test verifying Rich output renders clickable OSC-8 links and visible full raw URLs for both Swiggy Food and Zomato beneath the comparison table in `tests/contract/test_compare_cli.py`

### Implementation for User Story 1

- [X] T007 [US1] Implement per-restaurant Cart Links rendering helper (`_render_cart_links`) called from `_render_single_comparison` with Rich OSC-8 clickable labels and visible raw URLs per `specs/005-comparison-cart-links/contracts/comparison-output.md` in `src/bhookh/cli/render.py`

**Checkpoint**: User Story 1 (MVP) is fully functional and independently verifiable.

---

## Phase 4: User Story 2 - Handle Unavailable Platforms and Missing Cart Links Gracefully (Priority: P2)

**Goal**: Gracefully display unavailable platform indicators, manual-checkout guidance when no direct link is returned, partial-cart warnings on multi-item meals, and clear per-restaurant link association across multi-restaurant discovery results.

**Independent Test**: Run comparisons covering (a) one platform unavailable, (b) available platform with `cart_url=None`, (c) available platform with `missing_items`, (d) multi-restaurant craving discovery, and (e) read-only order refusal; verify clean output with zero fabricated links.

### Tests for User Story 2 (TDD — Write First, Verify Failure)

- [X] T008 [P] [US2] Add integration tests verifying `cart_url` behavior for single-platform degradation, multi-restaurant craving discovery pairing, and read-only `ORDER_ATTEMPT` refusal (no cart links) in `tests/integration/test_comparator_graph.py`
- [X] T009 [P] [US2] Add CLI contract tests verifying Rich output for unavailable platform indicator, missing direct link fallback message, partial-cart indicator when `missing_items` is non-empty, and per-restaurant link grouping across multiple comparisons in `tests/contract/test_compare_cli.py`

### Implementation for User Story 2

- [X] T010 [US2] Extend `_render_cart_links` to render unavailable platform indicators, missing-link manual-checkout guidance, and partial-cart notices per `specs/005-comparison-cart-links/contracts/comparison-output.md` in `src/bhookh/cli/render.py`

**Checkpoint**: User Stories 1 and 2 both work independently with complete graceful degradation.

---

## Phase 5: User Story 3 - Include Cart Links in Structured Machine-Readable Output (Priority: P3)

**Goal**: Expose `cart_url` as a dedicated JSON field (`string` or `null`) on every platform quote in `bhookh compare --json` output.

**Independent Test**: Invoke `bhookh compare --json` for comparisons with valid links, missing links, and unavailable platforms and verify `comparisons[i].swiggy.cart_url` and `comparisons[i].zomato.cart_url` match `contracts/comparison-output.md`.

### Tests for User Story 3 (TDD — Write First, Verify Failure)

- [X] T011 [US3] Add CLI `--json` contract tests asserting `comparisons[i].swiggy.cart_url` and `comparisons[i].zomato.cart_url` serialize as validated URL strings when available and `null` when unavailable or absent in `tests/contract/test_compare_cli.py`

### Implementation for User Story 3

- [X] T012 [US3] Verify and finalize `ComparisonResult.model_dump(mode="json")` JSON contract compliance for `PlatformQuote.cart_url` (per `specs/005-comparison-cart-links/data-model.md` and `specs/005-comparison-cart-links/contracts/comparison-output.md`) in `src/bhookh/cli/compare_cmd.py`

**Checkpoint**: All three user stories (P1, P2, P3) are complete and independently verified.

---

## Phase 6: Polish & Cross-Cutting Concerns

**Purpose**: Verify full quality gates, static typing, docstrings, formatting, and read-only safety compliance.

- [X] T013 Run all automated quality gates (`uv run pytest`, `uv run ruff check src tests`, `uv run ruff format --check src tests`, `uv run ty check`, `uv run pydoclint src`) per `specs/005-comparison-cart-links/quickstart.md` and confirm `src/bhookh/mcp/policy.py` is unchanged

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1 (Setup)**: No dependencies — starts immediately.
- **Phase 2 (Foundational)**: Depends on Phase 1 — blocks all user stories.
  - `T002` → `T003` (strict TDD); `T004` can run in parallel with `T002`/`T003`.
- **Phase 3 (US1 - P1)**: Depends on Phase 2.
  - `T005` and `T006` run in parallel → `T007`.
- **Phase 4 (US2 - P2)**: Depends on Phase 3 (extends `_render_cart_links` in `src/bhookh/cli/render.py`).
  - `T008` and `T009` run in parallel → `T010`.
- **Phase 5 (US3 - P3)**: Depends on Phase 2 (can run independently of US1/US2 rendering, sequenced after US2 for clean single-agent file coordination on `tests/contract/test_compare_cli.py`).
  - `T011` → `T012`.
- **Phase 6 (Polish)**: Depends on Phases 3, 4, and 5.

### Parallel Opportunities

- Within Phase 2: `T004` (`src/bhookh/agent/nodes.py`) is parallelizable with `T002`/`T003` (`tests/unit/test_comparison_models.py` + `src/bhookh/models/comparison.py`).
- Within Phase 3: `T005` (`tests/integration/test_comparator_graph.py`) and `T006` (`tests/contract/test_compare_cli.py`) run in parallel.
- Within Phase 4: `T008` (`tests/integration/test_comparator_graph.py`) and `T009` (`tests/contract/test_compare_cli.py`) run in parallel.

---

## Implementation Strategy

### MVP First (User Story 1)

1. Complete Phase 1 (Setup) + Phase 2 (Foundational).
2. Complete Phase 3 (US1) and validate clickable + copyable cart links independently.
3. Incrementally add Phase 4 (US2 graceful degradation) and Phase 5 (US3 JSON parity), then run Phase 6 quality gates.
