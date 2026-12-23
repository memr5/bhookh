# Research & Technical Decisions: Fix Non-Clickable Swiggy Cart Link in Web App

**Feature**: `012-fix-swiggy-cart-link` | **Date**: 2026-12-23

## Verified Live Root Cause (2026-12-23)

Live debugging of `uv run bhookh compare "Margarita pizza from Grove Pizza" --json` and direct Swiggy MCP tool tracing established:
- `swiggy` returned `status: "available"`, `restaurant_name: "Grove Pizzeria"`, `cart_url: null`, `final_payable_inr: "460.00"` (coupon `FLAT150` -₹150).
- `zomato` returned `status: "available"`, `restaurant_name: "Grove Pizzeria"`, `cart_url: "https://zomato.onelink.me/xqzv/omunzl9r"`, `final_payable_inr: "335.60"`.
- **None** of Swiggy's 20 MCP tools return a cart/checkout/deep-link URL:
  - `update_food_cart` and `get_food_cart` return `structuredContent.data` with keys `['cart_id', 'result', 'restaurant', 'items', 'item_count', 'pricing', 'offers']` (`restaurant` keys: `['id', 'name', 'deliverySubtitle']`). The only URL anywhere is `data.items[0].imageUrl`.
  - `apply_food_coupon` returns `structuredContent` with `['statusCode', 'statusMessage', 'data']` (`data.cart_id`, `data.offers.coupon_applied`, etc.) and zero URLs.
  - `search_restaurants` returns restaurant metadata with zero checkout/cart URLs.
- Swiggy assumes ChatGPT's proprietary widget (`_meta.widgetFlags.chatgptPlatformOverrides`), so neither prompting for `get_food_cart` nor loosening `validate_platform_cart_url()` / `safeCartUrl()` can extract a URL that Swiggy MCP never sends.
- Additionally, `TokenReductionMiddleware` transitions straight to `LookupStage.SYNTHESIZE` (where `_scope_tools` returns `[]`) once `cart_ready and has_coupon_apply_success`, so any URL fallback must happen deterministically outside the LLM.

## Decisions

### Decision 1: Capture `cart_id` in `CartSnapshot` (`src/bhookh/mcp/client.py`)

- **Decision**: Add `cart_id: str | None = None` to `CartSnapshot`. In `make_swiggy_interceptor()`, on non-error responses from `update_food_cart`, `apply_food_coupon`, and `get_food_cart`, inspect `result.structuredContent` (when it is a `dict`) for `data.cart_id` (coercing non-empty `str` / `int` to stripped `str`, ignoring booleans, `None`, empty strings). Keep `has_cart_url` using `_URL_RE = re.compile(r"https://\S+")`.
- **Rationale**: Reuses the existing per-worker `CartSnapshot` already passed into `make_swiggy_interceptor()` with zero extra network calls.
- **Alternatives considered**:
  - Parsing `cart_id` out of plain text — brittle; `structuredContent.data.cart_id` is explicitly present in all three live tool responses.

### Decision 2: Deterministic `https://www.swiggy.com/checkout` Fallback in `_run_live_platform_worker()` (Option A)

- **Decision**: Define `SWIGGY_CHECKOUT_URL = "https://www.swiggy.com/checkout"` in `src/bhookh/agent/nodes.py`. In `_run_live_platform_worker()`, when `platform is Platform.SWIGGY` and `cart_snapshot is not None` and `cart_snapshot.cart_id`:
  - For `output.primary_quote` (and note: if `primary_quote is not None` and `primary_quote.status is PlatformQuoteStatus.AVAILABLE` and `primary_quote.cart_url is None`), set `primary_quote.cart_url = SWIGGY_CHECKOUT_URL`.
  - Never overwrite an existing valid `https://` `cart_url`.
  - Never set `cart_url` when `status` is not `AVAILABLE` or when `cart_snapshot.cart_id` is `None`/empty.
  - Never touch `Platform.ZOMATO`.
- **Rationale**: Implements user's **Option A** deterministically, independent of LLM wording or `TokenReductionMiddleware`'s transition to `SYNTHESIZE`. Both CLI (`bhookh compare`) and web app (`POST /api/compare`) immediately share the exact same `PlatformQuote.cart_url`.
- **Alternatives considered**:
  - Telling the LLM via prompt to write `https://www.swiggy.com/checkout` — unreliable and contradicts the anti-hallucination prompt rule.
  - Leaving `cart_url: null` — explicitly declined by user in favor of Option A.

### Decision 3: Keep Existing `https://`-Only Validation & Frontend Intact

- **Decision**: Leave `validate_platform_cart_url()` (`src/bhookh/models/comparison.py`), `safeCartUrl()` (`src/bhookh/web/static/app.js`), and `CACHE_NAME = "bhookh-shell-v4"` (`src/bhookh/web/static/sw.js`) unchanged.
- **Rationale**: `https://www.swiggy.com/checkout` already passes the `https://`-only check, and all 4 web checkout surfaces + single-button UI (Q2: A) are already verified clean.

### Decision 4: Automated + Live End-to-End Verification

- **Decision**: Update `tests/unit/test_mcp_client.py` and `tests/integration/test_comparator_graph.py` via TDD (Red → Green), run full quality gates (`pytest`, `ruff`, `ty`, `pydoclint`), and verify live against both `uv run bhookh compare "Margarita pizza from Grove Pizza" --json` and a temporary `bhookh serve` `POST /api/compare` SSE call (stopping the temporary server afterward).
