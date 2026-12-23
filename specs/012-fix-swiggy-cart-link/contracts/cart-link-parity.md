# Interface Contract: Cart Link Parity (SSE & Web UI)

**Feature**: `012-fix-swiggy-cart-link` | **Date**: 2026-12-23

## 1. Backend Fallback & SSE Contract (`POST /api/compare` & `bhookh compare`)

The final SSE `event: result` frame and CLI `--json` output MUST carry the exact same `comparisons[i].swiggy.cart_url` and `comparisons[i].zomato.cart_url`:

- When `status == "available"` and the platform returned a trimmed `https://` link: preserve it verbatim (including arbitrary `https://` hosts).
- When `platform == "swiggy"`, `status == "available"`, `cart_url is None`, **and** Swiggy's live MCP response carried a non-empty `structuredContent.data.cart_id`: deterministically set `cart_url = "https://www.swiggy.com/checkout"`.
- When `status != "available"`, or when Swiggy returned neither a valid `https://` link nor a `cart_id`: JSON `null`.
- Zomato behavior is completely unchanged (no fallback URL applied to Zomato).
- No secrets, tokens, or LLM-invented URLs are ever emitted.

## 2. Shared URL Check Rule (`validate_platform_cart_url` & `safeCartUrl`)

Both `validate_platform_cart_url(platform, url)` (`src/bhookh/models/comparison.py`) and `safeCartUrl(platform, raw)` (`src/bhookh/web/static/app.js`) enforce **only one rule**:

1. If missing (`None` / non-string), return `None` / `null`.
2. Trim leading and trailing whitespace (`cleaned = value.strip()` / `raw.trim()`).
3. Return `cleaned` verbatim **if and only if** it starts with `"https://"` (case-sensitive).
4. Otherwise return `None` / `null`.

No domain/host allowlist, subdomain check, internal whitespace check, custom app-scheme logic, or `urlparse()`/`new URL()` parsing.

## 3. MCP Snapshot Contract (`src/bhookh/mcp/client.py`)

- `_URL_RE = re.compile(r"https://\S+")` controls `CartSnapshot.has_cart_url`.
- `CartSnapshot.cart_id: str | None = None` captures non-empty `structuredContent["data"]["cart_id"]` (coerced to stripped `str`; ignoring `bool`, `None`, empty strings) on non-error `update_food_cart`, `apply_food_coupon`, and `get_food_cart` responses.

## 4. Web Checkout Surfaces Contract (Unchanged — Already Shipped)

- Comparison card (`renderPlatformQuote`): single clickable `<a class="cart-btn cart-btn-swiggy" href="<url>" target="_blank" rel="noopener noreferrer">Open Swiggy cart</a>` (no copy button / raw URL text per Q2: A).
- Itemized bill drawer (`openReceipt`): `<a class="cart-btn cart-btn-swiggy" href="<url>" target="_blank" rel="noopener noreferrer">Open Swiggy</a>`.
- Sticky verdict dock (`updateVerdictDock`, when Swiggy wins): sets `href="<url>"` and shows `"Open Swiggy"`.
- Share summary (`buildShareSummary`): appends `<url>` when Swiggy wins.
- Service Worker `src/bhookh/web/static/sw.js`: `CACHE_NAME = "bhookh-shell-v4"`.
- Zero `innerHTML`, `outerHTML`, or `document.write` in `src/bhookh/web/static/app.js`.
