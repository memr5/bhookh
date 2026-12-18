# Research: Cart Links in Final Comparison

**Feature**: `005-comparison-cart-links`
**Date**: 2026-12-19

## Research Summary

All technical context items were investigated against the existing `bhookh` codebase (`src/bhookh/models/comparison.py`, `src/bhookh/agent/nodes.py`, `src/bhookh/mcp/policy.py`, `src/bhookh/cli/render.py`, `src/bhookh/cli/compare_cmd.py`) and the `bhookh` Constitution. No external dependencies are required.

---

### 1. Where Cart Links Originate & Read-Only Safety Policy

- **Decision**: Capture `cart_url` directly from the existing Swiggy Food and Zomato MCP cart-tool responses via the platform worker agent (`_PLATFORM_WORKER_SYSTEM_PROMPT` + `PlatformWorkerOutput` -> `PlatformQuote.cart_url`), without modifying `src/bhookh/mcp/policy.py`.
- **Rationale**:
  - `src/bhookh/mcp/policy.py` already permits `*cart*` tools (needed to build live carts and compute landed costs) while deterministically blocking `*checkout*`, `*place_order*`, `*pay*`, `*upi*`, etc.
  - Keeping `policy.py` untouched preserves Constitution Principle III (Strict Read-Only Safety) with zero expansion of the agent's tool surface.
  - Instructing the platform worker prompt to extract any cart/checkout URL returned by the platform's cart tools—and explicitly forbidding URL fabrication (`null` when absent)—satisfies FR-001, FR-005, FR-007, and FR-008.
- **Alternatives considered**:
  - *Enabling `*checkout*` MCP tools*: Rejected — violates Constitution Principle III (deny-first blocking of checkout/order tools).
  - *Hardcoding generic fallback URLs (e.g. `https://www.swiggy.com/checkout` or `https://www.zomato.com/`)*: Rejected — conflicts with FR-005 ("MUST NOT fabricate, guess, or display...") and FR-007 ("indicate that no direct link was returned so the user knows to open the app manually"), as well as Constitution Principle I (no speculative fallback chains).

---

### 2. URL Validation & Boundary Sanitization

- **Decision**: Add a pure helper `validate_platform_cart_url(platform: Platform, url: str | None) -> str | None` in `src/bhookh/models/comparison.py` and invoke it in `PlatformQuote`'s `@model_validator(mode="after")`. When `status != PlatformQuoteStatus.AVAILABLE` or the URL fails validation, normalize `cart_url` to `None`.
- **Rationale**:
  - Allowed URL rules per platform (parsed via stdlib `urllib.parse.urlparse`):
    - **Swiggy Food (`Platform.SWIGGY`)**:
      - `https` scheme with host `swiggy.com`, `*.swiggy.com`, or `swiggy.onelink.me`; OR
      - `swiggy` app deep-link scheme with a non-empty netloc or path.
    - **Zomato (`Platform.ZOMATO`)**:
      - `https` scheme with host `zomato.com`, `*.zomato.com`, `zoma.to`, or `zomato.onelink.me`; OR
      - `zomato` app deep-link scheme with a non-empty netloc or path.
  - Rejects `http://` (unencrypted), `javascript:`, `file:`, `data:`, blank strings, whitespace-containing strings, and any third-party host.
  - Normalizing invalid/untrusted values to `None` (rather than raising `ValidationError`) ensures an LLM hallucinating `"N/A"` or a malformed URL never crashes an otherwise valid price quote (fault isolation, FR-007, Constitution Principle V), while still guaranteeing no invalid URL can ever exist on a `PlatformQuote` instance (Constitution Principle II).
- **Alternatives considered**:
  - *Using `pydantic.HttpUrl`*: Rejected — `HttpUrl` rejects valid mobile app deep links (`swiggy://`, `zomato://`), accepts arbitrary non-platform domains (`https://evil.example`), and raises `ValidationError` on LLM placeholder strings like `"N/A"`, which would drop an entire valid price quote.
  - *Validating only in `cli/render.py`*: Rejected — violates Constitution Principle II & IV; invalid URLs would leak into `--json` output.

---

### 3. Human-Readable Terminal Rendering Strategy

- **Decision**: Render a dedicated **Cart Links** block directly beneath each restaurant's side-by-side Rich table in `src/bhookh/cli/render.py` (inside `_render_single_comparison`), showing clickable OSC-8 links alongside the full visible raw URL.
- **Rationale**:
  - Reuses the exact Rich OSC-8 pattern already established in `render_oauth_link` (`style=f"bold cyan underline link {url}"`) plus a visible raw URL fallback so users in terminals without OSC-8 support can copy-paste cleanly (FR-003).
  - Placing the Cart Links block directly below each restaurant's table (rather than squeezed into a narrow 3-column table cell) prevents long URLs from wrapping awkwardly across narrow columns while keeping each restaurant's links visually tied to that restaurant (FR-009).
  - Explicitly renders each platform's state:
    - Available + valid `cart_url`: clickable `Open Swiggy Food Cart` / `Open Zomato Cart` label + raw URL (plus a `(partial cart)` tag if `quote.missing_items` is non-empty).
    - Available + `cart_url is None`: `No direct link returned — open the <Platform> app manually to check out.`
    - Unavailable (`status != AVAILABLE`): `Unavailable` (no link shown, matching User Story 2 Scenario 1).
- **Alternatives considered**:
  - *Adding a `Cart Link` row inside the 3-column comparison `Table`*: Rejected — long checkout URLs break column alignment and wrap across many lines in standard 80–120 column terminals, making copy-paste error-prone.
  - *Rendering a single combined Cart Links panel at the bottom of `render_comparison_result`*: Rejected — for craving-discovery queries returning multiple restaurants, separating links from their restaurant tables risks confusing which link belongs to which restaurant (FR-009).

---

### 4. Machine-Readable JSON Output Parity

- **Decision**: Rely on the existing `ComparisonResult.model_dump(mode="json")` serialization in `src/bhookh/cli/compare_cmd.py`.
- **Rationale**:
  - Because `cart_url: str | None = None` is a first-class field on `PlatformQuote`, `bhookh compare --json` automatically emits `"cart_url": "<url>"` or `"cart_url": null` under `comparisons[i].swiggy` and `comparisons[i].zomato` with zero extra plumbing (Constitution Principle I & IV, FR-004).
- **Alternatives considered**:
  - *Adding a separate top-level `cart_links` map on `ComparisonResult`*: Rejected — duplicates data already scoped to each restaurant's `PlatformQuote`, violates Single Source of Truth, and breaks cleanly associating links with multi-restaurant comparisons.
