# Implementation Plan: Fix Non-Clickable Swiggy Cart Link in Web App

**Branch**: `012-fix-swiggy-cart-link` | **Date**: 2026-12-23 | **Spec**: [spec.md](./spec.md)

## Summary

Live debugging (`"Margarita pizza from Grove Pizza"`) proved two facts:
1. The simplified `https://`-only check across `validate_platform_cart_url()`, `_URL_RE`, `safeCartUrl()`, and `sw.js` (`bhookh-shell-v4`) is already shipped and working.
2. **Root cause**: Swiggy's live MCP server does **not** return a cart/checkout/deep-link URL in any tool (`update_food_cart`, `apply_food_coupon`, `get_food_cart`, or `search_restaurants`). It returns `structuredContent.data.cart_id` (and `restaurant.id`) with zero URLs other than food item `imageUrl`.

Per the user's **Option A** decision (2026-12-23):
1. **`src/bhookh/mcp/client.py`**: Extend `CartSnapshot` with `cart_id: str | None = None`. In `make_swiggy_interceptor()`, extract non-empty `structuredContent.data.cart_id` (normalized to `str`) on successful `update_food_cart`, `apply_food_coupon`, and `get_food_cart` responses (and keep `has_cart_url` using `_URL_RE = re.compile(r"https://\S+")`).
2. **`src/bhookh/agent/nodes.py`**: In `_run_live_platform_worker()`, after converting the worker output for `Platform.SWIGGY`, if `primary_quote` has `status is PlatformQuoteStatus.AVAILABLE`, `cart_url is None`, and `cart_snapshot.cart_id` is non-empty, deterministically set `cart_url = "https://www.swiggy.com/checkout"` (constant `SWIGGY_CHECKOUT_URL`). This runs deterministically outside the LLM so it works even though `TokenReductionMiddleware` transitions straight to `SYNTHESIZE`.
3. **Frontend (`src/bhookh/web/static/app.js`, `src/bhookh/web/static/sw.js`)**: Already shipped with `https://`-only `safeCartUrl()`, `bhookh-shell-v4`, all 4 checkout surfaces, and single clickable `"Open Swiggy cart"` button (Q2: A). No further frontend edits required.

## Technical Context

**Language/Version**: Python 3.12+ (`uv`), Vanilla ES module JS for web UI

**Primary Dependencies**: Starlette, `sse-starlette`, Pydantic v2, LangGraph/LangChain, Typer/Rich (no new dependencies)

**Storage**: N/A (in-memory `CartSnapshot`, domain models, SSE stream, browser Service Worker shell cache)

**Testing**: `pytest` (unit, contract, integration)

**Target Platform**: Linux CLI + local browser PWA

**Project Type**: Single Python `src/` package with static web frontend under `src/bhookh/web/static/`

**Performance Goals**: Zero extra LLM or MCP tool calls; deterministic in-memory post-processing

**Constraints**: Strict read-only safety (never place orders), `https://`-only URL validation, deterministic `https://www.swiggy.com/checkout` fallback ONLY when Swiggy `AVAILABLE` + `cart_url is None` + non-empty `cart_snapshot.cart_id`, Zomato unchanged, single clickable button in web UI

**Scale/Scope**: 2 small production file edits (`src/bhookh/mcp/client.py`, `src/bhookh/agent/nodes.py`) + unit/integration tests (`tests/unit/test_mcp_client.py`, `tests/integration/test_comparator_graph.py`)

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

- **I. Simplicity First**: PASS — adds one field (`cart_id`) to existing `CartSnapshot` and one deterministic `if` check in `_run_live_platform_worker()`. Zero new dependencies, zero extra MCP calls, no frontend changes.
- **II. Explicit Over Implicit & Fail-Fast**: PASS — explicitly gated on `Platform.SWIGGY`, `status is AVAILABLE`, `cart_url is None`, and non-empty `cart_snapshot.cart_id`. Unavailable quotes and un-prepared carts remain `None`.
- **III. Strict Read-Only Safety & Secret Hygiene**: PASS — no MCP tool policy, auth, or order-submission changes; never logs tokens or secrets.
- **IV. Clean Layering & Modular Maintainability**: PASS — MCP payload capture stays in `src/bhookh/mcp/client.py`; worker post-processing stays in `src/bhookh/agent/nodes.py`; CLI and web UI consume `PlatformQuote.cart_url` identically.
- **V. Test-First (TDD) & Deterministic Testing**: PASS — failing unit & integration tests written before production edits; live CLI + SSE verification run after automated gates pass.
- **VI. Static Code Quality & Documentation Discipline**: PASS — Python 3.12+ type annotations, updated Google-style docstrings, passes `ruff`, `ty`, and `pydoclint`.

*Post-design re-check*: All gates PASS with zero violations.

## Project Structure

### Documentation (this feature)

```text
specs/012-fix-swiggy-cart-link/
├── spec.md
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── checklists/
│   └── requirements.md
├── contracts/
│   └── cart-link-parity.md
└── tasks.md
```

### Source Code (affected files)

```text
src/bhookh/
├── mcp/client.py                 # Add CartSnapshot.cart_id + capture structuredContent.data.cart_id
├── agent/nodes.py                # Deterministic SWIGGY_CHECKOUT_URL fallback when cart_id present
├── models/comparison.py          # Already simplified to https://-only (unchanged)
├── web/static/app.js             # Already simplified to https://-only (unchanged)
└── web/static/sw.js              # Already bumped to bhookh-shell-v4 (unchanged)

tests/
├── unit/test_mcp_client.py               # Verify CartSnapshot.cart_id extraction
└── integration/test_comparator_graph.py  # Verify deterministic checkout URL fallback rules
```

**Structure Decision**: Existing single-package `src/` layout; no new modules or dependencies required.

## Complexity Tracking

No constitution violations; minimal, deterministic extension to existing `CartSnapshot` and worker post-processing.
