# Tasks: Fix Non-Clickable Swiggy Cart Link in Web App (Option A — Deterministic Checkout URL)

**Input**: Design documents from `specs/012-fix-swiggy-cart-link/`
**Prerequisites**: `spec.md` (Option A clarification), `plan.md`, `research.md`, `data-model.md`, `contracts/cart-link-parity.md`, `quickstart.md`

**Tests**: Required per Constitution Principle V (strict Red–Green–Refactor TDD). Write failing tests before production edits.

**Organization**: Concise sequential TDD tasks (`T001`–`T008`) for the deterministic `CartSnapshot.cart_id` → `https://www.swiggy.com/checkout` fallback, followed by full quality gates and live CLI + SSE verification. Frontend (`app.js`, `sw.js` `bhookh-shell-v4`) and `validate_platform_cart_url()` are already shipped and require no changes.

## Format: `[ID] [P?] [Story?] Description with file path`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: User story label (`[US1]`, `[US2]`, `[US3]`)

---

## Phase 1: Tests First (Red Phase)

- [X] T001 [P] [US1] Add unit tests in `tests/unit/test_mcp_client.py` verifying `CartSnapshot.cart_id` (per `data-model.md`) is captured from `structuredContent["data"]["cart_id"]` (coerced to stripped non-empty `str`) on non-error `update_food_cart`, `apply_food_coupon`, and `get_food_cart` responses, ignored on error responses or missing/empty/`bool` `cart_id`, and leaves `CartSnapshot.has_cart_url` strictly matching `https://\S+`.
- [X] T002 [P] [US1] Add integration tests in `tests/integration/test_comparator_graph.py` covering `_run_live_platform_worker()` / deterministic fallback for `PlatformQuote.cart_url` and `PlatformQuote.status` (per `data-model.md`):
  1. `Platform.SWIGGY` + `AVAILABLE` + `cart_url=None` + non-empty `CartSnapshot.cart_id` → `cart_url == "https://www.swiggy.com/checkout"`.
  2. `Platform.SWIGGY` + `AVAILABLE` + existing valid `https://` `cart_url` + non-empty `CartSnapshot.cart_id` → preserves existing `cart_url` verbatim.
  3. `Platform.SWIGGY` + non-`AVAILABLE` (e.g. `CLOSED` / `OUT_OF_STOCK` / `PLATFORM_ERROR`) + non-empty `CartSnapshot.cart_id` → `cart_url is None`.
  4. `Platform.SWIGGY` + `AVAILABLE` + `cart_url=None` + `CartSnapshot.cart_id=None` → `cart_url is None`.
  5. `Platform.ZOMATO` + `AVAILABLE` + `cart_url=None` → remains `None` (no Swiggy fallback applied to Zomato).

**Checkpoint**: New tests in `T001` and `T002` fail before production edits (Red phase).

---

## Phase 2: Implementation (Green Phase)

- [X] T003 [P] [US1] Add `cart_id: str | None = None` to `CartSnapshot` and extract non-empty `structuredContent["data"]["cart_id"]` (coercing non-bool scalars to stripped `str`) inside `make_swiggy_interceptor()` for non-error `update_food_cart`, `apply_food_coupon`, and `get_food_cart` responses in `src/bhookh/mcp/client.py` (per `data-model.md` `CartSnapshot.cart_id` and `contracts/cart-link-parity.md`; depends on T001).
- [X] T004 [P] [US1] Define `SWIGGY_CHECKOUT_URL = "https://www.swiggy.com/checkout"` and apply the deterministic fallback in `_run_live_platform_worker()` in `src/bhookh/agent/nodes.py` when `platform is Platform.SWIGGY`, `primary_quote` has `status is PlatformQuoteStatus.AVAILABLE` and `cart_url is None`, and `cart_snapshot.cart_id` is non-empty (per `data-model.md` `PlatformQuote.cart_url` and `PlatformQuote.status`; depends on T002).

**Checkpoint**: `T001` and `T002` pass (Green phase); no extra LLM or MCP calls added; Zomato unchanged.

---

## Phase 3: Verification & Live End-to-End Check

- [X] T005 [US3] Verify frontend parity files remain intact (no edits needed): `safeCartUrl()` in `src/bhookh/web/static/app.js` uses `https://`-only check with single clickable `"Open Swiggy cart"` button, `CACHE_NAME` in `src/bhookh/web/static/sw.js` is `"bhookh-shell-v4"`, and zero `innerHTML`/`outerHTML`/`document.write` sinks exist.
- [X] T006 Run full automated quality gates: `uv run pytest && uv run ruff check src tests && uv run ruff format --check src tests && uv run ty check && uv run pydoclint src`.
- [X] T007 [US1] Run live CLI verification: `uv run bhookh compare "Margarita pizza from Grove Pizza" --json` and confirm `comparisons[0].swiggy.cart_url == "https://www.swiggy.com/checkout"` and `comparisons[0].zomato.cart_url` is unaffected (print NO tokens/secrets).
- [X] T008 [US2] Run live web SSE verification: start a temporary `uv run bhookh serve`, call `POST /api/compare` with `{"query": "Margarita pizza from Grove Pizza"}`, confirm the SSE `event: result` frame emits `result.comparisons[0].swiggy.cart_url == "https://www.swiggy.com/checkout"` (and matching Zomato URL), and **stop the temporary server process cleanly afterward** (print NO tokens/secrets).

---

## Ownership & Execution Order

- **Backend (`@backend`)**: `T001`, `T002` (Red) → `T003`, `T004` (Green)
  - Files owned: `src/bhookh/mcp/client.py`, `src/bhookh/agent/nodes.py`, `tests/unit/test_mcp_client.py`, `tests/integration/test_comparator_graph.py`
- **Verifier (`@verifier`)**: `T005`, `T006`, `T007`, `T008` (after `@backend` posts `[done]`)
