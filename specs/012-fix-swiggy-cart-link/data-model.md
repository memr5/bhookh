# Data Model: Fix Non-Clickable Swiggy Cart Link in Web App

**Feature**: `012-fix-swiggy-cart-link` | **Date**: 2026-12-23

No breaking schema changes or persisted tables are introduced. This document adds `CartSnapshot.cart_id` and records the deterministic Swiggy checkout URL fallback (Option A).

## Entities & Constrained Fields

### `CartSnapshot` (`src/bhookh/mcp/client.py`)

| Field | Type | Constraints / Validation Rules |
| --- | --- | --- |
| `CartSnapshot.last_cart_text` | `str \| None` | Default `None`. Latest non-error `update_food_cart` / `get_food_cart` text. |
| `CartSnapshot.last_coupon_text` | `str \| None` | Default `None`. Latest non-error `apply_food_coupon` text. |
| `CartSnapshot.has_cart_url` | `bool` | Default `False`. Set `True` when a successful Swiggy cart response text matches `_URL_RE = re.compile(r"https://\S+")`. |
| `CartSnapshot.cart_id` | `str \| None` | Default `None`. Populated from `structuredContent["data"]["cart_id"]` on non-error `update_food_cart`, `apply_food_coupon`, and `get_food_cart` responses (coerced to stripped non-empty `str`; ignores `bool`, `None`, empty/whitespace strings). |

### `PlatformQuote` (`src/bhookh/models/comparison.py`)

| Field | Type | Constraints / Validation Rules |
| --- | --- | --- |
| `PlatformQuote.platform` | `Platform` | Enum: `swiggy` or `zomato`. |
| `PlatformQuote.status` | `PlatformQuoteStatus` | Enum: `available`, `not_listed`, `closed`, `out_of_stock`, `auth_required`, `platform_error`. When not `available`, `cart_url` MUST be coerced to `None`. |
| `PlatformQuote.missing_items` | `list[str]` | Optional list of missing requested item names. Valid `https://` `cart_url` remains present alongside partial-cart warnings. |
| `PlatformQuote.cart_url` | `str \| None` | Nullable. Validated via `validate_platform_cart_url(platform, url)` (trim, accept iff `startswith("https://")`, else `None`). For `Platform.SWIGGY`, when `status == available`, `cart_url is None`, and `CartSnapshot.cart_id` is non-empty, `_run_live_platform_worker()` deterministically sets `cart_url = "https://www.swiggy.com/checkout"`. |

### `WebCheckoutSurface` (Frontend View-Model Bindings in `src/bhookh/web/static/app.js`)

| Surface | Quote Field Consumed | When Valid `https://` URL Returned | When `null` / Unavailable / Non-`https://` |
| --- | --- | --- | --- |
| Comparison card (`renderPlatformQuote`) | `q.platform`, `q.status`, `q.cart_url` | Single clickable `<a>` labeled `"Open Swiggy cart"` (or `"Open Zomato cart"`) with `target="_blank"` and `rel="noopener noreferrer"`; no extra copy button or raw URL text. | Disabled `<span>` labeled `"Cart link unavailable"` (when available but no valid link) or `"Unavailable"` (when `status != "available"`). |
| Itemized bill drawer (`openReceipt`) | `comp[key].status`, `comp[key].cart_url` | Single clickable `<a>` labeled `"Open Swiggy"` / `"Open Zomato"` pointing to the identical trimmed `https://` URL. | Disabled `<span>` labeled `"Swiggy unavailable"` / `"Zomato unavailable"`. |
| Sticky verdict dock (`updateVerdictDock`) | `topVM.winnerPlatform`, `winQuote.cart_url` | Visible CTA `<a>` labeled `"Open Swiggy"` / `"Open Zomato"` pointing to the identical trimmed `https://` URL. | CTA remains hidden (stale `href` cleared). |
| Share summary (`buildShareSummary`) | `winnerPlatform`, `comp[winnerPlatform].cart_url` | Appends the trimmed `https://` URL on a new line after the deal summary text. | Omits the URL line cleanly. |

## State Transitions

- Swiggy MCP tool response (`update_food_cart` / `apply_food_coupon` / `get_food_cart`) → `make_swiggy_interceptor()` captures `CartSnapshot.cart_id` (and `has_cart_url` if an `https://` URL appears).
- `_run_live_platform_worker()` → converts structured worker output to `PlatformWorkerOutput` → if `Platform.SWIGGY`, `primary_quote.status is AVAILABLE`, `primary_quote.cart_url is None`, and `cart_snapshot.cart_id` is non-empty, sets `primary_quote.cart_url = "https://www.swiggy.com/checkout"`.
- SSE emission (`POST /api/compare`) and CLI (`bhookh compare`) serialize `PlatformQuote.cart_url` verbatim.
- Frontend `safeCartUrl(platform, raw)` accepts trimmed `https://...` verbatim and renders the single clickable button across all 4 checkout surfaces.
